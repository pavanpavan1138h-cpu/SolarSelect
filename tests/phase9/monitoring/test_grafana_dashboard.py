"""Validation tests for Grafana provisioning, datasource config, and SolarSelect dashboard JSON."""
import json
import re
from pathlib import Path
import yaml
from monitoring.instrumentation import DEFAULT_METRIC_DEFINITIONS

ROOT = Path(__file__).resolve().parents[3]
DASHBOARD_PATH = ROOT / "monitoring/dashboards/solarselect_dashboard.json"
DATASOURCE_PATH = ROOT / "monitoring/provisioning/datasources/prometheus.yml"
PROVIDER_PATH = ROOT / "monitoring/provisioning/dashboards/solarselect.yml"
COMPOSE_PATH = ROOT / "docker-compose.yml"


def _allowed_prometheus_series_names():
    allowed = set()
    for name, metric_type, _ in DEFAULT_METRIC_DEFINITIONS:
        allowed.add(name)
        if metric_type == "histogram":
            allowed.update({f"{name}_bucket", f"{name}_sum", f"{name}_count"})
    return allowed


def test_grafana_provisioning_and_compose_config():
    ds_doc = yaml.safe_load(DATASOURCE_PATH.read_text())
    assert ds_doc["apiVersion"] == 1
    ds = ds_doc["datasources"][0]
    assert ds["name"] == "Prometheus"
    assert ds["uid"] == "solarselect-prometheus"
    assert ds["type"] == "prometheus"
    assert ds["access"] == "proxy"
    assert ds["url"] == "http://prometheus:9090"
    assert "localhost" not in ds["url"] and "127.0.0.1" not in ds["url"]
    assert ds["isDefault"] is True

    prov_doc = yaml.safe_load(PROVIDER_PATH.read_text())
    assert prov_doc["apiVersion"] == 1
    provider = prov_doc["providers"][0]
    assert provider["type"] == "file"
    assert provider["options"]["path"] == "/var/lib/grafana/dashboards"

    compose = yaml.safe_load(COMPOSE_PATH.read_text())
    grafana = compose["services"]["grafana"]
    assert "3000:3000" in grafana["ports"]
    assert "./monitoring/provisioning:/etc/grafana/provisioning:ro" in grafana["volumes"]
    assert "./monitoring/dashboards:/var/lib/grafana/dashboards:ro" in grafana["volumes"]
    assert "prometheus" in grafana["depends_on"]


def test_dashboard_structure_sections_and_grid():
    doc = json.loads(DASHBOARD_PATH.read_text())
    assert doc["uid"] == "solarselect-mon"
    assert doc["schemaVersion"] >= 39
    assert doc["refresh"] == "15s"
    assert doc["time"] == {"from": "now-1h", "to": "now"}

    tmpl = doc["templating"]["list"][0]
    assert tmpl["name"] == "DS_PROMETHEUS"
    assert tmpl["type"] == "datasource"
    assert tmpl["query"] == "prometheus"
    assert tmpl["current"]["value"] == "solarselect-prometheus"

    panels = doc["panels"]
    ids = [p["id"] for p in panels]
    assert len(ids) == len(set(ids)), "Duplicate panel IDs found"

    rows = [p["title"] for p in panels if p["type"] == "row"]
    assert rows == [
        "System Overview",
        "API Performance",
        "Model Monitoring",
        "Governance & Input Validation",
    ]

    data_panels = [p for p in panels if p["type"] != "row"]
    assert len(data_panels) == 22  # existing19 plus three Person4 governance panels
    for p in data_panels:
        gp = p["gridPos"]
        assert 0 <= gp["x"] < 24 and 1 <= gp["w"] <= 24 and gp["x"] + gp["w"] <= 24
        assert gp["h"] >= 4
        assert p["datasource"] == {"type": "prometheus", "uid": "${DS_PROMETHEUS}"}
        assert p["targets"], f"Panel {p['title']} has no targets"
        assert p.get("description"), f"Panel {p['title']} is missing description"


def test_all_dashboard_promql_queries_reference_real_metrics_and_guard_quantiles():
    doc = json.loads(DASHBOARD_PATH.read_text())
    allowed = _allowed_prometheus_series_names()
    referenced = set()

    for panel in doc["panels"]:
        if panel["type"] == "row":
            continue
        for target in panel["targets"]:
            expr = target["expr"].strip()
            assert expr, f"Empty PromQL in panel {panel['title']}"
            metrics = set(re.findall(r"solarselect_[a-zA-Z0-9_]+", expr))
            assert metrics, f"No solarselect_* metric found in {panel['title']}: {expr}"
            unknown = metrics - allowed
            assert not unknown, f"Unknown metric(s) {unknown} in panel {panel['title']}"
            referenced.update(metrics)
            if "histogram_quantile(" in expr:
                assert "> 0" in expr, f"Quantile query in {panel['title']} lacks > 0 sample guard to avoid NaN"

    # Confirm core API, ML, and governance metrics are all covered in the dashboard
    for required in (
        "solarselect_model_loaded",
        "solarselect_model_info",
        "solarselect_http_requests_total",
        "solarselect_http_request_duration_ms_bucket",
        "solarselect_api_errors_total",
        "solarselect_inferences_total",
        "solarselect_inference_failures_total",
        "solarselect_inference_latency_ms_bucket",
        "solarselect_prediction_value_bucket",
        "solarselect_governance_rejections_total",
        "solarselect_input_rejections_total",
        "solarselect_nonfinite_predictions_total",
        "solarselect_negative_predictions_total",
        "solarselect_data_drift_status",
        "solarselect_data_drift_drifted_features",
        "solarselect_data_drift_valid_observations",
        "solarselect_data_drift_last_evaluation_timestamp_seconds",
        "solarselect_data_drift_evaluation_failures_total",
    ):
        assert required in referenced, f"Expected metric {required} not referenced in dashboard"


def test_manual_drift_panel_uses_instant_values_not_historical_statuses():
    doc = json.loads(DASHBOARD_PATH.read_text())
    panel = next(p for p in doc["panels"] if p["id"] == 19)
    assert panel["title"] == "Manual Data Drift Evaluation"
    assert all(t["instant"] is True for t in panel["targets"])
    assert panel["targets"][0]["expr"] == "solarselect_data_drift_status == 1"
    assert panel["fieldConfig"]["defaults"]["noValue"] == "Not evaluated"
