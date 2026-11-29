# SolarSelect operations handoff

## Decision owners (assign named people before live use)

| Decision | Accountable role | Required evidence and action |
| --- | --- | --- |
| Supply actual yield labels | Data owner / site operator | Validate meter readings, site ID, timestamp, units, missing periods, and consent to use; record dataset version. |
| Review drift and prediction errors | Model monitoring owner | Review drift report with baseline/cohort, actual yield error by site and period, alert context, and data quality; record ticket and decision. |
| Approve candidate retraining | Project model owner | Confirm label quality and drift diagnosis; approve frozen training dataset, split, metrics and candidate run before any training. |
| Approve model promotion | Independent reviewer plus model owner | Compare candidate to current champion on held-out sites/time; verify artifacts and rollback candidate; record both approvals and registry version. |
| Execute rollback | Deployment owner on model owner approval | Restore previous approved version and image, verify readiness and a historical prediction, record incident and resolution. |

Names and contacts are **unassigned**. A project maintainer must fill them in before calling the process operational. Alert generation and local tests do not constitute a staffed review. No scheduled retraining, automatic promotion, or automatic rollback is claimed.

## Evidence checklist for the demonstration

1. Record repository commit, DVC lock and `dvc status`. The script change since the frozen run consists of comments and docstrings (the parsed Python program is unchanged). The lock's dependency hash was refreshed and the original output hashes retained. A rerun with this workstation's newer dependencies produced different CSV bytes, so exact reproduction still needs the project's pinned environment.
2. From a copied MLflow directory on a second machine, run `python scripts/portable_mlflow.py --source <transferred-directory> --destination <fresh-directory>`; point MLflow at `sqlite:///<fresh-directory>/mlflow.db` and retrieve both primary runs' visualization PNGs through `MlflowClient`. Retain the source directory as the historical record.
3. Run an approved historical site-day through `/api/v1/predict`, and a separate, explicitly hypothetical 20 m × 15 m roof through `/api/v1/roof-fit`. The historical yield and hypothetical roof geometry are distinct inputs; do not multiply them into an approved new-roof forecast.
4. On a Docker host, start Compose and issue a real API request. In Prometheus, record target health `UP` and a query of the request metric; in Grafana, import the supplied dashboard, select the Prometheus datasource, and save a panel showing live samples with timestamps.
5. Attach the DagsHub DVC object listing or `dvc status -c` result, successful GitHub Actions job IDs and logs, `docker image inspect` result, and GHCR package digest. A workflow file or dashboard JSON is configuration only.
6. The Energy Analysis and Financial Analysis screens show synthetic layout previews. Label any screenshots accordingly; prospective roof predictions remain blocked by the lag-feature policy.
