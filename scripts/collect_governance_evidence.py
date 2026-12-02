"""Read-only frozen-model evidence. No fitting, registration or production DB SDK calls."""
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def metrics(y, pred):
    error = np.asarray(y)-np.asarray(pred)
    return {'rows': len(error), 'mae': float(np.abs(error).mean()), 'rmse': float(np.sqrt((error**2).mean())),
            'r2': float(1-(error**2).sum()/((np.asarray(y)-np.mean(y))**2).sum()),
            'bias_actual_minus_predicted':float(error.mean())}


def collect():
    from app.backend.core.config import Settings
    from app.backend.model_loaders import LocalFrozenModelProvider
    from src.energy_economics.types import ModelVariant
    from governance.view import lifecycle_snapshot
    from src.model_lifecycle.provenance import environment, sha256_json
    from src.model_lifecycle.csv_compat import read_phase5_csv
    manifest = json.loads((ROOT/'.person4-local/extraction_manifest.json').read_text())
    hashes = {f['path']:f['sha256'] for f in manifest['files']}
    metadata = json.loads((ROOT/'models/phase5/final_model_metadata.json').read_text())
    names = metadata['feature_space']['predictive_feature_names']
    feature_dict = pd.read_csv(ROOT/'data/processed/unisolar/feature_dictionary.csv').set_index('Feature')
    features = [{'position':i+1,'name':n,'type':'long' if n in ('day_of_year','month','day_of_week','is_weekend','has_valid_lag1') else 'double',
                 'unit':str(feature_dict.loc[n,'Unit']), 'availability':str(feature_dict.loc[n,'Prediction_Time_Availability'])} for i,n in enumerate(names)]
    provider = LocalFrozenModelProvider(Settings(root=ROOT, model_source='local'))
    output = {'generated_at_utc':datetime.now(timezone.utc).isoformat(), 'runtime':environment(),
              'method':'Read-only scoring of original held-out files; impurity importance and pipeline coefficients; no fitting.',
              'bias_convention':'actual minus predicted; negative means overprediction', 'features':features,'models':[]}
    for cohort, algorithm, filename in [('peer_cohort','ExtraTrees','final_extra_trees.joblib'),('full_cohort','ElasticNet','final_elastic_net.joblib')]:
        relative = f'models/phase5/final/{cohort}/{filename}'
        artifact = ROOT/relative
        assert digest(artifact) == hashes[relative], 'Archive model hash changed: refusing deserialize'
        dvc = yaml.safe_load(artifact.with_suffix(artifact.suffix+'.dvc').read_text())['outs'][0]
        assert hashlib.md5(artifact.read_bytes()).hexdigest() == dvc['md5']
        model = provider.predictors[ModelVariant.PRIMARY_EXTRA_TREES].primary_model if cohort=='peer_cohort' else joblib.load(artifact)
        assert list(model.feature_names_in_) == names
        testrel = 'data/processed/unisolar/peer_cohort/test.csv' if cohort=='peer_cohort' else 'data/processed/unisolar/test.csv'
        assert digest(ROOT/testrel) == hashes[testrel]
        frame = pd.read_csv(ROOT/testrel)
        prediction = model.predict(frame[names])
        bysite = []
        for site, positions in frame.groupby('SiteKey').indices.items():
            bysite.append({'site':str(site),'capacity_kwp':float(frame.iloc[positions]['kWp'].iloc[0]),
                           **metrics(frame.iloc[positions]['target_daily_yield'],prediction[positions])})
        groups = []
        for label, mask in [('small_lt_21.39',frame.kWp<21.39),('medium_21.39_to_100',(frame.kWp>=21.39)&(frame.kWp<=100)),('large_gt_100',frame.kWp>100)]:
            if mask.any(): groups.append({'bucket':label,**metrics(frame.loc[mask,'target_daily_yield'],prediction[mask])})
        if algorithm == 'ExtraTrees':
            explanation = {'method':'Mean decrease in impurity; biased by correlated/continuous predictors; not causal.',
                           'ranking':[{'feature':n,'importance':float(v)} for n,v in sorted(zip(names,model.feature_importances_),key=lambda p:-p[1])]}
            preprocessing = 'Direct numeric DataFrame to ExtraTrees; no internal scaler. Historical features are prepared upstream.'
        else:
            steps = list(model.named_steps.items()) if hasattr(model,'named_steps') else [('estimator',model)]
            linear = steps[-1][1]
            explanation = {'method':'Signed coefficients in the actual estimator feature space; magnitude depends on scale and correlations. Not causal.',
                           'ranking':[{'feature':n,'coefficient':float(v)} for n,v in sorted(zip(names,linear.coef_),key=lambda p:-abs(p[1]))],
                           'pipeline_steps':[{'name':n,'class':type(s).__name__} for n,s in steps]}
            preprocessing = ' -> '.join(type(s).__name__ for _,s in steps)
        output['models'].append({'cohort':cohort,'algorithm':algorithm,'frozen_artifact':relative,'sha256':digest(artifact),'dvc_md5':dvc['md5'],
                                 'reference_file':testrel,'reference_sha256':digest(ROOT/testrel),'feature_count':len(names),'features_match':True,
                                 'preprocessing':preprocessing,'units':'kWh/kWp/day','measured_metrics':metrics(frame.target_daily_yield,prediction),
                                 'recorded_metrics':metadata[cohort+'_models']['primary_model']['test_metrics'], 'per_site':bysite,'capacity_groups':groups,
                                 'explainability':explanation})
    dbs = []
    for rel in ('mlflow.db','.person2-local/registry/mlflow.db','model_registry/lifecycle.db'):
        path = ROOT/rel
        if not path.exists(): continue
        before = digest(path)
        with sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True) as conn:
            models = [{'name':n,'version':str(v),'run_id':r,'source':s,'status':st} for n,v,r,s,st in conn.execute('SELECT name,version,run_id,source,status FROM model_versions')]
            aliases = [{'name':n,'alias':a,'version':str(v)} for n,a,v in conn.execute('SELECT name,alias,version FROM registered_model_aliases')]
        assert digest(path)==before
        dbs.append({'file':rel,'sha256':before,'models':models,'aliases':aliases,'access':'sqlite mode=ro immutable=1'})
    output['databases'] = dbs
    output['lifecycle'] = lifecycle_snapshot(ROOT)
    signatures=[]
    for directory in (ROOT/'model_registry/artifacts', ROOT/'mlruns', ROOT/'.person2-local/registry'):
        if not directory.exists(): continue
        for path in directory.rglob('MLmodel'):
            description = yaml.safe_load(path.read_text())
            sig = description.get('signature',{})
            inputs = json.loads(sig.get('inputs','[]'))
            signatures.append({'file':path.relative_to(ROOT).as_posix(), 'sha256':digest(path),'run_id':description.get('run_id'),
                               'signature':sig,'feature_names_match':[c.get('name') for c in inputs]==names,
                               'integer_feature_count':sum(c.get('type')=='long' for c in inputs), 'flavors':list(description.get('flavors',{}))})
    output['registered_signatures']=signatures
    smoke = json.loads((ROOT/'model_registry/smoke/v1.json').read_text())
    native_frame = pd.read_csv(ROOT/'data/processed/unisolar/peer_cohort/test.csv',nrows=8)[names]
    frame = read_phase5_csv(ROOT/'data/processed/unisolar/peer_cohort/test.csv',nrows=8)[names]
    actual_hash = sha256_json(frame.to_dict('records'))
    pred = provider.predict(frame,ModelVariant.PRIMARY_EXTRA_TREES)
    output['authentic_smoke']={'registered_input_sha256':smoke['input_sha256'],'current_input_sha256':actual_hash,
                               'native_parser_input_sha256':sha256_json(native_frame.to_dict('records')),
                               'conversion':'Archived pandas FMA accumulation reproduced portably; original registered digest is still mandatory',
                               'input_hash_matches':actual_hash==smoke['input_sha256'],
                               'frozen_vs_archived_registered_prediction_max_abs_diff':float(np.max(np.abs(pred-np.array(smoke['predictions'])))),
                               'strict_serving_check_bypassed':False}
    out = ROOT/'reports/phase9/person4_governance'
    out.mkdir(parents=True,exist_ok=True)
    (out/'model_evidence.json').write_text(json.dumps(output,indent=2,allow_nan=False)+'\n')
    cards=[]
    for m in output['models']:
        cards.append({'name': 'SolarSelect-Yield-PeerCohort' if m['cohort']=='peer_cohort' else 'SolarSelect-Yield-FullCohort',
                      'version':'1','algorithm':m['algorithm'],'alias':'champion' if m['cohort']=='peer_cohort' else 'campus-tracking-conditional',
                      'status':'Frozen historical primary; lifecycle v1 imported, formal approver TBD' if m['cohort']=='peer_cohort' else 'Conditional campus tracking; final notebook metrics reconciled; formal erratum acknowledgement TBD; excluded from default API',
                      'metrics_evidence':'Frozen artifact scoring; Full reconciliation addendum: reports/phase9/person4_governance/full_cohort_reconciliation.json',
                      'units':m['units'],'feature_count':29,'sha256':m['sha256'],'test_metrics':m['measured_metrics'],
                      'intended_use':'Historical Campus 1 site-day tracking with genuine historical lags',
                      'prohibited_use':'New rooftops/climates, guaranteed savings, structural or electrical design, causal inference',
                      'owner_role':'Person 1 model/data; appointed owner/reviewer TBD','uncertainty':'No calibrated prediction interval; aggregate error is not a confidence interval.'})
    (ROOT/'governance/model_cards.json').write_text(json.dumps({'evidence':'reports/phase9/person4_governance/model_evidence.json','models':cards},indent=2)+'\n')
    print(json.dumps({'models':[(m['cohort'],m['measured_metrics']) for m in output['models']], 'signatures':len(signatures),'smoke':output['authentic_smoke']},indent=2))


if __name__=='__main__':
    collect()
