# SolarSelect monitoring runbook

## datadriftsustained

Prometheus evaluates `DataDriftSustained` continuously. It requires DRIFTED status
from the ECDF/DKW detector, at least 100 valid rows per input, a report younger
than 10 minutes, and five uninterrupted minutes of the condition. The alert's
bounded `mode` label distinguishes LIVE, HISTORICAL_OFFLINE and SIMULATED data.
Evaluate a current persisted source at least every 10 minutes while monitoring;
there is no automatic evaluation schedule. A stale, stable, insufficient or
invalid result clears the alert. This is a warning for investigation, not an
accuracy verdict or retraining trigger. Review feature scores, data quality and
seasonality in MLOps Centre. LIVE is operator-declared; simulated traffic never
proves production drift. No Alertmanager/notification channel is configured, so
delivery remains unverified.

How alerts are evaluated today (read this first):

| Layer | What it is | Status |
|---|---|---|
| In-process rules | `monitoring/alerts.py` + `configs/alert_rules.json` — 9 rules evaluated on demand in Python (`alerts.evaluate(drift=..., performance=...)`). Source of truth for names, severities, thresholds. | Implemented and unit-tested. Not called on a schedule by the API. |
| Prometheus rules | `configs/prometheus_alert_rules.yml` — 8 rules (7 mirrored from the JSON + `ApiDown`), loaded via `rule_files`, evaluated every 15 s. Firing state is visible at <http://localhost:9090/alerts> and as the `ALERTS` series. | Implemented; `promtool` unit-tested; evaluation observed live (see `reports/phase9/monitoring/TASK3_TASK4_EVIDENCE.md`). |
| Alertmanager / notifications | Email, Slack, pager, Grafana alerting. | **Not configured. No notification is delivered anywhere.** Someone must watch the dashboard or the Prometheus `/alerts` page. |

`FeatureDriftAlert` and `PerformanceDegradation` exist only in the Python rules: PSI and MAE are not exported as Prometheus series, and `PerformanceDegradation` needs real actual-yield labels. Prometheus rules are windowed (5 m) so they clear on their own; the Python rules read cumulative counters since process start, so counter-based ones (`InferenceFailures`, `NonFinitePrediction`, `GovernanceRejections`) stay latched until the API restarts. Thresholds other than the binary health rules are **provisional** and need confirmation by the project owner.

## Investigating any alert

1. <http://localhost:9090/alerts> — which rule, since when, with what value.
2. Grafana dashboard <http://localhost:3000/d/solarselect-mon> (login `admin`/`admin` locally) — find the section matching the alert.
3. API state: `curl -s localhost:8000/api/v1/health/ready`; logs: `docker compose logs --tail=200 api` (JSON events: `startup_failed`, `request_failed`, `http_request`).
4. Raw metrics: `curl -s localhost:8000/metrics | grep solarselect_`.

| Alert | Severity | Fires when (Prometheus rule) |
|---|---|---|
| ApiDown | critical | scrape target `up == 0` for 1 m |
| ModelNotLoaded | critical | `solarselect_model_loaded < 1` for 1 m |
| High5xxRate | critical | 5xx ratio > 1 % over 5 m, ≥ 50 requests, for 2 m |
| InferenceFailures | critical | any inference exception in 5 m |
| NonFinitePrediction | critical | any NaN/Inf prediction in 5 m |
| PredictLatencyP95High | warning | `/api/v1/predict` p95 > 500 ms over 5 m, ≥ 50 requests, for 5 m |
| InputRejectionSpike | warning | > 20 % of requests rejected by validation over 5 m, ≥ 50 requests, for 5 m |
| GovernanceRejections | info | any HTTP 409 lag-policy rejection in 5 m |
| FeatureDriftAlert | warning | max PSI ≥ 0.25 (Python only, offline) |
| PerformanceDegradation | critical | MAE ratio > 1.25 vs reference (Python only, needs labels) |

## ApiDown
**Meaning:** Prometheus cannot scrape `api:8000`; in-process metrics and alerts are unavailable, so this is the only rule that can detect it.
**Respond:** `docker compose ps` and `docker compose logs api`; if the container exited, check for a missing `models/` file (`dvc pull`) or a SHA-256 mismatch in `startup_failed`; `docker compose up -d api`.

## ModelNotLoaded
**Meaning:** the API is up but the frozen model provider is not ready; predictions return 503.
**Respond:** `GET /api/v1/health/ready` and the `startup_failed` log event; verify artifact SHA-256 against `app/backend/model_loaders/frozen_manifest.json`; in registry mode verify the MLflow DB and artifact paths. Do not swap models without Person 1's approval. A model that failed to load at startup is not retried: after fixing the cause, restart the API (`docker compose restart api`).

## High5xxRate
**Meaning:** more than 1 % of requests are server errors.
**Respond:** logs for `request_failed`, `error_code` `INVALID_MODEL_OUTPUT` / `MODEL_UNAVAILABLE`; dashboard *HTTP Status Breakdown* and *API Errors by Error Code*; re-run `tests/test_api_*.py` against the build.

## InferenceFailures
**Meaning:** the frozen model raised an exception on validated input, which should never happen.
**Respond:** capture `exception_type` from logs; reproduce with `tests/phase9/person3`; check scikit-learn/numpy versions against `requirements.txt`.

## NonFinitePrediction
**Meaning:** the model returned NaN/Inf (the API converts these to `INVALID_MODEL_OUTPUT`).
**Respond:** stop serving the affected variant; compare against the frozen artifact with `tests/phase9/person3/test_reproducibility_and_parity.py`.

## PredictLatencyP95High
**Meaning:** single-row `/api/v1/predict` p95 exceeded 500 ms (measured baseline ≈ 28 ms). Batch requests are not covered.
**Respond:** check CPU saturation and ExtraTrees `n_jobs=-1` contention on the host; check client batch sizes (max 100).

## InputRejectionSpike
**Meaning:** clients are sending payloads that fail validation (HTTP 422).
**Respond:** dashboard *API Errors by Error Code* and `/metrics` `solarselect_api_errors_total{code}`; compare client payloads with `GET /api/v1/model/schema`. Never loosen validation to silence it.

## GovernanceRejections
**Meaning:** prospective-roof requests were blocked by the pending lag policy (HTTP 409). Informational.
**Respond:** expected until the lag policy is decided; rising counts show demand for the blocked feature — escalate to the policy owner. Never bypass the guard.

## FeatureDriftAlert
**Meaning:** a feature distribution differs from the training baseline (PSI ≥ 0.25). Evaluated offline in Python only.
**Respond:** run the comparison on the live window (`MonitoredProvider.window.frame()`, see `monitoring/scripts/generate_reports.py`); expect seasonal drift outside May–Dec; confirm with labels before acting. No automatic retraining.

## PerformanceDegradation
**Meaning:** live MAE is more than 25 % above the held-out reference (0.905). Needs actual yields; inert otherwise.
**Respond:** review residuals by site/season and escalate to Person 1 for a governed retraining decision. Never auto-promote.
# Person 4 audit alerts

## governanceauditpersistencefailure

Freeze model release attempts and inspect private audit storage availability, permissions and disk space. Preserve available records. A failed write is not a successfully recorded decision. Follow `docs/governance/person4/INCIDENT_MANAGEMENT_POLICY.md`; security/incident contacts remain TBD. Alert notification delivery is not configured.

## governanceauditintegrityfailure

Freeze releases and preserve the suspect chain, lifecycle head and independently retained copies. Never rewrite genuine history to repair a mismatch. The integrity gauge updates at the last governance-summary read, not continuously. Follow `docs/governance/person4/GOVERNANCE_AUDIT_TRAIL.md`. Independent audit anchoring and access protection are deployment requirements.
