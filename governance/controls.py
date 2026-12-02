"""Small local release authorization guard and private, payload-free audit.

The existing lifecycle state machine remains authoritative for quality gates,
artifact loading, promotion and rollback. This module supplies the missing
authorization boundary for the protected registry; disposable test stores keep
their established behavior. Filesystem/OS account security is a deployment duty.
"""
import ctypes
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from src.model_lifecycle.ledger import Ledger

CODES = ('APPROVAL_REQUIRED', 'UNAUTHORIZED_APPROVER', 'POLICY_REVIEW_REQUIRED',
         'APPROVAL_BINDING_MISMATCH', 'APPROVAL_EXPIRED', 'GOVERNANCE_CONFIG_INVALID', 'AUDIT_UNAVAILABLE')
ACTIONS = ('promote', 'rollback')


class GovernanceError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def os_principal():
    """Obtain OS identity rather than trusting --approved-by or USERNAME env."""
    if os.name == 'nt':
        size = ctypes.c_ulong(257)
        buf = ctypes.create_unicode_buffer(size.value)
        if not ctypes.windll.advapi32.GetUserNameW(buf, ctypes.byref(size)):
            raise GovernanceError('UNAUTHORIZED_APPROVER')
        return buf.value
    import pwd
    return pwd.getpwuid(os.geteuid()).pw_name


def config(root):
    value = json.loads((Path(root) / 'configs/governance_policy.json').read_text(encoding='utf-8'))
    if value.get('schema') != 1 or not isinstance(value.get('approvers'), dict) or not isinstance(value.get('approval_records'), dict):
        raise GovernanceError('GOVERNANCE_CONFIG_INVALID')
    return value


def audit_path(root):
    return Path(root) / '.person4-local/governance_audit.jsonl'


def audit(root, event, *, actor='api', **details):
    try:
        return Ledger(audit_path(root)).append(event, actor=actor, **details)
    except Exception:
        from monitoring.metrics import REGISTRY
        REGISTRY.inc('solarselect_governance_audit_failures_total')
        raise GovernanceError('AUDIT_UNAVAILABLE') from None


def _deny(root, code, action, version, actor):
    from monitoring.metrics import REGISTRY
    code = code if code in CODES else 'GOVERNANCE_CONFIG_INVALID'
    REGISTRY.inc('solarselect_release_rejections_total', code=code)
    # Store a principal fingerprint, not user-provided approver text/payloads.
    fingerprint = hashlib.sha256(str(actor).encode()).hexdigest()[:16]
    audit(root, 'RELEASE_REJECTED', actor='release-control', action=action,
          requested_version=version if re.fullmatch(r'[1-9][0-9]*', str(version)) else None,
          code=code, principal_fingerprint=fingerprint)
    raise GovernanceError(code)


def _utc(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('timezone required')
    return result.astimezone(timezone.utc)


def authorize(root, registry_dir, action, version, actor, facts):
    """Check identity, reviewed policy and a version/artifact-bound human record.

    facts() is evaluated only after preliminary authorization, so a blocked
    production attempt never opens/migrates the genuine MLflow store.
    """
    root, registry_dir = Path(root).resolve(), Path(registry_dir).resolve()
    if action not in ACTIONS:
        _deny(root, 'GOVERNANCE_CONFIG_INVALID', 'unknown', version, actor)
    try:
        policy = config(root)
        principal = os_principal()
    except Exception:
        _deny(root, 'GOVERNANCE_CONFIG_INVALID', action, version, actor)
    roster = policy['approvers'].get(principal)
    if not actor or actor != principal or not isinstance(roster, dict) or action not in roster.get('actions', []):
        _deny(root, 'UNAUTHORIZED_APPROVER', action, version, actor)
    review = policy.get('policy_review', {})
    raw = (root / 'configs/retraining_policy.json').read_bytes()
    policy_hash = hashlib.sha256(raw).hexdigest()
    if not review.get('reviewed_by') or review['reviewed_by'] == 'TBD' or review.get('approved_policy_sha256') != policy_hash:
        _deny(root, 'POLICY_REVIEW_REQUIRED', action, version, actor)
    try:
        if _utc(review['reviewed_at']) > datetime.now(timezone.utc):
            raise ValueError('review is in the future')
    except (KeyError, ValueError, TypeError):
        _deny(root, 'POLICY_REVIEW_REQUIRED', action, version, actor)
    record = policy['approval_records'].get(f'{action}:{version}')
    if not isinstance(record, dict):
        _deny(root, 'APPROVAL_REQUIRED', action, version, actor)
    required = ('actor', 'reason', 'approved_at', 'expires_at', 'artifact_sha256',
                'evaluation_report_sha256', 'current_champion', 'policy_sha256', 'version')
    if any(not isinstance(record.get(k), str) or not record[k].strip() for k in required):
        _deny(root, 'APPROVAL_REQUIRED', action, version, actor)
    try:
        now = datetime.now(timezone.utc)
        if not _utc(record['approved_at']) <= now < _utc(record['expires_at']):
            raise ValueError('outside approval interval')
    except (ValueError, TypeError):
        _deny(root, 'APPROVAL_EXPIRED', action, version, actor)
    actual = facts()
    expected = {**actual, 'version': str(version), 'actor': principal, 'policy_sha256': policy_hash}
    if any(record.get(k) != v for k, v in expected.items()):
        _deny(root, 'APPROVAL_BINDING_MISMATCH', action, version, actor)
    audit(root, 'RELEASE_AUTHORIZED', actor='release-control', action=action, requested_version=str(version),
          artifact_sha256=record['artifact_sha256'], policy_sha256=policy_hash,
          approval_fingerprint=hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest())
    return True


def protected_guard(registry, action, version, actor):
    """Enforce against configured real stores; never treat a temp store as real."""
    root = registry.root
    try:
        cfg = config(root)
        # The authentic default cannot accidentally become unprotected through
        # an empty configured list. Additional protected stores may be declared.
        protected = [(root / 'model_registry').resolve(), *[(root / p).resolve() for p in cfg['protected_registry_directories']]]
        if any(not p.is_relative_to(root) for p in protected):
            raise ValueError('protected directory escapes root')
    except Exception:
        # The default genuine location stays protected even with broken config.
        if registry.dir != (root / 'model_registry').resolve():
            return
        _deny(root, 'GOVERNANCE_CONFIG_INVALID', action, version, actor)
    if registry.dir not in protected:
        return

    def facts():
        original = json.loads((root / 'configs/retraining_policy.json').read_text())
        if registry.policy != original:
            raise GovernanceError('APPROVAL_BINDING_MISMATCH')
        info = registry.version_info(version)
        pointer = registry.read_pointer()
        return {'artifact_sha256': info['tags']['artifact_sha256'],
                'evaluation_report_sha256': info['tags'].get('evaluation_report_sha256', 'frozen_import'),
                'current_champion': pointer['version']}
    return authorize(root, registry.dir, action, version, actor, facts)
