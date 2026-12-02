# Retraining and Human Approval Policy

Review date: 2026-12-02 (Asia/Calcutta). Context: local academic demonstration. Policy owner: Person 4 role; appointed accountable individual and formal sign-off: TBD.

## Trigger and evaluation separation

Use `configs/retraining_policy.json` unchanged. A hard trigger is sufficient (manual justified request or sufficiently labelled degradation); otherwise two soft signals are required, subject to minimum samples/cooldown. Existing defaults: at least500 new labelled rows, age90days, PSI>=.25 with300rows, cooldown14days, confirmed MAE ratio1.25 with100labels. Calendar/geometry seasonality alone is excluded. These are provisional inherited thresholds, not newly approved project commitments. No production retraining was authorized or performed here; repository regression tests fit disposable temporary models as required by inherited tests.

Required inherited quality gates cover chronological separation, minimum training/evaluation rows, finite predictions, MAE/RMSE non-regression tolerances2%, R² decrease at most.02, absolute bias at most.30, bootstrap no-significant-worsening check, per-site regression guard and persistence comparison. The source/configuration is authoritative for exact operators/sample criteria. Failing gates produce rejection; candidate/validated states never silently become production. Gate values require reviewed human policy approval.

The label `NON_INFERIOR` in inherited evaluation is interpreted narrowly: the implementation tests that bootstrap MAE worsening is not statistically detected, not formal equivalence or a pre-specified statistical non-inferiority margin. Current v2 relative MAE interval approximately[-22.14%,22.75%] spans substantial improvement and worsening. It is not proof of superiority. Evaluation2022-04-03–23 uses a historically evaluated Phase5 period, not a pristine new lockbox. Record this reuse before accepting future generalization claims.

## Local protected release authorization

`governance/controls.py` protects configured real `model_registry/`. Required: actual OS principal equal to actor, action in approved roster, reviewer/time plus exact SHA of reviewed policy, nonexpired approval record with a reason, and exact version/artifact/evaluation/current-champion/policy bindings. The guard executes before genuine registry SDK access when preauthorization is missing. Existing Person3 stage, report/hash, model-load and smoke controls still apply after authorization.

Roster and authentic approval records are empty; review owner is TBD. Do not populate them with testing names or imitate real approval. The test suite uses explicit synthetic TEST ONLY records and copied registries. Authorized approval is necessary but not sufficient: missing model lineage, failed quality gates or incompatible smoke evidence still block deployment. The `RELEASE_AUTHORIZED` audit event records guard authorization only; actual promotion outcome must be confirmed in the lifecycle ledger/pointer. A later failure is not a completed promotion.

Persons1/3 must supply formal policy review, appointed release principals, approved artifact/evaluation references, reason and valid decision interval through an access-controlled review process. Editing the local JSON is not an independent signed approval system; file and OS protections are prerequisites for stronger deployment governance. No signature verification or two-person cryptographic approval is claimed.


## Reproduction clarification2026-12-02

Cross-platform test reproduction requires exact prediction-tree structures/thresholds/values and the existing1e-12 output tolerance. Same-runtime twin fits retain strict all-statistics equality. Strict frozen impurity-statistic equality is still recorded as false; no inference field uses a relaxed tolerance. Portable CSV conversion preserves the registered input digest, so no smoke reference is rewritten. Existing disposable fitting tests were explicitly authorized; no approved production model was retrained.
