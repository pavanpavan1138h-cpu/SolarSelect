# MLflow UI capture (page text, not a screenshot)

Source: `mlflow server` on `model_registry/lifecycle.db`, page `#/models/SolarSelect-Yield-PeerCohort`, MLflow 3.18.0, read from the live UI on 2026-12-02 after `scripts/lifecycle.py bootstrap` + `retrain`. The agent's browser could not save an image file, so genuine screenshots must be taken by a person (command at the bottom).

Registered model: `SolarSelect-Yield-PeerCohort`

| Version | Alias | `lifecycle_stage` | Notable tags |
|---|---|---|---|
| 2 | `validated` | validated | train_end 2022-04-02, train_rows 6003, eval 2022-04-03..2022-04-23, dataset_sha256 `40b0367f...`, dataset_dvc_md5 `8869a196...`, policy_sha256 `c85b762a...`, git_commit `b5fd39b7...`, seed 42, parent_version 1, trigger_reasons `new_labelled_data,feature_drift`, evaluation_verdict ACCEPT, artifact_sha256 `e417944e...` |
| 1 | `production` | production | source frozen_phase5_import, train_end 2022-02-28, train_rows 5328, frozen_joblib_sha256 `39b4a11b...`, dvc_model_md5 `420ea113...`, original_registry_run_id `4b451f68...`, artifact_sha256 `77b1294e...` |

To capture screenshots yourself (registry page and the run comparison / parallel-coordinates view for the two runs):

```bash
mlflow server --backend-store-uri sqlite:///$PWD/model_registry/lifecycle.db --default-artifact-root $PWD/model_registry/artifacts --port 5055
# open http://127.0.0.1:5055/#/models/SolarSelect-Yield-PeerCohort and the SolarSelect-Retraining experiment
```
