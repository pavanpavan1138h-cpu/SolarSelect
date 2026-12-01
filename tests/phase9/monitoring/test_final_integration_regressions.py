"""Regressions for confirmed final-integration monitoring and verifier defects."""
import json
import logging
from pathlib import Path
import pytest
import yaml
from fastapi.testclient import TestClient
from app.backend.main import create_app
from monitoring.metrics import Registry, REGISTRY
from scripts.verify_registered_backend import normalize_openapi_reason_phrases
from tests.conftest import StubProvider

ROOT = Path(__file__).resolve().parents[3]

@pytest.mark.parametrize("value,counts", [(10000, [0,0,0]), (10, [0,1,1]), (1, [1,1,1])])
def test_histogram_retains_zero_and_boundary_buckets(value, counts):
    registry = Registry()
    registry.observe("latency", value, buckets=(5,10,100))
    text = registry.render_prometheus()
    for bound, count in zip((5,10,100), counts):
        assert f'latency_bucket{{le="{bound}"}} {count}\n' in text
    assert 'latency_bucket{le="+Inf"} 1\n' in text
    assert "latency_count 1\n" in text


def test_factory_failure_exposes_zero_load_gauge(api_settings):
    REGISTRY.reset()
    def unavailable(_):
        raise RuntimeError("private operator detail")
    with TestClient(create_app(api_settings, provider_factory=unavailable)) as client:
        assert client.get("/api/v1/health/ready").status_code == 503
        text = client.get("/metrics").text
        assert "solarselect_model_loaded 0.0" in text
        assert "private operator detail" not in text


def test_request_log_identifies_source_without_payload(api_settings, caplog):
    with caplog.at_level(logging.INFO, logger="solarselect.api"):
        with TestClient(create_app(api_settings, provider_factory=lambda _: StubProvider())) as client:
            response = client.get("/api/v1/health/ready", headers={"Authorization":"Bearer PRIVATE_TEST_VALUE"})
    events = [json.loads(r.message) for r in caplog.records if r.name == "solarselect.api" and r.message.startswith("{")]
    event = next(e for e in events if e.get("event") == "http_request")
    assert event["model_source"] == "local"
    assert event["request_id"] == response.headers["X-Request-ID"]
    assert event["status"] == 200 and event["duration_ms"] >= 0
    assert "PRIVATE_TEST_VALUE" not in caplog.text


def test_existing_dashboard_has_datasource_and_mounts():
    compose = yaml.safe_load((ROOT/"docker-compose.yml").read_text())
    volumes = compose["services"]["grafana"]["volumes"]
    assert "./monitoring/provisioning:/etc/grafana/provisioning:ro" in volumes
    assert "./monitoring/dashboards:/var/lib/grafana/dashboards:ro" in volumes
    datasource = yaml.safe_load((ROOT/"monitoring/provisioning/datasources/prometheus.yml").read_text())["datasources"][0]
    assert datasource["url"] == "http://prometheus:9090" and datasource["type"] == "prometheus"
    provider = yaml.safe_load((ROOT/"monitoring/provisioning/dashboards/solarselect.yml").read_text())["providers"][0]
    assert provider["options"]["path"] == "/var/lib/grafana/dashboards"
    dashboard = json.loads((ROOT/"monitoring/dashboards/solarselect_dashboard.json").read_text())
    assert dashboard["templating"]["list"][0]["query"] == datasource["type"]


def test_schema_normalization_only_ignores_http_reason_phrase():
    original = {"paths": {"/predict": {"post": {"responses": {"422": {"description":"Unprocessable Entity"}}, "requestBody":{"required":True}}}}}
    changed = json.loads(json.dumps(original).replace("Unprocessable Entity", "Unprocessable Content"))
    assert normalize_openapi_reason_phrases(original) == normalize_openapi_reason_phrases(changed)
    changed["paths"]["/predict"]["post"]["requestBody"]["required"] = False
    assert normalize_openapi_reason_phrases(original) != normalize_openapi_reason_phrases(changed)
    assert original["paths"]["/predict"]["post"]["responses"]["422"]["description"] == "Unprocessable Entity"
