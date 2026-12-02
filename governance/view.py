"""Read-only public governance snapshot and API instrumentation; no action endpoints."""
import hashlib
import json
import sqlite3
from pathlib import Path

from fastapi import Request
from governance.controls import audit, audit_path, config, GovernanceError, CODES
from monitoring.metrics import REGISTRY
from src.model_lifecycle.ledger import Ledger

DELIVERABLES = ('AI_GOVERNANCE_FRAMEWORK', 'MODEL_CARDS', 'RESPONSIBLE_AI_FRAMEWORK',
                'MODEL_RISK_ASSESSMENT', 'REGULATORY_COMPLIANCE_MAPPING', 'DATASET_PROVENANCE_REPORT',
                'DRIFT_RESPONSE_POLICY', 'RETRAINING_APPROVAL_POLICY', 'DEPLOYMENT_ROLLBACK_POLICY',
                'INCIDENT_MANAGEMENT_POLICY', 'GOVERNANCE_AUDIT_TRAIL', 'GOVERNANCE_VERIFICATION_REPORT')


def lifecycle_snapshot(root):
    """Inspect the authentic DB/ledger/pointer without MLflow store initialization."""
    root = Path(root)
    directory = root / 'model_registry'
    ledger = Ledger(directory / 'ledger.jsonl')
    intact, problems = ledger.verify()
    if not intact:
        return {'available': True, 'ledger_intact': False, 'pointer_verified': False}
    entries = ledger.entries()
    versions, aliases = [], []
    db = directory / 'lifecycle.db'
    if not db.exists():
        return {'available': False, 'ledger_intact': intact, 'pointer_verified': False}
    with sqlite3.connect(db.resolve().as_uri() + '?mode=ro&immutable=1', uri=True) as conn:
        for name, version in conn.execute('SELECT name,version FROM model_versions ORDER BY version'):
            tags = dict(conn.execute('SELECT key,value FROM model_version_tags WHERE name=? AND version=?', (name, version)))
            versions.append({'name': name, 'version': str(version), 'stage': tags.get('lifecycle_stage'),
                             'evaluation_verdict': tags.get('evaluation_verdict')})
        aliases = [{'name': n, 'alias': a, 'version': str(v)} for n, a, v in conn.execute('SELECT name,alias,version FROM registered_model_aliases')]
    pointer = json.loads((directory / 'production.json').read_text())
    claimed = pointer.pop('pointer_sha256', None)
    actual = hashlib.sha256(json.dumps(pointer, sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest()
    event = next((e for e in entries if e['seq'] == pointer['ledger_seq']), {})
    prod = ledger.desired_production()[0]
    alias_prod = next((a['version'] for a in aliases if a['alias'] == 'production' and a['name'] == pointer['registered_name']), None)
    valid = bool(actual == claimed and event.get('hash') == pointer['ledger_event_hash'] and event.get('version') == prod == pointer['version'] == alias_prod)
    recent = [{k: e[k] for k in ('seq', 'ts', 'event', 'version')} for e in entries[-5:]]
    return {'available': True, 'ledger_intact': intact, 'pointer_verified': valid,
            'production_version': prod, 'versions': versions, 'aliases': aliases,
            'recent_decisions': recent, 'ledger_entries': len(entries), 'genuine_store_mutated': False}


def summary(root):
    root = Path(root)
    policy = config(root)
    chain = Ledger(audit_path(root))
    intact, _ = chain.verify()
    cards_path = root / 'governance/model_cards.json'
    cards = json.loads(cards_path.read_text()) if cards_path.exists() else {'models': [], 'status': 'NOT_PREPARED'}
    registry = lifecycle_snapshot(root)
    configured = bool(policy['approvers'] and policy.get('policy_review', {}).get('approved_policy_sha256'))
    REGISTRY.set_gauge('solarselect_governance_audit_intact', int(intact))
    REGISTRY.set_gauge('solarselect_release_authorization_configured', int(configured))
    return {'scope': policy['deployment_context'], 'model_cards': cards,
            'lifecycle_registry': registry,
            'approval': {'configured': configured, 'status': 'REVIEW_REQUIRED' if not configured else 'VERSION_APPROVAL_STILL_REQUIRED',
                         'policy_review_owner': 'TBD', 'automatic_promotion': False},
            'audit': {'intact': intact, 'entries': len(chain.entries()) if intact else None,
                      'private_records_exposed': False},
            'gosl': policy['gosl'],
            'documents': [f'{name}.md' for name in DELIVERABLES],
            'limitations': ['Known Melbourne campus historical inference only', 'Prospective roofs require an approved lag policy',
                            'No legal compliance or ISO/NIST certification claim', 'Local OS/filesystem control; production gateway/ACL review required']}


def install_governance(app):
    REGISTRY.register_metric('solarselect_release_rejections_total', 'counter', 'Controlled release authorization failures by bounded code.')
    REGISTRY.register_metric('solarselect_governance_audit_failures_total', 'counter', 'Governance audit persistence failures; not evidence of successful recording.')
    REGISTRY.register_metric('solarselect_governance_audit_intact', 'gauge', 'Integrity of the local private governance hash chain at last summary read.')
    REGISTRY.register_metric('solarselect_release_authorization_configured', 'gauge', 'Roster and policy review configured; does not imply any version is approved.')
    REGISTRY.init_counter('solarselect_governance_audit_failures_total')
    for code in CODES:
        REGISTRY.init_counter('solarselect_release_rejections_total', code=code)

    @app.middleware('http')
    async def audit_rejections(request, call_next):
        response = await call_next(request)
        code = getattr(request.state, 'error_code', None)
        if code in {'PREDICTION_PENDING_LAG_POLICY', 'MODEL_VARIANT_NOT_ENABLED', 'UNSUPPORTED_GEOGRAPHY', 'VALIDATION_ERROR', 'INVALID_MODEL_INPUT'}:
            try:
                route = getattr(request.scope.get('route'), 'path', 'unmatched')
                audit(app.state.settings.root, 'REQUEST_REJECTED', request_id=getattr(request.state, 'request_id', None), route=route, code=code)
            except GovernanceError:
                pass  # Original rejection remains; failure metric and degraded audit are explicit.
        return response

    @app.get('/api/v1/governance/summary', include_in_schema=False)
    def governance_summary(request: Request):
        try:
            result = summary(app.state.settings.root)
            provider = getattr(app.state, 'provider', None)
            if provider is not None:
                from src.energy_economics.types import ModelVariant
                provenance = provider.get_provenance(ModelVariant.PRIMARY_EXTRA_TREES)
                result['active_serving'] = {k: provenance.get(k) for k in ('source', 'registered_name', 'registered_version', 'cohort', 'units')}
            else:
                result['active_serving'] = {'status': 'UNAVAILABLE'}
            drift = getattr(app.state, 'drift_report', None)
            result['drift'] = {'status': drift.get('status'), 'mode': drift.get('mode', drift.get('data_mode'))} if drift else {'status': 'NOT_EVALUATED'}
            return result
        except Exception:
            from app.backend.core.errors import APIError
            raise APIError(503, 'GOVERNANCE_UNAVAILABLE', 'Governance evidence is unavailable; inspect operator evidence.') from None
