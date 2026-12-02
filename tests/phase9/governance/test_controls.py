"""Person 4 controls. All approvals below are synthetic, disposable TEST ONLY records."""
import copy
import hashlib
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from governance import controls as g
from governance.view import lifecycle_snapshot
from src.model_lifecycle.ledger import Ledger
from src.model_lifecycle.registry import LifecycleRegistry, LifecycleError

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def authorization(tmp_path, monkeypatch):
    (tmp_path / 'configs').mkdir()
    raw = (ROOT / 'configs/retraining_policy.json').read_bytes()
    (tmp_path / 'configs/retraining_policy.json').write_bytes(raw)
    now = datetime.now(timezone.utc)
    facts = {'artifact_sha256': 'a' * 64, 'evaluation_report_sha256': 'b' * 64, 'current_champion': '1'}
    cfg = {'schema': 1, 'approvers': {'TEST_ONLY': {'actions': ['promote', 'rollback']}},
           'policy_review': {'reviewed_by': 'TEST_ONLY', 'reviewed_at': (now-timedelta(hours=1)).isoformat(), 'approved_policy_sha256': hashlib.sha256(raw).hexdigest()},
           'approval_records': {'promote:2': {**facts, 'version': '2', 'actor': 'TEST_ONLY', 'reason': 'DISPOSABLE TEST ONLY', 'policy_sha256': hashlib.sha256(raw).hexdigest(),
                                             'approved_at': (now-timedelta(minutes=1)).isoformat(), 'expires_at': (now+timedelta(hours=1)).isoformat()}}}
    monkeypatch.setattr(g, 'os_principal', lambda: 'TEST_ONLY')
    monkeypatch.setattr(g, 'config', lambda root: cfg)
    return tmp_path, cfg, facts


def call(auth, actor='TEST_ONLY'):
    root, _, facts = auth
    return g.authorize(root, root/'registry', 'promote', '2', actor, lambda: facts)


def test_valid_disposable_approval_is_audited(authorization):
    assert call(authorization)
    ledger = Ledger(g.audit_path(authorization[0]))
    assert ledger.verify() == (True, [])
    assert ledger.entries()[-1]['event'] == 'RELEASE_AUTHORIZED'


@pytest.mark.parametrize('actor', ['', 'someone-else', 'Alice'])
def test_entered_name_is_not_authorization(authorization, actor):
    with pytest.raises(g.GovernanceError, match='UNAUTHORIZED_APPROVER'):
        call(authorization, actor)
    assert Ledger(g.audit_path(authorization[0])).entries()[-1]['event'] == 'RELEASE_REJECTED'


@pytest.mark.parametrize('field', ['actor', 'reason', 'approved_at', 'expires_at', 'artifact_sha256', 'evaluation_report_sha256', 'current_champion', 'policy_sha256', 'version'])
def test_missing_required_approval_field_blocks(authorization, field):
    authorization[1]['approval_records']['promote:2'].pop(field)
    with pytest.raises(g.GovernanceError, match='APPROVAL_REQUIRED'):
        call(authorization)


@pytest.mark.parametrize('field', ['artifact_sha256', 'evaluation_report_sha256', 'current_champion', 'policy_sha256', 'version', 'actor'])
def test_stale_or_mismatched_release_binding_blocks(authorization, field):
    authorization[1]['approval_records']['promote:2'][field] = 'wrong'
    with pytest.raises(g.GovernanceError, match='APPROVAL_BINDING_MISMATCH'):
        call(authorization)


def test_missing_approval_blocks_without_reading_registry(authorization):
    root, cfg, _ = authorization
    cfg['approval_records'].clear()
    with pytest.raises(g.GovernanceError, match='APPROVAL_REQUIRED'):
        g.authorize(root, root/'registry', 'promote', '2', 'TEST_ONLY', lambda: pytest.fail('registry must remain unopened'))


def test_expired_approval_blocks(authorization):
    authorization[1]['approval_records']['promote:2']['expires_at'] = '2000-01-01T00:00:00+00:00'
    with pytest.raises(g.GovernanceError, match='APPROVAL_EXPIRED'):
        call(authorization)


def test_unreviewed_policy_blocks(authorization):
    authorization[1]['policy_review']['reviewed_by'] = 'TBD'
    with pytest.raises(g.GovernanceError, match='POLICY_REVIEW_REQUIRED'):
        call(authorization)


def test_changed_policy_blocks(authorization):
    (authorization[0]/'configs/retraining_policy.json').write_text('{}')
    with pytest.raises(g.GovernanceError, match='POLICY_REVIEW_REQUIRED'):
        call(authorization)


@pytest.mark.parametrize('field', ['actor', 'ts', 'event', 'details', 'seq'])
def test_even_rehashed_invalid_audit_fields_are_rejected(tmp_path, field):
    ledger = Ledger(tmp_path/'audit.jsonl')
    ledger.append('TEST_ONLY', actor='test', version='1')
    e = ledger.entries()[0]
    e.pop(field)
    from src.model_lifecycle.provenance import sha256_json
    e['hash'] = sha256_json({k:v for k,v in e.items() if k != 'hash'})
    ledger.path.write_text(json.dumps(e)+'\n')
    assert not ledger.verify()[0]


def test_portable_lock_serializes_audit_writers(tmp_path):
    ledger = Ledger(tmp_path/'audit.jsonl')
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda i: ledger.append('TEST_ONLY', actor='test', index=i), range(12)))
    assert ledger.verify() == (True, [])
    assert len(ledger.entries()) == 12


def test_genuine_registry_rejects_unauthorized_release_without_mutation(monkeypatch):
    cfg = g.config(ROOT)
    cfg['protected_registry_directories'] = []  # default remains protected
    monkeypatch.setattr(g, 'config', lambda root: cfg)
    paths = [ROOT/'model_registry'/p for p in ('production.json', 'ledger.jsonl', 'lifecycle.db')]
    before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    reg = LifecycleRegistry(ROOT, json.loads((ROOT/'configs/retraining_policy.json').read_text()))
    with pytest.raises(g.GovernanceError, match='UNAUTHORIZED_APPROVER'):
        reg.promote('2', 'NOT_A_REAL_APPROVER')
    assert before == [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]


def test_readonly_snapshot_matches_real_pointer():
    result = lifecycle_snapshot(ROOT)
    assert result['ledger_intact'] and result['pointer_verified']
    assert result['production_version'] == '1'
    assert any(v['version']=='2' and v['stage']=='validated' for v in result['versions'])


def test_existing_registered_artifacts_can_promote_and_rollback_in_copy(tmp_path, monkeypatch):
    """No fitting or new registrations: use only copies of the ZIP's actual v1/v2."""
    directory = tmp_path/'registry'
    shutil.copytree(ROOT/'model_registry', directory)
    policy = json.loads((ROOT/'configs/retraining_policy.json').read_text())
    reg = LifecycleRegistry(ROOT, policy, directory)
    # Portable parsing must reproduce the ORIGINAL registered digest. Never
    # rebind a reference or tag, even in this integration test copy.
    from src.model_lifecycle.provenance import sha256_json, sha256_file
    for version in ('1', '2'):
        path = directory/'smoke'/f'v{version}.json'
        smoke = json.loads(path.read_text())
        actual = sha256_json(reg._smoke_frame().to_dict('records'))
        assert smoke['input_sha256'] == actual
        assert reg.smoke_check(version)['max_abs_diff'] < 1e-9
    # Explicitly protect this disposable store using test-only authorization.
    cfg = copy.deepcopy(g.config(ROOT))
    cfg['protected_registry_directories'] = [str(directory.relative_to(ROOT))]
    who = g.os_principal()
    now = datetime.now(timezone.utc)
    policy_hash = hashlib.sha256((ROOT/'configs/retraining_policy.json').read_bytes()).hexdigest()
    cfg['approvers'] = {who: {'actions': ['promote','rollback']}}
    cfg['policy_review'] = {'reviewed_by':'TEST_ONLY', 'reviewed_at':(now-timedelta(hours=1)).isoformat(), 'approved_policy_sha256':policy_hash}
    monkeypatch.setattr(g, 'config', lambda root: cfg)
    monkeypatch.setattr(g, 'audit_path', lambda root: tmp_path/'TEST_ONLY_audit.jsonl')
    def approve(action, version):
        tags = reg.version_info(version)['tags']
        cfg['approval_records'][f'{action}:{version}'] = {
            'actor':who, 'reason':'DISPOSABLE TEST ONLY', 'version':version,
            'approved_at':(now-timedelta(minutes=1)).isoformat(), 'expires_at':(now+timedelta(hours=1)).isoformat(),
            'policy_sha256':policy_hash, 'artifact_sha256':tags['artifact_sha256'],
            'evaluation_report_sha256':tags.get('evaluation_report_sha256','frozen_import'), 'current_champion':reg.production_version()}
    approve('promote','2')
    reg.promote('2', who)
    assert reg.production_version() == '2'
    from src.model_lifecycle.serving import verify_api_serves
    assert verify_api_serves(ROOT, directory, '2')['ok']
    approve('rollback','1')
    reg.rollback(who, 'DISPOSABLE TEST ONLY', to_version='1')
    assert reg.production_version() == '1'
    assert verify_api_serves(ROOT, directory, '1')['ok']
    assert reg.ledger.verify() == (True, [])
    assert [e['event'] for e in Ledger(tmp_path/'TEST_ONLY_audit.jsonl').entries()] == ['RELEASE_AUTHORIZED','RELEASE_AUTHORIZED']
    assert lifecycle_snapshot(ROOT)['production_version'] == '1'


@pytest.mark.parametrize('scenario', ['invalid', 'geography', 'prospective', 'batch_geography'])
def test_api_failures_are_recorded_without_payload(real_client, historical_body, scenario):
    body = copy.deepcopy(historical_body)
    if scenario == 'invalid':
        body['features'].pop('kWp')
    elif scenario in ('geography','batch_geography'):
        body['features']['lat'] = 19.076
    else:
        body = {'scenario':'prospective_roof', 'roof_id':'PRIVATE_SENTINEL'}
    if scenario == 'batch_geography':
        response = real_client.post('/api/v1/predict/batch', json={'rows':[historical_body,body]})
    else:
        response = real_client.post('/api/v1/predict', json=body)
    assert response.status_code in (409,422)
    last = Ledger(g.audit_path(ROOT)).entries()[-1]
    assert last['event'] == 'REQUEST_REJECTED'
    assert last['details']['code'] == response.json()['error']['code']
    assert 'PRIVATE_SENTINEL' not in json.dumps(last) and 'features' not in last['details']


def test_governance_summary_does_not_publish_private_approvers(real_client):
    r = real_client.get('/api/v1/governance/summary')
    assert r.status_code == 200
    assert r.json()['approval']['configured'] is False
    assert r.json()['lifecycle_registry']['production_version'] == '1'
    assert 'principal_fingerprint' not in r.text and 'activated_by' not in r.text
    assert '/api/v1/governance/summary' not in real_client.get('/openapi.json').json()['paths']


def test_governance_metrics_are_exported(real_client):
    real_client.get('/api/v1/governance/summary')
    text = real_client.get('/metrics').text
    for name in ('solarselect_release_rejections_total', 'solarselect_governance_audit_intact', 'solarselect_governance_audit_failures_total'):
        assert name in text
