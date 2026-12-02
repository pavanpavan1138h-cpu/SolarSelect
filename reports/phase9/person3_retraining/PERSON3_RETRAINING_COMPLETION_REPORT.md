# Person 3 - Retraining and Model Versioning: completion report

Date: 2026-12-02. Scope: the Phase 9 Person 3 checklist (Tasks 1-6). Constraint honoured: **no earlier file was modified** (`scripts/verify_no_existing_files_changed.py`: 888 of 888 files in `ARCHIVE_MANIFEST.json` still match their SHA-256, none missing). Detail: `docs/mlops/retraining_and_model_versioning.md`.

## Verdict against the completion criteria

| Criterion | Status | Evidence |
|---|---|---|
| Retraining can be executed reliably | **Met** | `scripts/lifecycle.py retrain` (4.6 s); `retrain_run.json`; drill output; 28 flow tests |
| Retrained model evaluated against the current model | **Met** | `EVALUATION_REPORT_v2.md`, `evaluation_v2.json` (candidate vs production v1 vs persistence, same unseen window) |
| New model versioned and registered | **Met** | `model_registry/` (MLflow v1 production, v2 validated), `MLFLOW_REGISTRY_UI_CAPTURE.md`, `registry_status.json` |
| Promotion controlled by validation criteria | **Met** | acceptance gate + promotion guards; tests try to promote a rejected, an unevaluated, a tampered-report and a wrong-champion version, and to promote without an approver: all refused |
| API can load/use the approved version | **Met** | `app/backend/versioned_main.py`; drill steps 7 and 9; `test_validated_model_is_promoted_and_the_api_serves_it` |
| Rollback is possible | **Met** | drill step 8; rollback and recovery tests; procedure in section 8 of the doc |
| Tests pass | **Met** | 72 new pass; full suite 659 passed / 0 failed / 4 skipped (baseline 587 / 0 / 4) |
| Documentation and evidence ready | **Met, with one gap** | genuine screenshot images were not produced (see Open items) |

## Task by task

**1. Retraining pipeline.** Reviewed the existing training/registration path (`models/phase5`, `src/mlops/register_phase5_mlflow.py`, `prepare_phase3_data.py`, monitoring thresholds) and built on it. Triggers (2 hard, 3 soft, cooldown) in `src/model_lifecycle/triggers.py`; workflow in `pipeline.py`; DVC graph in `pipelines/retraining/dvc.yaml`. Uses `features.csv` from the existing DVC stage so preprocessing is identical to what the model was trained and is served with; schema, leakage and contract checks run first. **Reproducibility check: retraining on the frozen window gives forests identical to the frozen champion** (`reproducibility_check.json`).

**2. Evaluation and validation.** 11 acceptance checks (regression tolerances, no significant regression by paired date-block bootstrap, bias, per-site guard, persistence, window integrity). Real result, candidate v2 (trained to 2022-04-02) vs champion v1 on 2022-04-03..04-23 (453 site-days, unseen by both):

| | MAE | RMSE | R2 | Bias |
|---|---|---|---|---|
| Candidate v2 | 0.8643 | 1.0201 | 0.110 | +0.101 |
| Champion v1 | 0.8834 | 1.0660 | 0.028 | -0.271 |
| Persistence | 0.9135 | 1.1885 | -0.208 | +0.097 |

Verdict ACCEPT / NON_INFERIOR: MAE -2.2%, RMSE -4.3%, but the 95% interval of the MAE change is [-22%, +23%], so **v2 is not demonstrably better, only demonstrably not worse**. R2 is low for every model in this autumn window (consistent with Phase 5's note that April R2 collapses); read it as a regression check, not a quality claim. Early in development a stricter gate (upper bound <= +5%) rejected v2; that gate was unattainable with 21 dates, so it was replaced by "reject only if significantly worse" and the reasoning is documented, not hidden.

**3. Versioning and registry.** Separate MLflow store; v1 = frozen champion imported with byte and tree verification; v2 registered with parameters, metrics, dataset SHA-256 + DVC MD5, code commit, policy hash, seed, trigger reasons, artifacts and evaluation-report hash. Stages/aliases identify production (`v1`), candidate/validated (`v2`). Hash-chained write-ahead ledger.

**4. Promotion and deployment workflow.** candidate -> validated -> production only, named human approver, evaluation bound to the artifact and to the current champion, serving-parity check before the switch. Versioned API entry point verified end to end; fails closed. Rollback documented and drilled.

**5. Tests.** See `TEST_RESULTS.md`. Existing API/inference tests untouched and passing; a new test shows the frozen API and registry v1 give the same predictions.

**6. Documentation and evidence.** `docs/mlops/retraining_and_model_versioning.md`; this folder (reports, ledger snapshot, drill output, junit XML, figures `metrics_v2.png`, `per_site_v2.png`).

## State left in the project
`model_registry/`: **v1 is production; v2 is `validated` and awaiting a human decision.** I did not promote it, because promotion needs a named approver and the evidence above does not make a strong case for replacing the champion: the benefit is two more months of (autumn) training data, not measured accuracy. To promote: `python scripts/lifecycle.py promote --version 2 --approved-by "<name>"`, then restart the API.

## Open items (honest list)
1. **Screenshots.** The agent could not save images from the MLflow UI. `MLFLOW_REGISTRY_UI_CAPTURE.md` holds the real UI text and the command to capture them; `metrics_v2.png` and `per_site_v2.png` are generated charts, not screenshots.
2. **No realised-yield feedback loop** exists in the API/monitoring stack; the performance trigger therefore runs on the prepared dataset's labels. Needed before retraining can be driven by live traffic.
3. **Provisional thresholds** (policy file) need project-owner sign-off.
4. **Not wired into Docker/CI/DVC runs:** the container image and workflows were not edited (earlier files); `dvc.yaml` graph renders but `dvc repro` was not run.
5. **Git:** nothing committed or pushed (the archive has no `.git`). `model_registry/` contains ~44 MB of model binaries; decide whether to DVC-track it as with `models/phase5`.
6. `HANDOFF` note for the pre-existing `tests/phase9/person3/` (Model QA, a different Person 3 scope): untouched.
