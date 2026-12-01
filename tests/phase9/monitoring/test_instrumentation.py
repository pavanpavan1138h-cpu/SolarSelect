"""API/model metrics: counted correctly, Prometheus-compliant, privacy-safe, and invisible to prediction semantics."""
import importlib
from pathlib import Path
import numpy as np
import pytest
import yaml
from fastapi.testclient import TestClient
from app.backend.main import create_app
from monitoring.metrics import LATENCY_BUCKETS_MS, REGISTRY, Registry
from monitoring.instrumentation import MonitoredProvider, PREDICTION_VALUE_BUCKETS
from src.energy_economics.types import ModelVariant
from tests.conftest import StubProvider

ROOT = Path(__file__).resolve().parents[3]


def test_request_counts_and_latency_recorded(mon_client, valid_body):
    for _ in range(3):
        assert mon_client.post("/api/v1/predict", json=valid_body).status_code == 200
    assert REGISTRY.counter("solarselect_http_requests_total", route="/api/v1/predict", method="POST", status="2xx") == 3
    assert REGISTRY.histogram_count("solarselect_http_request_duration_ms", route="/api/v1/predict") == 3
    assert REGISTRY.counter("solarselect_inferences_total", variant="primary_extra_trees") == 3
    assert REGISTRY.percentile("solarselect_http_request_duration_ms", 0.95, route="/api/v1/predict") > 0


def test_batch_prediction_counts_all_inferences(real_client, historical_body):
    assert real_client.post("/api/v1/predict/batch", json={"rows": [historical_body, historical_body, historical_body]}).status_code == 200
    assert REGISTRY.counter("solarselect_http_requests_total", route="/api/v1/predict/batch", method="POST", status="2xx") == 1
    assert REGISTRY.counter("solarselect_inferences_total", variant="primary_extra_trees") == 3
    assert REGISTRY.histogram_count("solarselect_prediction_value", variant="primary_extra_trees") == 3
    assert REGISTRY.histogram_count("solarselect_inference_latency_ms", variant="primary_extra_trees") == 1


def test_4xx_and_error_codes_counted(mon_client, valid_body):
    bad = {**valid_body, "features": {**valid_body["features"], "kWp": -1}}
    assert mon_client.post("/api/v1/predict", json=bad).status_code == 422
    assert REGISTRY.counter_sum("solarselect_http_requests_total", status="4xx") == 1
    assert REGISTRY.counter("solarselect_api_errors_total", code="VALIDATION_ERROR") == 1
    assert REGISTRY.counter("solarselect_input_rejections_total", code="VALIDATION_ERROR") == 1


def test_roof_input_rejection_counted(mon_client):
    bad_roof = {"roof_id": "R1", "length": 1.0, "width": 1.0, "perimeter_setback": 0.6, "panel_id": "PNL-TRINA-330W"}
    assert mon_client.post("/api/v1/roof-fit", json=bad_roof).status_code == 422
    assert REGISTRY.counter("solarselect_api_errors_total", code="INVALID_ROOF_INPUT") == 1
    assert REGISTRY.counter("solarselect_input_rejections_total", code="INVALID_ROOF_INPUT") == 1


def test_governance_rejection_counted(mon_client):
    assert mon_client.post("/api/v1/predict", json={"scenario": "prospective_roof", "roof_id": "R"}).status_code == 409
    assert REGISTRY.counter("solarselect_api_errors_total", code="PREDICTION_PENDING_LAG_POLICY") == 1
    assert REGISTRY.counter("solarselect_governance_rejections_total", code="PREDICTION_PENDING_LAG_POLICY") == 1


def test_model_identity_and_load_status_observable(mon_client):
    resp = mon_client.get("/metrics")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain; version=0.0.4")
    text = resp.text
    assert "solarselect_model_loaded 1.0" in text and "solarselect_model_info" in text


def test_zero_valued_ml_counters_initialized_on_startup(mon_client):
    text = mon_client.get("/metrics").text
    for metric in (
        "solarselect_inferences_total",
        "solarselect_inference_failures_total",
        "solarselect_nonfinite_predictions_total",
        "solarselect_negative_predictions_total",
    ):
        assert f'{metric}{{variant="primary_extra_trees"}} 0.0' in text


def test_metrics_endpoint_is_hidden_from_openapi(mon_client):
    assert "/metrics" not in mon_client.get("/openapi.json").json()["paths"]


def test_metrics_self_scrape_not_counted_as_api_traffic(mon_client):
    assert mon_client.get("/metrics").status_code == 200
    assert mon_client.get("/metrics").status_code == 200
    assert REGISTRY.counter_sum("solarselect_http_requests_total") == 0.0
    assert REGISTRY.histogram_count("solarselect_http_request_duration_ms", route="/metrics") == 0


def test_prometheus_exposition_well_formed(mon_client, valid_body):
    mon_client.post("/api/v1/predict", json=valid_body)
    text = mon_client.get("/metrics").text
    seen_types = {}
    sample_lines = []
    for line in text.strip().splitlines():
        if line.startswith("# HELP "):
            parts = line.split(" ", 3)
            assert len(parts) == 4 and parts[2].startswith("solarselect_") and parts[3]
        elif line.startswith("# TYPE "):
            parts = line.split(" ")
            assert len(parts) == 4 and parts[2].startswith("solarselect_")
            assert parts[3] in ("counter", "gauge", "histogram")
            assert parts[2] not in seen_types, f"Duplicate # TYPE for {parts[2]}"
            seen_types[parts[2]] = parts[3]
        else:
            name, value = line.rsplit(" ", 1)
            float(value)
            assert name.startswith("solarselect_")
            sample_lines.append(line)
    assert sample_lines
    assert seen_types["solarselect_http_requests_total"] == "counter"
    assert seen_types["solarselect_http_request_duration_ms"] == "histogram"
    assert seen_types["solarselect_model_loaded"] == "gauge"

    # Cross-check with official prometheus_client text parser when available.
    if importlib.util.find_spec("prometheus_client") is not None:
        from prometheus_client.parser import text_string_to_metric_families
        families = list(text_string_to_metric_families(text))
        family_names = {f.name for f in families}
        assert "solarselect_http_requests" in family_names or "solarselect_http_requests_total" in family_names
        assert "solarselect_http_request_duration_ms" in family_names
        assert "solarselect_prediction_value" in family_names
        assert "solarselect_model_loaded" in family_names


def test_histogram_emits_all_cumulative_buckets_including_zeros():
    reg = Registry()
    reg.register_metric("solarselect_test_latency_ms", "histogram", "Test latency histogram.")
    reg.observe("solarselect_test_latency_ms", 42.0, buckets=LATENCY_BUCKETS_MS, route="/test")
    reg.observe("solarselect_test_latency_ms", 6000.0, buckets=LATENCY_BUCKETS_MS, route="/test")
    text = reg.render_prometheus()
    expected_counts = {
        "5": 0, "10": 0, "25": 0, "50": 1, "100": 1,
        "250": 1, "500": 1, "1000": 1, "2500": 1, "5000": 1, "+Inf": 2,
    }
    prev = 0
    for bound, expected in expected_counts.items():
        assert f'solarselect_test_latency_ms_bucket{{route="/test",le="{bound}"}} {expected}' in text
        assert expected >= prev
        prev = expected
    assert 'solarselect_test_latency_ms_sum{route="/test"} 6042.0' in text
    assert 'solarselect_test_latency_ms_count{route="/test"} 2' in text


def test_registry_guards_and_label_escaping():
    reg = Registry()
    with pytest.raises(ValueError):
        reg.inc("solarselect_bad", -1.0)
    with pytest.raises(ValueError):
        reg.set_gauge("solarselect_bad_gauge", float("nan"))
    reg.observe("solarselect_hist", float("nan"), route="/x")
    assert reg.histogram_count("solarselect_hist", route="/x") == 0
    reg.set_info("solarselect_info", note='a"b\\c\nd', empty=None)
    rendered = reg.render_prometheus()
    assert 'empty=""' in rendered
    assert 'note="a\\"b\\\\c\\nd"' in rendered
    reg.reset()
    assert reg.render_prometheus() == ""


def test_no_payload_values_paths_or_secrets_in_metrics(real_client, historical_body):
    real_client.post("/api/v1/predict", json=historical_body)
    text = real_client.get("/metrics").text
    assert "/Users/" not in text and "C:\\" not in text and "mlflow.db" not in text
    assert str(historical_body["features"]["lag1_daily_yield"]) not in text


def test_monitoring_does_not_change_predictions(real_client, real_provider, historical_body, historical_rows):
    import pandas as pd
    r = real_client.post("/api/v1/predict", json=historical_body).json()["predicted_specific_yield_kwh_per_kwp_day"]
    direct = float(real_provider.predict(pd.DataFrame([historical_rows[0]]), ModelVariant.PRIMARY_EXTRA_TREES)[0])
    assert abs(r - direct) <= 1e-8


def test_nonfinite_and_failure_counters():
    class Bad(StubProvider):
        def predict(self, rows, variant):
            if self.value == "boom":
                raise RuntimeError("x")
            return np.array([float("nan")])
    p = MonitoredProvider(Bad(value=0.0))
    p.predict(None, ModelVariant.PRIMARY_EXTRA_TREES)
    assert REGISTRY.counter("solarselect_nonfinite_predictions_total", variant="primary_extra_trees") == 1
    with pytest.raises(RuntimeError):
        MonitoredProvider(Bad(value="boom")).predict(None, ModelVariant.PRIMARY_EXTRA_TREES)
    assert REGISTRY.counter("solarselect_inference_failures_total", variant="primary_extra_trees") == 1


def test_model_unavailable_gauge_and_health(api_settings):
    class Down(StubProvider):
        def is_ready(self):
            return False
    with TestClient(create_app(api_settings, provider_factory=lambda _: Down())) as c:
        assert c.get("/api/v1/health/ready").status_code == 503
        resp = c.get("/metrics")
        assert resp.status_code == 200       # monitoring survives model outage
        assert "solarselect_model_loaded 0.0" in resp.text


def test_provider_startup_exception_sets_model_loaded_zero(api_settings):
    def broken(_settings):
        raise RuntimeError("corrupt model artifact")
    with TestClient(create_app(api_settings, provider_factory=broken)) as c:
        assert c.get("/api/v1/health/ready").status_code == 503
        text = c.get("/metrics").text
        assert "solarselect_model_loaded 0.0" in text
        assert 'model_name="unavailable"' in text


def test_prediction_values_distribution_recorded(mon_client, valid_body):
    mon_client.post("/api/v1/predict", json=valid_body)
    assert REGISTRY.histogram_count("solarselect_prediction_value", variant="primary_extra_trees") == 1
    assert REGISTRY.counter("solarselect_negative_predictions_total", variant="primary_extra_trees") == 1   # stub returns -0.5
    text = mon_client.get("/metrics").text
    for b in PREDICTION_VALUE_BUCKETS:
        assert f'solarselect_prediction_value_bucket{{variant="primary_extra_trees",le="{b}"}}' in text


def test_restart_reinitializes_metrics_cleanly(api_settings, valid_body):
    with TestClient(create_app(api_settings, provider_factory=lambda _: StubProvider())) as c1:
        assert c1.post("/api/v1/predict", json=valid_body).status_code == 200
        assert REGISTRY.counter("solarselect_inferences_total", variant="primary_extra_trees") == 1
    # Simulate process restart with fresh registry state
    REGISTRY.reset()
    with TestClient(create_app(api_settings, provider_factory=lambda _: StubProvider())) as c2:
        text = c2.get("/metrics").text
        assert "solarselect_model_loaded 1.0" in text
        assert 'solarselect_inferences_total{variant="primary_extra_trees"} 0.0' in text


def test_thread_safe_counters():
    import threading
    ts = [threading.Thread(target=lambda: [REGISTRY.inc("c") for _ in range(1000)]) for _ in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert REGISTRY.counter("c") == 8000


def test_prometheus_config_and_compose_alignment():
    prom = yaml.safe_load((ROOT / "monitoring/configs/prometheus.yml").read_text())
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())

    assert prom["global"]["scrape_interval"] == "15s"
    assert prom["global"]["scrape_timeout"] == "10s"
    assert prom["global"]["evaluation_interval"] == "15s"

    jobs = {j["job_name"]: j for j in prom["scrape_configs"]}
    assert "solarselect-api" in jobs
    api_job = jobs["solarselect-api"]
    assert api_job["metrics_path"] == "/metrics"
    assert api_job.get("scheme", "http") == "http"
    targets = [t for sc in api_job["static_configs"] for t in sc["targets"]]
    assert targets == ["api:8000"]

    assert "api" in compose["services"] and "prometheus" in compose["services"]
    prom_svc = compose["services"]["prometheus"]
    assert any("prometheus.yml:/etc/prometheus/prometheus.yml:ro" in v for v in prom_svc["volumes"])
    assert prom_svc["depends_on"]["api"]["condition"] == "service_healthy"
