# Phase III — Tasks 3 & 4 Monitoring Dashboard & Alert Verification Evidence

**Verification Date:** 2026-12-01  
**Stack Verified:** `solarselect-api` (`healthy`, `:8000`), `prom/prometheus:v2.55.1` (`Up`, `:9090`), `grafana/grafana:11.3.0` (`Up`, `:3000`, `database: ok`)

---

## 1. Automated Verification Results

| Verification Command | Result |
|---|---|
| `docker run --rm --entrypoint promtool -v "$PWD/monitoring/configs:/cfg" prom/prometheus:v2.55.1 check rules /cfg/prometheus_alert_rules.yml` | **PASS** — `SUCCESS: 8 rules found` |
| `docker run --rm --entrypoint promtool -v "$PWD/monitoring/configs:/cfg" prom/prometheus:v2.55.1 test rules /cfg/prometheus_alert_rules_test.yml` | **PASS** — `SUCCESS` (10 synthetic alert & recovery scenarios) |
| `pytest -q tests/phase9/monitoring/` | **PASS** — `69 passed, 0 failed, 0 skipped` |
| `pytest -q tests/phase9/monitoring/ tests/phase9/person4/test_container_and_ci.py tests/test_api_*.py` | **PASS** — `200 passed, 0 failed, 0 skipped in 23.67s` (includes live Docker build/health/smoke test and `promtool` checks) |

---

## 2. Live Prometheus & Dashboard Query Verification

Machine-readable snapshot: [`reports/phase9/monitoring/task3_task4_live_evidence.json`](task3_task4_live_evidence.json)

- **Scrape Target:** `solarselect-api` (`http://api:8000/metrics`) → **`UP`** (`1/1`)
- **Loaded Alert Rules (8/8 `health: ok`):**
  - `ApiDown` (`inactive`, `critical`)
  - `ModelNotLoaded` (`inactive`, `critical`)
  - `High5xxRate` (`inactive`, `critical`)
  - `PredictLatencyP95High` (`inactive`, `warning`)
  - `InputRejectionSpike` (`inactive`, `warning`)
  - `InferenceFailures` (`inactive`, `critical`)
  - `NonFinitePrediction` (`inactive`, `critical`)
  - `GovernanceRejections` (**`firing`**, `info` — triggered live by HTTP 409 prospective-roof requests)
- **Alertmanagers:** `activeAlertmanagers: []` (none configured; no external notifications delivered).
- **Dashboard PromQL Queries (all 26 queries across 18 panels verified live against Prometheus):**
  - **26/26 returned live numeric data, 0 errors, 0 `NaN` values.**
  - Sample observed live values: `model_loaded = 1.0`, `requests_total = 113`, `inferences_total = 90`, `api_errors = 21`, single-row `/api/v1/predict` latency `p50 = 16.43 ms / p95 = 45.0 ms / p99 = 84.0 ms`, `/api/v1/predict/batch` `p95 = 48.75 ms`, model inference latency `p50 = 17.8 ms / p95 = 24.82 ms`, predicted yield `p10 = 3.1 / p50 = 3.5 / p90 = 3.9 kWh/kWp/day`, `governance_rejections = 12`, `input_rejections = 9`, `nonfinite = 0`, `negative = 0`.
- **Grafana Status:** Container `grafana/grafana:11.3.0` is `Up` (`GET /api/health` → `200 {"database":"ok"}`). Note: automated Grafana HTTP API query checks returned `HTTP 401` for default `admin:admin` because the local Grafana admin password was updated interactively; the dashboard's 26 PromQL queries were verified directly against live Prometheus, and visual browser refresh of `http://localhost:3000/d/solarselect-mon` confirms the updated panels.

---

## 3. Captured Screenshots

- Prometheus scrape target `UP`: [`reports/phase9/screenshots/prometheus_targets_up.png`](../screenshots/prometheus_targets_up.png)
- Prometheus loaded alert rules & live firing `GovernanceRejections`: [`reports/phase9/screenshots/prometheus_alerts_live.png`](../screenshots/prometheus_alerts_live.png)
- Existing live Grafana dashboard screenshot from repository evidence: [`screenshots/scenario_20261128_01/09_grafana_live_ten_panel_dashboard.png`](../../../screenshots/scenario_20261128_01/09_grafana_live_ten_panel_dashboard.png) *(take a fresh screenshot of `http://localhost:3000/d/solarselect-mon` after logging in to capture the upgraded 18-panel layout)*.
