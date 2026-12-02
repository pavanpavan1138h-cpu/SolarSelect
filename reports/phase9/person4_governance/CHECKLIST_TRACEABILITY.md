# Person4 traceability — continuation2026-12-02

56 operational rows follow the supplied six groups9+9+10+9+10+9. COMPLETE covers tested technical implementation or completed evidence-backed assessment; it does not mean risk elimination or legal certification. Current FINAL_MLOPs_NITH counts:46COMPLETE,6PARTIAL,4DOCUMENTED. Docker-dependent checks remain explicit skips. Current raw evidence is in `.person4-local/nith-verification/`; earlier evidence references are retained as history.

| ID | Requirement | Status | Evidence | Remaining gap |
| --- | --- | --- | --- | --- |
| T1.01 | Review existing governance | COMPLETE | AI_GOVERNANCE_FRAMEWORK; source review | Consolidated inherited controls; no platform rewrite |
| T1.02 | Data governance policy | DOCUMENTED | DATASET_PROVENANCE_REPORT | Data policy is present. Formal source-rights review and accountable data-owner sign-off are human requirements. |
| T1.03 | Provenance and licensing | PARTIAL | DATASET_PROVENANCE_REPORT; model hashes | No verified UNISOLAR/Kaggle redistribution/commercial-use grant; Person1 must provide authoritative license or permission. |
| T1.04 | Quality and validation | COMPLETE | Dataset/API regression tests; feature dictionary | Upstream fold-imputation assurance remains a declared residual risk |
| T1.05 | Retention/storage/access | PARTIAL | ObservationStore; privacy/control boundary | Existing bounded observation retention verified. Production ACLs, independently retained audit heads and legally selected retention still need operational/legal approval. |
| T1.06 | Ownership/accountability | PARTIAL | Framework role table; empty roster | Person1–4 role responsibilities exist; actual accountable/reviewer/release appointments remain TBD. |
| T1.07 | Versioning and lineage | COMPLETE | Original hash/signature/pointer plus unchanged smoke references pass; copied-store v1/v2 loading verified. | Production owner appointments remain separate human controls. |
| T1.08 | Approval/release policy | COMPLETE | controls.py; 38 governance tests | Local OS/file boundary; deployment appointments pending |
| T1.09 | Consolidated framework | COMPLETE | AI_GOVERNANCE_FRAMEWORK | Scope and enforcement gaps explicit |
| T2.01 | Two model identities/statuses | COMPLETE | MODEL_CARDS; SQLite aliases | Technical bootstrap distinguished from formal approval |
| T2.02 | Intended/prohibited uses | COMPLETE | MODEL_CARDS; live prospective rejection | Financial/engineering review remains human process |
| T2.03 | Data and evaluation methodology | COMPLETE | MODEL_CARDS; hashed held-out files | Historical lockbox reuse explicitly disclosed |
| T2.04 | Ordered feature types/units | COMPLETE | 29 actual estimator names; MLmodel and dictionary | No invented scaler/signature |
| T2.05 | Output units/meaning | COMPLETE | model tags, metadata, API output | No calibrated individual uncertainty interval |
| T2.06 | Performance/uncertainty | COMPLETE | Final executed notebook, frozen artifact and registered Full coefficients/predictions agree; reporting inconsistency documented. | Person1 must acknowledge the historical reporting erratum; no source metric was overwritten. |
| T2.07 | Anomalies/generalization slices | COMPLETE | Actual per-site/capacity JSON; Sites19/24 assessment | No protected-group or cross-climate fairness claim |
| T2.08 | Correct-model explainability | COMPLETE | Frozen impurity rankings and ElasticNet coefficients | Global, noncausal; correlated/scale biases disclosed |
| T2.09 | Human review and ownership | PARTIAL | Cards and responsible checklist | Model cards/human-review checklist complete; named model, engineering and financial reviewers cannot be invented. |
| T3.01 | R01 Prediction error | COMPLETE | MODEL_RISK_ASSESSMENT; model_evidence.json; test_heldout_quality | Assessment complete; residual mitigation/acceptance disclosed |
| T3.02 | R02 Site/capacity disparity | COMPLETE | MODEL_RISK_ASSESSMENT; MODEL_CARDS; per_site and capacity_groups JSON | Assessment complete; residual mitigation/acceptance disclosed |
| T3.03 | R03 Geographic/climatic extrapolation | COMPLETE | MODEL_RISK_ASSESSMENT; governance/scope.py; live geography test | Assessment complete; residual mitigation/acceptance disclosed |
| T3.04 | R04 Missing/stale historical features | COMPLETE | MODEL_RISK_ASSESSMENT; API validation tests; upstream feature availability dictionary | Assessment complete; residual mitigation/acceptance disclosed |
| T3.05 | R05 Drift/operating change | COMPLETE | MODEL_RISK_ASSESSMENT; monitoring/data_drift.py; test_policy_and_triggers | Assessment complete; residual mitigation/acceptance disclosed |
| T3.06 | R06 Lineage/registry mismatch | COMPLETE | MODEL_RISK_ASSESSMENT; authentic_smoke JSON; current blocked copy test | Assessment complete; residual mitigation/acceptance disclosed |
| T3.07 | R07 Leakage/privacy exposure | COMPLETE | MODEL_RISK_ASSESSMENT; feature dictionary; dataset validation tests; observation source | Assessment complete; residual mitigation/acceptance disclosed |
| T3.08 | R08 Inaccurate financial recommendation | COMPLETE | MODEL_RISK_ASSESSMENT; existing energy economics tests and limitations | Assessment complete; residual mitigation/acceptance disclosed |
| T3.09 | R09 Unsafe roof/layout assumption | COMPLETE | MODEL_RISK_ASSESSMENT; roof-fit tests; /api/v1/limitations | Assessment complete; residual mitigation/acceptance disclosed |
| T3.10 | R10 Incorrect promotion/deployment | COMPLETE | MODEL_RISK_ASSESSMENT; governance tests; original lifecycle tests; DEPLOYMENT_ROLLBACK_POLICY | Assessment complete; residual mitigation/acceptance disclosed |
| T4.01 | India AI Governance Guidelines | COMPLETE | Official2025 PDF; regulatory map | Voluntary/policy nature distinguished |
| T4.02 | DPDP Act | COMPLETE | Official Act and commencement map | Conditional applicability; no compliance assertion |
| T4.03 | DPDP Rules/phases | COMPLETE | Official final Rules2025 Rule1 | Phased dates and data/log retention distinguished |
| T4.04 | CERT-In/cybersecurity | COMPLETE | Official2022 directions; incident map | Covered-entity determination and operational reporting pending |
| T4.05 | NIST AI RMF | COMPLETE | Official NIST page; four-function map | Voluntary, not certified |
| T4.06 | ISO/IEC42001 | COMPLETE | Official ISO public scope | No full licensed-text clause assessment or certification |
| T4.07 | ISO/IEC23894 | COMPLETE | Official ISO public scope | High-level voluntary risk guidance only |
| T4.08 | Personal data/local/commercial scope | PARTIAL | Actual data/log inventory and conditional analysis | Actual data/scope analysis exists; qualified legal applicability, later-text verification and exact deadlines remain external. |
| T4.09 | Citations/gaps/actions | COMPLETE | Dated official references; owner/action map | Legal appointments and subsequent changes remain external |
| T5.01 | Drift response/escalation | DOCUMENTED | DRIFT_RESPONSE_POLICY | Drift detection and insufficient-evidence guards verified; actual escalation contacts and delivered notifications remain unconfigured. |
| T5.02 | Seasonal vs unexpected drift | COMPLETE | Observed-input exclusions and trigger tests | Offline evidence not production change proof |
| T5.03 | Retraining justification | COMPLETE | Multi-signal/cooldown tests | No automatic production retrain executed |
| T5.04 | Candidate evaluation review | COMPLETE | Inherited gate tests; statistical limitation review | Threshold approval remains TBD |
| T5.05 | Human promotion approval | COMPLETE | Missing/unauthorized/expired/mismatched approval tests | Authentic roster intentionally empty |
| T5.06 | Champion/candidate responsibilities | DOCUMENTED | Policy role and stage tables | Champion/candidate technical stages verified; named operating appointments and responsibility acceptance remain human decisions. |
| T5.07 | Candidate rejection | COMPLETE | Inherited failing-gate/stage tests | Champion preserved in isolated scenarios |
| T5.08 | Deployment and rollback | PARTIAL | Disposable copy promotion/API/rollback passes | Original-reference copy promotion, HTTPservev2, rollback and HTTPservev1 pass. Real production authorization and deployment infrastructure are intentionally not exercised. |
| T5.09 | Incident escalation | DOCUMENTED | INCIDENT_MANAGEMENT_POLICY | Incident procedure exists; no appointed commander/security/legal contacts or notification rehearsal may be fabricated. |
| T5.10 | Auditable decisions | COMPLETE | Hash-chain/required-field/redaction/concurrency tests | Independent anchor/ACL retention remains a production duty |
| T6.01 | Prediction/input negative paths | COMPLETE | Actual live17 HTTP checks; API tests | Historical restrictions preserved plus geography guard |
| T6.02 | Champion identity and parity | COMPLETE | Registered version1 live readiness/identity and genuine-record parity pass on8010; frozen API preserved on8000. | No formal human production-release approval is invented. |
| T6.03 | Gates/rejection/approval tests | COMPLETE | Governance and inherited lifecycle suites | Synthetic approvals isolated and labelled |
| T6.04 | Lineage/audit negative tests | COMPLETE | Missing model/lineage and invalid audit tests | Real production bytes never changed |
| T6.05 | Drift insufficient-evidence tests | COMPLETE | Existing trigger/drift tests | No drift-alone retraining or promotion |
| T6.06 | Governance metrics/monitoring | COMPLETE | Fresh native Prometheus target UP; Grafana datasource query returns audit integrity=1; all 11 rules healthy; GovernanceRejections actually firing after explicit negative checks. See current live-verification.json and native promtool execution. | Local monitoring verified. External notification delivery and production infrastructure remain unconfigured; Docker-specific checks are still skipped. |
| T6.07 | Regression and preservation | COMPLETE | Fresh NITH full714-test run:710passed,0failed,4Docker skips,0errors; all435 packaged protected dataset/model/registry files unchanged. Missing dvc.lock recovered byte-for-byte with18 matching DVC outputs. | Docker-specific checks remain unverified under monitoring/deployment gaps. |
| T6.08 | Dashboard/model-card accessibility | COMPLETE | Six-page Streamlit test; governance summary | Read-only cards/docs; no unapproved actions |
| T6.09 | 12 deliverables and traceability | COMPLETE | This directory plus56-row matrix | Completion does not imply full legal or operational enforcement |
