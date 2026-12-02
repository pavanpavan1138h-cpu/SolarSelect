# Retraining, evaluation, versioning and promotion

Phase 9 / Person 3. Everything here is **additive**: no earlier file was edited (verified by `scripts/verify_no_existing_files_changed.py` against `ARCHIVE_MANIFEST.json`). The frozen Phase 5 model, `mlflow.db`, the Person 1/2 registry snapshot and the existing API entry point are read, never rewritten.

## 1. What exists

| Piece | Location |
|---|---|
| Policy (triggers, training, acceptance, promotion thresholds) | `configs/retraining_policy.json` |
| Library | `src/model_lifecycle/` (`triggers`, `dataset`, `training`, `evaluation`, `registry`, `ledger`, `pipeline`, `serving`, `reporting`) |
| CLI | `scripts/lifecycle.py` (`bootstrap status triggers retrain promote rollback reconcile reproduce verify-api report`) |
| Versioned API entry point | `app/backend/versioned_main.py` (`uvicorn app.backend.versioned_main:app`) |
| DVC graph | `pipelines/retraining/dvc.yaml` (root `dvc.yaml` untouched) |
| Registry state | `model_registry/` (MLflow SQLite + artifacts, `ledger.jsonl`, `production.json`, `evaluations/`, `smoke/`) |
| Drill script | `scripts/run_lifecycle_drill.sh` |
| Tests | `tests/phase9/retraining/` (72 tests) |
| Evidence | `reports/phase9/person3_retraining/` |

## 2. Retraining pipeline

```
new labelled data -> prepare_phase3_data (existing DVC stage) -> features.csv
   |
   v  triggers      should we retrain?                      (scripts/lifecycle.py triggers)
   v  dataset       schema + leakage + serving-contract checks
   v  windows       chronological train / unseen evaluation window
   v  train         ExtraTreesRegressor, frozen Phase 5 hyperparameters, seed 42
   v  register      MLflow model version, stage=candidate   (code-free skops package, signature = 29-feature contract)
   v  evaluate      candidate vs production vs persistence on the same unseen window
   v  gate          ACCEPT -> stage=validated | REJECT -> stage=rejected
   ----------------------------------------------- automatic part ends here
   v  promote       human approver names themselves -> production   (scripts/lifecycle.py promote)
   v  restart API   the versioned API reads the pointer at startup
```

Run it: `python scripts/lifecycle.py retrain` (add `--dataset path`, `--train-end/--eval-start/--eval-end`, `--reason "..."`, `--force`).

**Correct dataset.** The pipeline consumes `data/processed/unisolar/peer_cohort/features.csv`, the output of `src/prepare_phase3_data.py`. It never recomputes calendar, solar-geometry, lag or weather features, so training and serving share one feature definition. The loader records the file's SHA-256, MD5 and the MD5 that `dvc.lock` expects (they match), and refuses a dataset that fails any of: required columns, no NaN/inf, unique (site, date), non-negative target, integral calendar fields, feature-dictionary leakage flags (`Is_Predictive_Input=Yes`, `Is_Target_Derived=No`), and the exact value bounds the HTTP API enforces (`HistoricalFeatures`). An updated file of the same schema can be passed with `--dataset`.

**Windows.** Default: the last 21 dates are the evaluation window; the candidate trains on everything before it. Rows are put in canonical (site, date) order so the result does not depend on file sort order.

**Reproducible.** Fixed seed, frozen hyperparameters, canonical ordering, dataset/policy/code hashes in a manifest stored with the run. `scripts/lifecycle.py reproduce` retrains on the frozen Phase 5 window and gets **tree-for-tree identical** forests to the frozen champion (max prediction difference 2e-15), and two fresh runs are identical.

## 3. Retraining triggers (`triggers` section of the policy)

| Trigger | Kind | Fires when | Source of threshold |
|---|---|---|---|
| Performance degradation | **hard** | MAE on >= 100 labelled new rows is > 1.25 x the model's reference MAE | = `PerformanceDegradation` in `monitoring/configs/alert_rules.json` (provisional there) |
| Manual request | **hard** | `--reason "..."` supplied | operator |
| New labelled data | soft | >= 500 labelled site-days after the model's training end | provisional (~1 month of the 22-site cohort) |
| Model age | soft | newest data is >= 90 days past the training end | provisional |
| Input drift | soft | max PSI >= 0.25 on >= 300 rows, observed inputs only | = `FeatureDriftAlert` (provisional there) |

Decision: any hard trigger -> RETRAIN; otherwise >= 2 soft triggers -> RETRAIN; else NO_ACTION. A 14-day cooldown suppresses soft-only retrains. Drift never retrains on its own (the monitoring runbook says drift is not an accuracy verdict). Calendar and solar-geometry features are excluded from the drift scan: they shift every season by construction (PSI > 5 on `month`) and would make the trigger meaningless. The trigger date `as_of` defaults to the newest labelled date, not the wall clock, so decisions are reproducible.

Current data: 1,128 new labelled rows since the champion's training end, drift PSI 3.34 (autumn temperatures), champion MAE ratio 1.00 (reproduces Phase 5's 0.9050) -> RETRAIN on two soft triggers, no performance degradation.

## 4. Evaluation and acceptance criteria (`acceptance` section)

Both models are scored on the same window that **neither** has trained on, metrics as in Phase 5 (kWh/kWp/day; bias = actual - predicted). All checks must pass:

| Check | Rule |
|---|---|
| Window integrity | candidate and champion training ends precede the evaluation window |
| Minimum evidence | >= 300 evaluation rows |
| Finite output | every prediction finite |
| MAE / RMSE non-regression | each at most +2% vs champion |
| R2 non-regression | at most 0.02 below champion |
| No significant regression | 95% paired date-block bootstrap interval of the relative MAE change must not lie wholly above 0 |
| Bias bound | abs(bias) <= 0.30 |
| Site guard | at most 3 sites with MAE worse than +30% (sites with >= 15 rows) |
| Beats persistence | MAE and RMSE below the lag-1 persistence baseline |

Verdicts: `REJECT`; `ACCEPT` / `NON_INFERIOR`; `ACCEPT` / `IMPROVED` (>= 1% MAE gain and an interval wholly below 0). The gate prevents regressions; it cannot prove superiority on a 3-week window, because daily model-vs-model error differences are noisy (the v2 interval is [-22%, +23%]). Thresholds are **provisional** and need project-owner confirmation.

## 5. Registry and versioning

Own store: `model_registry/lifecycle.db` + `model_registry/artifacts/` (MLflow 3.18, SQLite). Registered model `SolarSelect-Yield-PeerCohort`.

| Stage tag `lifecycle_stage` | Meaning | MLflow alias |
|---|---|---|
| `candidate` | trained and registered, not yet evaluated | `candidate` |
| `validated` | evaluation verdict ACCEPT | `validated` |
| `production` | served by the API | `production` |
| `archived` | previously production / superseded | `previous-production` (the immediate predecessor) |
| `rejected` | evaluation verdict REJECT; can never be promoted or restored | none |

Every version records: parameters (hyperparameters, seed, windows, parent version), metrics (`eval_*`), tags (dataset path, SHA-256, DVC MD5, row-key hashes, policy hash, code commit, manifest hash, trigger reasons, artifact SHA-256, evaluation-report SHA-256), run artifacts (`retrain_manifest.json`, `trigger_decision.json`, the evaluation report) and the model package itself (skops format, signature = 29 features, five integer-typed). **v1** is the frozen Phase 5 champion imported byte-verified (its SHA-256 is checked against `frozen_manifest.json`, the registered package is compared tree-for-tree with the frozen file, and the original registry run/model ids are kept as tags).

`model_registry/ledger.jsonl` is an append-only, SHA-256 hash-chained event log (BOOTSTRAPPED, CANDIDATE_REGISTERED, EVALUATED, VALIDATED/REJECTED, PROMOTED, ROLLED_BACK). It is **written first**; MLflow aliases/stages and `production.json` are projections of it, rebuilt by `reconcile` after a crash. Any edit, deletion or reordering of the ledger is detected and blocks every state change and API startup.

## 6. Promotion workflow

`candidate -> validated -> production`, nothing else. `promote --version N --approved-by "Name"` refuses unless:
1. the approver is named (policy `require_named_approver`);
2. version N is `validated` and holds the `validated` alias;
3. its evaluation report is unaltered (SHA-256 matches the registered tag), says `ACCEPT`, describes these exact model bytes, and was scored against the *current* production version (else: "re-evaluate");
4. the model package loads through the full serving verification and reproduces its registered reference predictions (atol 1e-9).

Only then is the ledger entry written and the pointer switched. Candidates, rejected models and unevaluated models cannot reach production. There is no auto-promotion.

## 7. API integration

```bash
python -m uvicorn app.backend.versioned_main:app       # serves the version in model_registry/production.json
LIFECYCLE_DIR=/path/to/model_registry ...                # optional override
python scripts/lifecycle.py verify-api                   # in-process boot + prediction check against the registered reference
```
`app.backend.main` (frozen / MLflow-snapshot modes) is unchanged and remains the default. The versioned provider verifies the pointer, the ledger, the model SHA-256, the MLflow descriptor, the signature, the skops trusted-type allowlist and load-time parity before the service reports READY. Any failure leaves the service NOT_READY (HTTP 503); it never falls back to another model. `/api/v1/model/info` and every prediction's `model` field report `registered_version`, `previous_version`, `activated_by`, `ledger_seq`, training end and the version's evaluation metrics. Only the primary variant is served (the blend returns 409, as in registry mode). **The API reads the pointer at startup, so restart/redeploy it after a promotion or rollback.**

## 8. Rollback procedure

1. Decide the target: default is `previous-production`; any version that has been in production and was not rejected can be named with `--to-version`.
2. `python scripts/lifecycle.py rollback --approved-by "Name" --reason "why"` (reason is mandatory and recorded).
3. The target is fully re-verified (bytes, signature, parity) before anything changes; the ledger gets a ROLLED_BACK entry; aliases and the pointer follow; the abandoned version is tagged `rolled_back=true` with the reason.
4. Restart the API; `python scripts/lifecycle.py verify-api --expect-version N`.
5. A second plain rollback does **not** flip back to the bad version: after a rollback the predecessor of the restored version is the new "previous".

Recovery: `status` shows ledger integrity, aliases and pointer consistency. If the pointer is missing/corrupt or a crash left aliases stale, the API refuses to start serving; `python scripts/lifecycle.py reconcile` rebuilds both from the ledger. If the *ledger* fails verification, stop: restore `ledger.jsonl` from backup/DVC; do not hand-edit it.

## 9. Known limits

- **No label feedback loop yet.** The API's observation store keeps request features only, not realised yields, so the performance trigger runs on labelled rows of the prepared dataset. Closing that loop needs a source of actual yields.
- Thresholds in `retraining_policy.json` are provisional (as are the monitoring alert thresholds they mirror).
- Evaluation windows are short (3 weeks, 21 dates) and a single season; model-vs-model comparisons are not statistically powered.
- Retraining refreshes data only; hyperparameters are the frozen Phase 5 values. Only the peer-cohort primary model is covered (not the ElasticNet fallback or the full-cohort models).
- Code identity: this archive has no `.git`, so runs record the commit stored in `ARCHIVE_MANIFEST.json`; in a checkout, `git rev-parse HEAD` (+ dirty flag) is used.
- The Docker image/CI were not changed: to serve the versioned API in a container, `model_registry/`, `configs/retraining_policy.json` and `src/model_lifecycle/` must be included/mounted. Not exercised here.
- `pipelines/retraining/dvc.yaml` parses and renders (`dvc dag`) but `dvc repro` was not run.
- MLflow/sklearn/skops versions are pinned to the reviewed ones (3.18.0 / 1.7.2 / 0.16.0); other versions are refused at load time.
