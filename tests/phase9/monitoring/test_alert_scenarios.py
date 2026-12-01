"""Alert scenario tests: rule logic (Python evaluator) exercised end-to-end through the real FastAPI app.

Scope: these prove the in-process rule logic. Prometheus evaluation is covered by
test_prometheus_alert_rules.py; notification delivery is NOT covered (no Alertmanager exists).
"""
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app.backend.main import create_app
from monitoring import alerts
from monitoring.metrics import REGISTRY
from src.energy_economics.exceptions import Phase5InferenceError
from tests.conftest import StubProvider

ROOT = Path(__file__).resolve().parents[3]


def names(**kw):
    return {a["name"] for a in alerts.evaluate(**kw)}


def by_name():
    return {a["name"]: a for a in alerts.evaluate()}


def test_every_rule_signal_is_computed_and_operator_valid():
    sig = alerts.signals()
    for rule in alerts.load_rules():
        assert rule["signal"] in sig, f"{rule['name']} references unknown signal {rule['signal']}"
        assert rule["op"] in alerts.OPS
        assert isinstance(rule["threshold"], (int, float))
    assert len({r["name"] for r in alerts.load_rules()}) == len(alerts.load_rules())


def test_healthy_traffic_through_real_app_is_quiet(mon_client, valid_body):
    for _ in range(60):
        assert mon_client.post("/api/v1/predict", json=valid_body).status_code == 200
    assert names() == set()


def test_model_unavailable_fires_and_clears_only_after_restart(api_settings):
    class Down(StubProvider):
        def is_ready(self):
            return False
    with TestClient(create_app(api_settings, provider_factory=lambda _: Down())) as c:
        assert c.get("/api/v1/health/ready").status_code == 503
        assert "ModelNotLoaded" in names()
        assert by_name()["ModelNotLoaded"]["severity"] == "critical"
    # Observed application behaviour: a provider that is not ready at startup is discarded and never retried,
    # so recovery means restarting the API with a healthy model (a fresh process has a fresh registry).
    REGISTRY.reset()
    with TestClient(create_app(api_settings, provider_factory=lambda _: StubProvider())) as c:
        assert c.get("/api/v1/health/ready").status_code == 200
        assert "ModelNotLoaded" not in names()


def test_inference_failures_fire_5xx_alert_and_latch_until_restart(api_settings, valid_body):
    class Failing(StubProvider):
        def predict(self, rows, variant):
            raise Phase5InferenceError("simulated inference failure")
    with TestClient(create_app(api_settings, provider_factory=lambda _: Failing())) as c:
        for _ in range(60):
            assert c.post("/api/v1/predict", json=valid_body).status_code == 503
    firing = by_name()
    assert {"InferenceFailures", "High5xxRate"} <= set(firing)
    assert firing["InferenceFailures"]["severity"] == "critical"
    assert firing["High5xxRate"]["value"] == pytest.approx(1.0)
    # Documented limitation: in-process counters are cumulative, so these alerts latch until the process restarts.
    assert "InferenceFailures" in names()
    REGISTRY.reset()                               # == process restart
    assert names() == set()


def test_5xx_alert_clears_as_healthy_traffic_dilutes_it():
    REGISTRY.inc("solarselect_http_requests_total", 5, route="r", method="POST", status="5xx")
    REGISTRY.inc("solarselect_http_requests_total", 95, route="r", method="POST", status="2xx")
    assert "High5xxRate" in names()               # 5% > 1%
    REGISTRY.inc("solarselect_http_requests_total", 900, route="r", method="POST", status="2xx")
    assert "High5xxRate" not in names()           # 0.5% < 1%


def test_latency_alert_fires_and_recovers_when_fast_samples_replace_slow_ones():
    route = "/api/v1/predict"
    REGISTRY.inc("solarselect_http_requests_total", 60, route=route, method="POST", status="2xx")
    for _ in range(60):
        REGISTRY.observe("solarselect_http_request_duration_ms", 900, route=route)
    assert "PredictLatencyP95High" in names()
    for _ in range(2048):                          # reservoir keeps the latest 2048 samples
        REGISTRY.observe("solarselect_http_request_duration_ms", 20, route=route)
    assert "PredictLatencyP95High" not in names()


def test_latency_alert_needs_minimum_traffic():
    REGISTRY.inc("solarselect_http_requests_total", 10, route="/api/v1/predict", method="POST", status="2xx")
    for _ in range(10):
        REGISTRY.observe("solarselect_http_request_duration_ms", 900, route="/api/v1/predict")
    assert "PredictLatencyP95High" not in names()


def test_governance_spike_is_info_severity_only(mon_client):
    for _ in range(30):
        assert mon_client.post("/api/v1/predict", json={"scenario": "prospective_roof", "roof_id": "R"}).status_code == 409
    firing = by_name()
    assert set(firing) == {"GovernanceRejections"}
    assert firing["GovernanceRejections"]["severity"] == "info"
    assert firing["GovernanceRejections"]["value"] == 30


def test_input_rejection_spike_through_app_and_no_false_positive_below_traffic_floor(mon_client, valid_body):
    bad = {**valid_body, "features": {**valid_body["features"], "kWp": -1}}
    for _ in range(20):
        mon_client.post("/api/v1/predict", json=bad)
    assert "InputRejectionSpike" not in names()    # 100% rejected but only 20 requests (< 50 floor)
    for _ in range(40):
        mon_client.post("/api/v1/predict", json=bad)
    assert "InputRejectionSpike" in names()


def test_api_unreachable_cannot_be_detected_in_process():
    """If the API is down nothing can evaluate in-process rules; that case is covered only by Prometheus' ApiDown rule."""
    assert not any("api_down" in r["signal"] or "up" == r["signal"] for r in alerts.load_rules())
    prom = (ROOT / "monitoring/configs/prometheus_alert_rules.yml").read_text()
    assert "alert: ApiDown" in prom and 'up{job="solarselect-api"} == 0' in prom
