# SolarSelect — Monitoring Infrastructure, Dashboard & Alerting Guide

This document describes the operational monitoring stack for the SolarSelect FastAPI backend: Prometheus metrics collection, Grafana visualization, alert rule evaluation, verification procedures, and known limitations.

---

## 1. Monitoring Architecture

```text
Client Requests ──► FastAPI (app/backend/main.py)
                      ├── HTTP Middleware (monitoring/instrumentation.py: install_http_monitoring)
                      │     └── records request counts, route latency, API errors,
                      │         input rejections, and governance rejections
                      ├── Model Wrapper (monitoring/instrumentation.py: MonitoredProvider)
                      │     └── records model readiness, provenance info, inference counts,
                      │         inference failures, inference latency, prediction distribution,
                      │         non-finite outputs, and negative predictions
                      ├── In-Memory Registry (monitoring/metrics.py: Registry / REGISTRY)
                      │     └── thread-safe, dependency-free Prometheus text 0.0.4 serializer
                      └── GET /metrics (hidden from OpenAPI, excluded from request counters)
                                ▲
                                │ HTTP scrape every 15s (path: /metrics)
                                │
                    Prometheus (prom/prometheus:v2.55.1, :9090)
                    ├── Scrape config: monitoring/configs/prometheus.yml
                    └── Alert rules:   monitoring/configs/prometheus_alert_rules.yml (8 rules)
                                ▲
                                │ Internal Docker network: http://prometheus:9090
                                │
                    Grafana (grafana/grafana:11.3.0, :3000)
                    ├── Datasource:    monitoring/provisioning/datasources/prometheus.yml
                    ├── Provider:      monitoring/provisioning/dashboards/solarselect.yml
                    └── Dashboard:     monitoring/dashboards/solarselect_dashboard.json
```

### Privacy & Cardinality Safeguards
- Labels are restricted to bounded vocabularies (`route` template, HTTP `method`, `status` class `2xx`/`4xx`/`5xx`, bounded error `code`, and `variant`).
- No request payloads, raw 29-feature values, credentials, tokens, or filesystem paths are stored or exposed in `/metrics`.
- `GET /metrics` is registered with `include_in_schema=False` so `docs/backend/openapi.json` remains unchanged, and `/metrics` self-scrapes are excluded from `solarselect_http_requests_total`.
- Bounded ML counters and rejection counters are initialized to `0.0` at startup so Prometheus `rate()` / `increase()` detects the very first event cleanly.

---

## 2. Metrics Endpoint & Available Metrics (13 Families)

- **Endpoint:** `GET /metrics` (`text/plain; version=0.0.4; charset=utf-8`), includes `# HELP` and `# TYPE` lines grouped per family and full cumulative histogram buckets (including zero-count lower buckets) plus `+Inf`, `_sum`, and `_count`.
- **Availability during model outage:** Returns `HTTP 200` with `solarselect_model_loaded 0.0` even if model startup fails.

### API Metrics
| Metric Name | Type | Labels | Meaning |
|---|---|---|---|
| `solarselect_http_requests_total` | `counter` | `route`, `method`, `status` (`2xx`/`4xx`/`5xx`) | Total API HTTP requests (excluding `/metrics` scrapes). |
| `solarselect_http_request_duration_ms` | `histogram` | `route` (`le`: `5..5000, +Inf`) | End-to-end HTTP request latency in milliseconds. |
| `solarselect_api_errors_total` | `counter` | `code` | Total API errors (includes 422 validation, 409 governance, and 5xx server errors). |

### ML Model Metrics
| Metric Name | Type | Labels | Meaning |
|---|---|---|---|
| `solarselect_model_loaded` | `gauge` | *(none)* | `1.0` when model provider is ready; `0.0` when unavailable or startup failed. |
| `solarselect_model_info` | `gauge` | `model_name`, `source`, `model_variant`, `registered_version`, `primary_artifact_fingerprint`, `feature_schema_fingerprint` | Constant `1` identity/provenance metric. |
| `solarselect_inferences_total` | `counter` | `variant` | Total individual row predictions completed (counts batch size on `/api/v1/predict/batch`). |
| `solarselect_inference_failures_total` | `counter` | `variant` | Total inference exceptions raised by `provider.predict()`. |
| `solarselect_inference_latency_ms` | `histogram` | `variant` (`le`: `5..5000, +Inf`) | Model `predict()` latency in milliseconds per call. |
| `solarselect_prediction_value` | `histogram` | `variant` (`le`: `-1, 0, 1, 2, 3, 4, 5, 7.5, 10, +Inf`) | Coarse distribution of finite predicted daily specific yields (`kWh/kWp/day`). |
| `solarselect_nonfinite_predictions_total` | `counter` | `variant` | Total `NaN`/`Inf` prediction outputs detected. |
| `solarselect_negative_predictions_total` | `counter` | `variant` | Total negative specific yield predictions (`NEGATIVE_PREDICTION_WARNING`). |

### Governance & Input Validation Metrics
| Metric Name | Type | Labels | Meaning |
|---|---|---|---|
| `solarselect_governance_rejections_total` | `counter` | `code` | Policy rejections (`PREDICTION_PENDING_LAG_POLICY`, `MODEL_VARIANT_NOT_ENABLED`). |
| `solarselect_input_rejections_total` | `counter` | `code` | Validation rejections (`VALIDATION_ERROR`, `INVALID_MODEL_INPUT`, `INVALID_ROOF_INPUT`). |

---

## 3. Prometheus & Grafana Configuration

- **Prometheus scrape & rules ([monitoring/configs/prometheus.yml](configs/prometheus.yml)):** `scrape_interval: 15s`, `scrape_timeout: 10s`, `evaluation_interval: 15s`, job `solarselect-api` scraping `http://api:8000/metrics`, loading `/etc/prometheus/alert_rules.yml` (mounted from `monitoring/configs/prometheus_alert_rules.yml`).
- **Grafana datasource ([monitoring/provisioning/datasources/prometheus.yml](provisioning/datasources/prometheus.yml)):** Auto-provisioned default Prometheus datasource `uid: solarselect-prometheus` pointing to `http://prometheus:9090`.
- **Grafana dashboard ([monitoring/dashboards/solarselect_dashboard.json](dashboards/solarselect_dashboard.json)):** Auto-provisioned into folder **`SolarSelect`** (`uid: solarselect-mon`, `15s` refresh, `Last 1 hour` default range) with 4 sections (18 data panels):
  1. **System Overview:** Model Status (`LOADED`/`UNAVAILABLE`), Total API Requests, Total Inferences, API Error Count, Active Model Information table.
  2. **API Performance:** HTTP Request Rate by Endpoint, HTTP Prediction Latency (single-row `p50`/`p95`/`p99` + separate `batch p95`), Total Requests by Endpoint, HTTP Status Breakdown (`2xx`/`4xx`/`5xx`), API Errors by Error Code (5m).
  3. **Model Monitoring:** Inference Throughput & Failures, Model Inference Latency (`p50`/`p95`), Predicted Yield Distribution (`p10`/`p50`/`p90`, coarse 1 kWh/kWp/day buckets).
  4. **Governance & Input Validation:** Governance Rejections, Input Validation Rejections, Non-Finite Predictions, Negative Predictions, Governance & Input Rejections Over Time (5m).

---

## 4. Alert Rules Overview

See [monitoring/RUNBOOK.md](RUNBOOK.md) for detailed investigation steps for each alert.

| Layer | File | Rules | Evaluation | Notification Delivery |
|---|---|---|---|---|
| **Prometheus rules** | `monitoring/configs/prometheus_alert_rules.yml` | 8 (`ApiDown`, `ModelNotLoaded`, `High5xxRate`, `PredictLatencyP95High`, `InputRejectionSpike`, `InferenceFailures`, `NonFinitePrediction`, `GovernanceRejections`) | Evaluated live by Prometheus every `15s` (windowed 5m; auto-recovers); state visible at `http://localhost:9090/alerts` | **None — Alertmanager is not configured.** |
| **Python in-process rules** | `monitoring/alerts.py` + `monitoring/configs/alert_rules.json` | 9 (7 metric rules + offline `FeatureDriftAlert` & `PerformanceDegradation`) | Evaluated on demand in Python (`alerts.evaluate(...)`); cumulative counters since process start | **None.** |

---

## 5. Operating & Verifying the Monitoring Stack

### Start services
```bash
docker compose up -d --build api prometheus grafana
docker compose ps
```

### Verify Prometheus targets, rules, and queries
```bash
# Validate config and alert rules with promtool
docker compose exec prometheus promtool check config /etc/prometheus/prometheus.yml
docker compose exec prometheus promtool check rules /etc/prometheus/alert_rules.yml

# Check target health (expect solarselect-api = up)
curl -s http://localhost:9090/api/v1/targets | python3 -m json.tool

# Check loaded alert rules and firing state
curl -s http://localhost:9090/api/v1/rules | python3 -m json.tool
```
Or open in your browser:
- Targets: **http://localhost:9090/targets**
- Alerts: **http://localhost:9090/alerts**
- PromQL Graph: **http://localhost:9090/graph**

### Verify Grafana
1. Open **http://localhost:3000** (initial default login `admin` / `admin`, unless changed locally).
2. Open **http://localhost:3000/d/solarselect-mon** (Dashboards → **SolarSelect** → **SolarSelect — MLOps & API Monitoring**).
3. Generate sample traffic if panels show `Insufficient samples` (two bursts separated by `>= 15s` populate all `rate()` / `histogram_quantile()` panels):
   ```bash
   curl -s -X POST http://localhost:8000/api/v1/predict \
     -H "Content-Type: application/json" \
     -d @docs/backend/examples/historical_request.json
   curl -s -X POST http://localhost:8000/api/v1/predict \
     -H "Content-Type: application/json" \
     -d '{"scenario":"prospective_roof","roof_id":"DEMO"}'
   ```

### Stop services
```bash
docker compose down
```

---

## 6. Known Limitations

1. **No Alertmanager / no notification delivery:** Prometheus evaluates the 8 alert rules and exposes `inactive`/`pending`/`firing` state at `/alerts`, but no Alertmanager, email, Slack, webhook, or Grafana alert routing is configured.
2. **Offline-only drift and outcome performance:** `FeatureDriftAlert` (PSI) and `PerformanceDegradation` (MAE ratio) are evaluated offline in Python (`monitoring/drift.py`, `monitoring/performance.py`) and are not exported as Prometheus series; `PerformanceDegradation` requires external actual-yield labels.
3. **In-process metrics reset on restart:** Metrics live in API process memory and reset when the `api` container restarts; multi-worker deployments would require per-worker scraping or a multiprocess collector.
4. **Provisional thresholds:** Rate/latency/drift thresholds other than binary health rules (`ApiDown`, `ModelNotLoaded`, `InferenceFailures`, `NonFinitePrediction`) are engineering defaults pending confirmation by the project owner.
5. **Coarse yield histogram resolution:** `solarselect_prediction_value` buckets are 1.0 kWh/kWp/day wide between 0 and 5, so Grafana's p10/p50/p90 yield quantiles are approximate.
