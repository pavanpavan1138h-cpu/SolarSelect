# Person 2 final screenshot evidence

Seven genuine browser window captures, saved directly from the screenshot tool without compositing, retouching, or concealing failures. The tool returned JPEG bytes; the .jpg extension preserves that original format without re-encoding.

1. `01_fastapi_swagger_prediction.jpg`: Executed prediction request and HTTP 200 response in FastAPI Swagger.
2. `02_registered_model_verification.jpg`: Actual MLflow champion/version and verified model metadata from the registered-model API.
3. `03_data_drift_dashboard.jpg`: Overall drift status, monitored feature counts, and historical/offline provenance.
4. `04_feature_level_drift.jpg`: Feature scores, thresholds, and reference/current distribution plot.
5. `05_stable_vs_drifted_data.jpg`: Stable reference resample and artificially shifted temperature dataset, explicitly labelled SIMULATED.
6. `06_prometheus_grafana_monitoring.jpg`: Actual Grafana monitoring dashboard using its Prometheus datasource, including drift metrics.
7. `07_drift_alert_rule_evaluation.jpg`: Prometheus DataDriftSustained rule, five-minute duration, annotations, and actual PENDING evaluation for mode=SIMULATED. This is the requested rule/evaluation-status fallback; it does not establish alert firing, resolution, notification delivery, or production drift.

Historical/offline and simulated labels remain visible. Simulated shifts do not establish production drift.
