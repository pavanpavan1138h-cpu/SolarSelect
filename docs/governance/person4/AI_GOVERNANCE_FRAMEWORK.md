# SolarSelect AI Governance Framework

Review date: 2026-12-02 (Asia/Calcutta). Context: local academic demonstration. Policy owner: Person 4 role; appointed accountable individual and formal sign-off: TBD.

## Scope and accountable decisions

This framework governs the integrated ZIP export with Person 3 retraining, the Person 2 API/drift workflow and existing monitoring. It authorizes no production model change. GOSL is undefined; its acceptance criteria require an authoritative owner definition. The archive is not its own Git checkout. Its manifest identifies source commit `b5fd39b7c9377e4be7691bd44031e04f7472288d`; the parent workspace Git repository is not valid release lineage for this export.

| Role | Responsibility | Appointment / decision authority |
| --- | --- | --- |
| Person 1 | Source rights, dataset/DVC lineage, approved frozen models, registry handoff | Role assignment supplied; individual/data-rights sign-off TBD |
| Person 2 | API contract, inference parity, input validation, observation/drift evidence | Role assignment supplied; operational owner TBD |
| Person 3 | Candidate windows/training/evaluation, versioning, deployment/rollback execution | Role assignment supplied; release executor TBD |
| Person 4 | Risk register, cards, control evidence, regulatory mapping and review | Role assignment supplied; accountable reviewer TBD |
| Independent model/release approver | Confirm policy thresholds and evaluate bound evidence before release | TBD; empty real allowlist intentionally blocks release |
| Incident/security and qualified legal reviewers | Incident coordination, legal applicability and deadlines | TBD; no invented contacts or approvals |

## Enforced controls and boundary

Reuses strict numeric API schemas, frozen hashes, verified skops packages, lifecycle stage checks and Person 3 evaluation gates. The new protected-registry guard checks actual OS identity, allowed action, reviewed policy hash, approval interval and version/artifact/evaluation/current-champion bindings. The production roster and approval records are empty. A typed approver name is not authority. The governance panel is read-only, with no promotion or registration buttons.

The trust boundary is the local OS account and protected filesystem. This is not authenticated multi-user release management. Anyone with write permission to source/configuration/SQLite can bypass application checks; Person 3 must implement restricted accounts/ACLs, protected review/CI and independently retained evidence before deployment. Disposable registries intentionally retain test/development behavior and must not be served as real production by an operator. Merely changing the registry path does not grant deployment authorization.

## Data handling and change control

Use original source records and retain DVC/feature/model/evaluation hashes. Do not mix the Kaggle benchmark with UNISOLAR training. Rights clearance is required before distribution or commercial use. Raw telemetry and model artifacts are immutable in this task. Validate site/date chronology, feature availability, feature order, finite values and target separation. Do not infer data quality from a successful prediction. Unverified or stale lags require investigation rather than invented values.

Telemetry is stored locally with bounded retention (30 days / 20,000 rows, evaluation window 7 days / 2,000 rows). This is an engineering setting, not a statutory retention determination. Private governance evidence uses `.person4-local/`; it must not enter Git/public dashboards. Retain release decisions/model pointers/evaluations for model lifetime plus a disposition period approved by records/legal owners (TBD). No automated governance-audit deletion or verified Windows ACL enforcement is claimed. Apply legal hold before deletion; minimize personal fields and log no prediction payloads in the audit.

## Architecture

```mermaid
flowchart LR
  D[DVC data and frozen metadata] --> F[Frozen inference / verified registry provider]
  I[Strict input and historical scope checks] --> F
  F --> API[FastAPI and existing Streamlit]
  O[Observations and drift] --> E[Person 3 candidate evaluation]
  E --> G[Protected local approval guard]
  G --> L[Lifecycle ledger and production pointer]
  L --> F
  API --> A[Private rejection audit and bounded metrics]
  L --> V[Read-only governance summaries and model cards]
  A --> V
```

Review changes to source rights, geography, feature definitions, model algorithms, datasets, policy thresholds or serving providers as governed changes. Review on any incident or scope change and before each release; a quarterly review is a proposed operational cadence, not an automatically scheduled job. See the other eleven deliverables and the 56-row traceability matrix for evidence and gaps. A policy document does not prove control enforcement.


## Continuation status2026-12-02

The three technical blockers have been investigated: exact inference-tree reproduction and original smoke hashes now verify; Full Cohort metrics agree with the executed final notebook and actual frozen/registered model, with the historical reporting inconsistency preserved as an erratum. Current evidence and the45/56 complete matrix are linked in GOVERNANCE_VERIFICATION_REPORT.md. Human appointments, authentic policy/release approvals, source rights, legal review and monitoring infrastructure remain requirements.
