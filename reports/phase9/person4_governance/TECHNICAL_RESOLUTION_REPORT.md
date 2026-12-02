# Person4 technical resolution evidence — 2026-12-02

## Exact inference-tree reproduction

The original strict reproduction assertion conflated serving parameters with training impurity statistics. On this Windows/Python3.12 runtime, the corrected CSV conversion produces EXACT equality of all100 trees' child links, feature indices, thresholds, leaf values, sample counts and weighted sample counts. The comparator also checks every remaining structured node field (including missing-value direction), tree metadata and forest parameters. Two fresh test fits remain strictly equal including impurity.

Strict frozen all-statistics equality remains `False` and is reported, not hidden. Impurity differs by at most `6.075140390748857e-13`; impurity is not read when predicting. Maximum held-out prediction difference over1,128 genuine records is `1.7763568394002505e-15` against the existing1e-12 tolerance. No tolerance was added to any tree inference field, no model was rewritten, and `trees_equal` retains its strict default. Negative tests verify that changed thresholds, leaf values and missing-value directions still fail exact inference equality. The test was renamed to state its actual inference-tree contract.

## Registry smoke-import hash

The archived pandas parser uses a fused multiply-add digit accumulator. The available Windows parser rounds the multiply and add separately. `csv_compat.py` reproduces the archive's17-digit accumulator using exact integer arithmetic before binary64 rounding. It is applied only while reading Phase5 lifecycle data; API-supplied numerical features are untouched. See [pandas2.3.3 parser source](https://raw.githubusercontent.com/pandas-dev/pandas/v2.3.3/pandas/_libs/src/parser/tokenizer.c), accessed2026-12-02. The original registered examples and exact golden hash are regression-tested.

Registered hash: `4768dfa8fd7de26bb377a44736cc9935e1a366c95ff011a736ee31513adba0c5`. Current portable hash: `4768dfa8fd7de26bb377a44736cc9935e1a366c95ff011a736ee31513adba0c5`. Native parser diagnostic: `31f66435d11faeef2baa3bc99e06a85d7d21a215d471ab0ceaa7b0889ebfff45`. The strict equality check remains mandatory. Neither registered smoke file nor tag was rebound. Both original v1/v2 packages pass unchanged smoke predictions within1e-9. The v1 skops forest is strictly equal, including impurity, to the approved frozen joblib forest. The real store was read with read-only SQLite; writable SDK activity/serving validation uses an isolated exact copy.

## Full Cohort metric reconciliation

The original executed `notebooks/phase5/final_model_evaluation_and_generalization.ipynb`, cell8 cached HTML table, contains MAE1.1160, RMSE1.9462, R².7416, actual-minus-predicted bias-.3274. These agree with current read-only scoring of the hash-verified frozen final ElasticNet on all1,232 genuine test records. The registered version1 package has exactly the same coefficients/intercept and identical predictions (max difference0). Its source is `models:/m-e43cb55171ca47238eeb66f47dab0b2d`, run `9aad1c6a87414b9ca4277d777d9ea8f1` and alias `campus-tracking-conditional`.

The separate Phase5 CSV/metadata records MAE1.1463, RMSE1.9494, R².7407 and bias-.3144. `src/mlops/register_phase5_mlflow.py` logs metrics from that CSV, explaining why the tracking metrics repeat it rather than deriving fresh packaged-model scores. This is a reconciled **reporting inconsistency**, not evidence of incompatible model bytes. Its exact historical cause is not established. Original CSV/metadata/tracking values remain unchanged; this addendum identifies which figures are supported by the final notebook and actual artifacts. Formal acknowledgement of the reporting erratum belongs to Person1; the Full model remains conditional and excluded from the default API.

## Executed verification and preservation

| Run | Passed | Failed | Skipped | Errors |
| --- | --- | --- | --- | --- |
| full_regression | 710 | 0 | 4 | 0 |
| dedicated_api | 129 | 0 | 0 | 0 |
| focused_core | 52 | 0 | 0 | 0 |


The full suite includes663 inherited tests plus51 Person4 governance cases. Four Docker-dependent tests skipped: three promtool/rule-engine checks and the container build/smoke test. They are not passes. No approved model was retrained; only existing disposable test fits ran under the user's explicit authorization. No production registration, promotion, rollback, source data change or Git operation occurred.

Live verification:17 original-provider cases,17 registered-provider cases and14 additional documentation/drift cases pass; all six Streamlit pages pass AppTest without exceptions. Actual request/response/timing evidence is stored in the JSON files. Registered live parity uses eight genuine held-out records and the original-reference copied registry. Local URLs: frozen API http://127.0.0.1:8000/docs ; registered-provider verification http://127.0.0.1:8010/docs ; Streamlit http://127.0.0.1:8501 . The8010 service uses a private store copy and changes no real production pointer.

Prometheus/Grafana/Docker executables were not found in PATH, standard install locations, Downloads names or the available project workspace. Ports9090/19090 and3000/13000 were unavailable. Existing metrics export, configuration and static monitoring tests are verified; a running external scrape/rule engine/dashboard/notification delivery is not. No new monitoring server installation or public deployment was performed. Provision approved runtimes to verify that remaining integration.

All438 protected files and the original ZIP remain SHA-identical; see `protected_artifact_verification.json`. Exact source/document changes are in `changed_files.json`. This report supersedes the initial technical blockers in earlier Person4 snapshots, whose raw logs remain available as historical evidence.

The original compiler binary/flags are not available for independent build inspection. The FMA conversion diagnosis is inferred from the pandas algorithm and confirmed by exact agreement with the archived232-feature-value digest and stored input examples; it is not a claim of a recovered original build configuration.
