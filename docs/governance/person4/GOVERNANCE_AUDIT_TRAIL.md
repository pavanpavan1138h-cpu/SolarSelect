# Governance Audit Trail and Evidence Index

Review date: 2026-12-02 (Asia/Calcutta). Context: local academic demonstration. Policy owner: Person 4 role; appointed accountable individual and formal sign-off: TBD.

## Authoritative records and privacy boundary

`model_registry/ledger.jsonl` is the inherited lifecycle write-ahead hash chain; `production.json` and MLflow aliases project its desired production state. It records bootstrap, candidate registration, evaluation and validation. The authentic v1 remains production and v2 validated. Existing actor strings are inherited history, not new formal approvals. `governance/view.py` checks chain, SQLite alias and pointer without opening a writable MLflow client, publishing only safe event/type/version/time fields.

New private `.person4-local/governance_audit.jsonl` records real API rejections and local release-guard decisions. It contains event/time/sequence/actor, nullable version, details and chained SHA-256. Request rejection details contain bounded route/code and generated request ID, not features/roof IDs. Release rejections use an actor fingerprint rather than publishing entered approver text. Required fields/timezones/finite JSON are validated; even rehashed malformed fields are rejected. Windows uses a sidecar byte lock; POSIX uses flock; writes flush/fsync. Multi-host/network-filesystem locking is not verified.

Audit integrity is tamper-evident relative to the current chain and protected head/backups, not tamper-proof or cryptographically signed. A privileged editor can recompute a whole chain; truncating a final event cannot be detected by a standalone chain without an independent anchored head. Filesystem controls and independent backups remain required. No private audit file is exposed by HTTP or included in public dashboard downloads.

`RELEASE_AUTHORIZED` means only that the local approval guard passed; verify subsequent lifecycle promotion/rollback events, actual pointer and API identity for an operational outcome. If audit persistence fails, release authorization fails closed. API rejections continue returning the original contract and increment audit-failure metrics; a failed write is not falsely reported as a recorded request.

## Reproducible evidence index

- `reports/phase9/person4_governance/model_evidence.json`: hashes, runtime, model features/explanation, original vs measured metrics, site/capacity slices, read-only DB rows and discovered actual signatures.
- `live_http_results.json`, `live_frozen_parity.json`, `live_governance_summary.json`, `live_metrics.prom`: actual local HTTP requests, responses and timings, no invented predictions.
- `ui_verification.json`: actual six-page Streamlit AppTest execution, not screenshots.
- `screenshots/`: genuine browser captures when available; filenames/caption must state actual service and scope. No fabricated Grafana view.
- `pytest_*.xml` and `pytest_*.log`: completed test counts and failures, copied from private runtime evidence.
- `CHECKLIST_TRACEABILITY.md/json`:56 statuses and gaps; no literal externally supplied 56-row checklist existed beyond the user's six task groupings, so rows faithfully operationalize those groupings.
- `protected_artifact_verification.json` and `changed_files.json`: extracted-source byte comparison and exact Person4 change inventory, excluding runtime/cache data.

Test approvals are explicit TEST ONLY fixtures, contained in disposable copied registries and separate temporary audit files. They are not authentic human authorization. No approval/rejection history has been fabricated in the genuine model registry. Local rejection-test events are genuine executed denials, not successful release decisions.


## Continuation evidence2026-12-02

TECHNICAL_RESOLUTION_REPORT.md, reproduction_evidence.json, full_cohort_reconciliation.json, lifecycle_package_verification.json, registered_live_parity.json and registered_live_http_results.json contain the new read-only evidence. pytest_regression.xml/log now hold714tests/710passes/4Docker skips/0failures/0errors. The initial failing snapshot is retained as pytest_regression_initial_person4.xml/log. Original-reference promotion/rollback now passes without rebinding any copied smoke files or tags. The original production history remains unchanged.
