"""Reconcile archived final notebook, frozen artifact and registered Full model. No fitting."""
import hashlib
import html
import json
import re
import sqlite3
from pathlib import Path

import joblib
import numpy as np
import skops.io
import yaml

from scripts.collect_governance_evidence import metrics
from src.model_lifecycle.csv_compat import read_phase5_csv

ROOT=Path(__file__).resolve().parents[1]


def reconcile():
    original={f['path']:f['sha256'] for f in json.loads((ROOT/'.person4-local/extraction_manifest.json').read_text())['files']}
    def verified(relative):
        path=ROOT/relative
        if hashlib.sha256(path.read_bytes()).hexdigest()!=original[relative]:
            raise ValueError('Source evidence hash differs from original archive')
        return path
    notebook='notebooks/phase5/final_model_evaluation_and_generalization.ipynb'
    cells=json.loads(verified(notebook).read_text())['cells']
    assert "final_enet_full.predict(X_test_full)" in ''.join(cells[8]['source'])
    text=''.join(cells[8]['outputs'][0]['data']['text/html'])
    rows=[]
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>',text,re.S):
        rows.append([html.unescape(re.sub('<[^>]+>',' ',t)).strip() for t in re.findall(r'<(?:td|th)[^>]*>(.*?)</(?:td|th)>',row,re.S)])
    full_row=next(r for r in rows if 'Full Cohort (24 Sites)' in r and 'Tuned ElasticNet (Primary)' in r)
    names=json.loads(verified('models/phase5/final_model_metadata.json').read_text())['feature_space']['predictive_feature_names']
    file='models/phase5/final/full_cohort/final_elastic_net.joblib'
    frozen=joblib.load(verified(file))
    assert type(frozen).__name__=='ElasticNet' and list(frozen.feature_names_in_)==names
    data='data/processed/unisolar/test.csv'
    frame=read_phase5_csv(verified(data))
    predicted=np.asarray(frozen.predict(frame[names]),float)
    observed=metrics(frame.target_daily_yield,predicted)
    rounded=dict(zip(('mae','rmse','r2','bias_actual_minus_predicted'),map(float,full_row[3:7])))
    assert all(abs(observed[k]-v)<=0.00005 for k,v in rounded.items())
    package='mlruns/models/m-e43cb55171ca47238eeb66f47dab0b2d/artifacts'
    for leaf in ('MLmodel','model.skops','requirements.txt','conda.yaml','python_env.yaml','input_example.json','serving_input_example.json'):
        verified(package+'/'+leaf)
    desc=yaml.safe_load((ROOT/package/'MLmodel').read_text())
    assert desc['run_id']=='9aad1c6a87414b9ca4277d777d9ea8f1'
    assert desc['flavors']['sklearn']['serialization_format']=='skops' and not desc['flavors']['sklearn'].get('code')
    assert skops.io.get_untrusted_types(file=ROOT/package/'model.skops')==[]
    registered=skops.io.load(ROOT/package/'model.skops',trusted=[])
    assert type(registered) is type(frozen) and list(registered.feature_names_in_)==names
    assert registered.get_params()==frozen.get_params()
    np.testing.assert_array_equal(registered.coef_,frozen.coef_)
    assert registered.intercept_==frozen.intercept_
    registered_prediction=np.asarray(registered.predict(frame[names]),float)
    np.testing.assert_allclose(registered_prediction,predicted,atol=1e-12,rtol=0)
    with sqlite3.connect((ROOT/'mlflow.db').as_uri()+'?mode=ro&immutable=1',uri=True) as conn:
        version=conn.execute("SELECT version,run_id,source FROM model_versions WHERE name='SolarSelect-Yield-FullCohort' AND version=1").fetchone()
        alias=conn.execute("SELECT version FROM registered_model_aliases WHERE name='SolarSelect-Yield-FullCohort' AND alias='campus-tracking-conditional'").fetchone()
        historical=dict(conn.execute("SELECT key,value FROM metrics WHERE run_uuid=?",(desc['run_id'],)))
    assert version[1]==desc['run_id'] and alias[0]==1
    metadata=json.loads((ROOT/'models/phase5/final_model_metadata.json').read_text())['full_cohort_models']['primary_model']['test_metrics']
    result={'status':'RECONCILED_WITH_EXISTING_EXECUTED_FINAL_NOTEBOOK',
            'interpretation':'Archived CSV/metadata and tracking metrics copied from that CSV are inconsistent with the saved final notebook and the actual frozen/registered fitted model. The final notebook agrees with current read-only scoring. The precise origin of the inconsistent export is not established. Historical records are preserved; this addendum does not create an approval.',
            'notebook':notebook,'notebook_sha256':original[notebook],'cell_index':8,'cached_final_table_row':full_row,
            'frozen_file':file,'frozen_sha256':original[file],'dataset':data,'dataset_sha256':original[data],
            'rows':len(frame),'actual_metrics':observed,'cached_notebook_metrics':rounded,'historical_metadata_metrics':metadata,
            'historical_tracking_metrics':historical,'registered_name':'SolarSelect-Yield-FullCohort','version':'1','alias':'campus-tracking-conditional',
            'run_id':version[1],'registered_source':version[2],'registered_package':package,'registered_skops_sha256':original[package+'/model.skops'],
            'registered_coefficients_exactly_match_frozen':True,'registered_vs_frozen_max_abs_prediction_diff':float(np.max(np.abs(registered_prediction-predicted))),
            'artifact_or_dataset_modified':False,'training_performed':False,'historical_metrics_overwritten':False,
            'remaining':'Person 1 must acknowledge the reporting erratum in the authoritative model handoff before a new release. Full model remains conditional and disabled in the default API.'}
    out=ROOT/'reports/phase9/person4_governance'
    (out/'full_cohort_reconciliation.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'status':result['status'],'actual':observed,'cached':rounded,'registered_parity_max_abs_diff':result['registered_vs_frozen_max_abs_prediction_diff']},indent=2))
    return result


if __name__=='__main__':
    reconcile()
