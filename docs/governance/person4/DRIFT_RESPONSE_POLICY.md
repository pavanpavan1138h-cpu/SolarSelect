# Drift Response and Escalation

Review date: 2026-12-02 (Asia/Calcutta). Context: local academic demonstration. Policy owner: Person 4 role; appointed accountable individual and formal sign-off: TBD.

Use the existing Person 2 ECDF/DKW observation workflow and Person 3 observed-input PSI trigger logic; these are separate methods, not interchangeable statistical claims. Capture evaluation time, HISTORICAL_OFFLINE vs LIVE mode, reference/window hashes, feature list, sample counts, thresholds and exclusions. Replayed/synthetic test windows are not genuine production incidents. LIVE is an operator designation rather than independent telemetry authentication.

1. Detect: inspect `/api/v1/monitoring/drift`, current evaluation/report and alert status. Preserve the baseline/window and relevant bounded metric snapshots.
2. Triage: Person 2 investigates sample adequacy, season/date mix, site/capacity composition, missing/stale features, meter faults and source lineage. Calendar/solar geometry naturally moves with seasons and is excluded from observed-input PSI retraining triggers.
3. Assess: distinguish covariate change from measured performance degradation. No online realized-label feedback system is established. Offline error and historical labels are not current outcome monitoring.
4. Escalate: Person 2 sends evidence through the agreed incident process to Person 3 and model/data owner. Required contact/response rota is TBD. No Alertmanager/notification delivery is configured, so a firing dashboard alert does not prove a message was delivered.
5. Decide: apply the existing trigger policy, minimum samples and cooldown; drift alone does not authorize retraining or promotion. Preserve the champion while investigating.
6. Evaluate and release: use the existing candidate gates, authentic reviewed policy and protected human approval. Re-evaluate drift/performance after deployment; roll back only to an available verified prior version with authorization.

Existing engineering thresholds (including PSI .25 and observed-label MAE ratio1.25) are provisional and await model-owner approval. Do not invent GOSL criteria or escalate an offline demo into a production incident. Test evidence: `test_policy_and_triggers.py`, existing drift/observation tests, final HTTP metrics and governance audit tests. Escalation ownership/notifications remain documented-only until appointed and operationally rehearsed.
