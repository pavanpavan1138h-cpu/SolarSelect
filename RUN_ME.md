# SolarSelect: complete project (original work + Phase 9 Person 3 retraining & versioning)

Everything needed to run is inside this folder: source, datasets, trained models, MLflow records, docs and reports. Python **3.13** is required (macOS: `brew install python@3.13`).

## 1. Set up and verify (about 3 minutes)
```bash
cd SolarSelect
./scripts/quickstart.sh          # creates .venv, installs, runs the 72 new tests, prints registry status
./scripts/quickstart.sh --full   # same + the whole project suite (expected: 659 passed, 4 skipped)
```

## 2. Run the retraining and versioning workflow
```bash
source .venv/bin/activate
python scripts/lifecycle.py status                  # v1 = production, v2 = validated (awaiting approval)
python scripts/lifecycle.py triggers                # should we retrain?
python scripts/lifecycle.py retrain                 # train, register, evaluate, gate (never promotes)
python scripts/lifecycle.py promote --version 2 --approved-by "Your Name"
python scripts/lifecycle.py rollback --approved-by "Your Name" --reason "why"
scripts/run_lifecycle_drill.sh                      # whole promote/rollback story in a throwaway registry
```
Note: `retrain` adds new versions to `model_registry/`. To experiment without touching it, add `--registry-dir /some/other/dir` (run `bootstrap --approved-by "Name"` there first).

## 3. Run the API
```bash
python -m uvicorn app.backend.main:app                 # original API: frozen Phase 5 model
python -m uvicorn app.backend.versioned_main:app       # versioned API: serves model_registry/production.json
# then open http://localhost:8000/docs ; restart after a promotion or rollback
```

## 4. Where to read
| What | File |
|---|---|
| Completion report (start here) | `reports/phase9/person3_retraining/PERSON3_RETRAINING_COMPLETION_REPORT.md` |
| How the system works | `docs/mlops/retraining_and_model_versioning.md` |
| Evaluation of the new model | `reports/phase9/person3_retraining/EVALUATION_REPORT_v2.md` |
| Test results | `reports/phase9/person3_retraining/TEST_RESULTS.md` |
| Policy / thresholds (provisional) | `configs/retraining_policy.json` |
| Original project README | `README.md` |

## 5. What is new vs original
Only new files were added; no original file was changed. Check with `python scripts/verify_no_existing_files_changed.py` (expects 0 modified, 0 missing).

## 6. Known limits
Thresholds are provisional and need owner sign-off; the API has no live actual-yield feedback yet; v2 is validated but not promoted; the Docker image and CI were not updated for the versioned API; MLflow screenshots must be captured by a person (see `reports/phase9/person3_retraining/MLFLOW_REGISTRY_UI_CAPTURE.md`).
