"""Persistent collection, provenance isolation, bounds and inference failure safety."""
from dataclasses import replace
import json
import sqlite3
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.backend.main import create_app
from monitoring.data_drift import approved_evaluation
from monitoring.metrics import REGISTRY
from monitoring.observations import (MAX_STORED_ROWS, RETENTION_DAYS, WINDOW_DAYS, WINDOW_ROWS, ObservationStore)


def test_persistence_modes_privacy_and_validated_integer_contract(tmp_path, historical_rows):
    path = tmp_path / "observations.sqlite3"
    store = ObservationStore(path)
    row = historical_rows[0]
    for mode in ("SIMULATED", "HISTORICAL_OFFLINE", "LIVE"):
        store.append([row], mode)
    reopened = ObservationStore(path)
    for mode in ("SIMULATED", "HISTORICAL_OFFLINE", "LIVE"):
        frame, provenance = reopened.current(mode)
        assert len(frame) == 1 and list(frame) == list(row)
        assert provenance["mode"] == mode and not provenance["production_verified"]
    with sqlite3.connect(path) as connection:
        fields = [r[1] for r in connection.execute("PRAGMA table_info(observations)")]
        assert fields == ["id", "recorded_at", "mode", "features"]
        payload = json.loads(connection.execute("SELECT features FROM observations LIMIT 1").fetchone()[0])
        assert isinstance(payload["month"], int)
        assert set(payload) == set(row)
        assert not {"Authorization", "request_id", "user_id", "headers"} & set(payload)
    bad = dict(row, month=1.5)
    with pytest.raises(ValueError):
        store.append([bad], "SIMULATED")
    with pytest.raises(ValueError):
        store.append([row], "unknown")
    assert reopened.counts() == {"LIVE": 1, "HISTORICAL_OFFLINE": 1, "SIMULATED": 1}


def test_window_and_retention_are_bounded(tmp_path, historical_rows):
    store = ObservationStore(tmp_path / "bounded.sqlite3")
    now = time.time()
    row = historical_rows[0]
    store.append([row], "SIMULATED", now=now - (RETENTION_DAYS + 1) * 86400)
    store.append([row], "SIMULATED", now=now - (WINDOW_DAYS + 1) * 86400)
    store.append([row] * (WINDOW_ROWS + 10), "SIMULATED", now=now)
    frame, provenance = store.current("SIMULATED", now=now)
    assert len(frame) == WINDOW_ROWS and provenance["window_days"] == 7
    assert provenance["maximum_window_rows"] == 2000
    with sqlite3.connect(store.path) as connection:
        assert connection.execute("SELECT min(recorded_at) FROM observations").fetchone()[0] > now - RETENTION_DAYS * 86400
        # Exercise the hard storage cap using SQL fixtures, without making 20k model calls.
        payload = json.dumps(row)
        connection.executemany("INSERT INTO observations(recorded_at,mode,features) VALUES(?,?,?)",
            [(now, "SIMULATED", payload)] * MAX_STORED_ROWS)
    store.current("SIMULATED", now=now)
    with sqlite3.connect(store.path) as connection:
        assert connection.execute("SELECT count(*) FROM observations").fetchone()[0] == MAX_STORED_ROWS


def test_api_collection_and_client_cannot_promote_live(api_settings, real_provider, historical_body, tmp_path):
    settings = replace(api_settings, observation_db=tmp_path / "api.sqlite3", observation_mode="HISTORICAL_OFFLINE")
    with TestClient(create_app(settings, provider_factory=lambda _: real_provider)) as client:
        assert client.post("/api/v1/predict", json=historical_body, headers={"X-SolarSelect-Observation-Mode":"LIVE"}).status_code == 200
        assert client.post("/api/v1/predict/batch", json={"rows": [historical_body] * 3},
            headers={"X-SolarSelect-Observation-Mode":"SIMULATED", "Authorization":"Bearer NEVER_RECORD_THIS"}).status_code == 200
        invalid = {**historical_body, "features": {**historical_body["features"], "month": 1.5}}
        assert client.post("/api/v1/predict", json=invalid).status_code == 422
        assert client.post("/api/v1/predict", json={"scenario":"prospective_roof","roof_id":"no-log"}).status_code == 409
        counts = client.get("/api/v1/monitoring/drift/sources").json()["observation_counts"]
        assert counts == {"LIVE":0, "HISTORICAL_OFFLINE":1, "SIMULATED":3}
        report = client.post("/api/v1/monitoring/drift/evaluate", json={"source":"recorded_live"}).json()
        assert report["status"] == report["data_mode"] == "INSUFFICIENT_DATA"
        assert b"NEVER_RECORD_THIS" not in settings.observation_db.read_bytes()


def test_write_failure_and_locked_store_do_not_fail_predictions(api_settings, real_provider, historical_body, tmp_path, monkeypatch):
    settings = replace(api_settings, observation_db=tmp_path / "api.sqlite3", observation_mode="SIMULATED")
    with TestClient(create_app(settings, provider_factory=lambda _: real_provider)) as client:
        good = client.post("/api/v1/predict", json=historical_body)
        assert good.status_code == 200
        before = REGISTRY.counter("solarselect_observation_failures_total")
        with monkeypatch.context() as patch:
            def failed(*args, **kwargs):
                raise OSError("SECRET_STORAGE_LOCATION")
            patch.setattr(client.app.state.observation_store, "append", failed)
            result = client.post("/api/v1/predict", json=historical_body)
            assert result.status_code == 200 and "SECRET_STORAGE_LOCATION" not in result.text
            assert result.json()["predicted_specific_yield_kwh_per_kwp_day"] == pytest.approx(good.json()["predicted_specific_yield_kwh_per_kwp_day"], abs=1e-12)
        with sqlite3.connect(settings.observation_db) as connection:
            connection.execute("BEGIN EXCLUSIVE")
            result = client.post("/api/v1/predict", json=historical_body)
            assert result.status_code == 200
        assert REGISTRY.counter("solarselect_observation_failures_total") == before + 2
        assert client.post("/api/v1/predict", json=historical_body).status_code == 200
        assert client.app.state.observation_store.counts()["SIMULATED"] == 2


def test_recorded_inference_drives_real_drift(api_settings, historical_rows, tmp_path):
    from app.backend.core.config import REPOSITORY_ROOT
    from monitoring.data_drift import load_reference
    reference, _ = load_reference(REPOSITORY_ROOT)
    store = ObservationStore(tmp_path / "evaluation.sqlite3")
    stable = reference.sample(1000, random_state=2026)
    store.append(stable.to_dict("records"), "SIMULATED")
    a = approved_evaluation(REPOSITORY_ROOT, "recorded_simulated", observation_store=store)
    assert a["status"] == "STABLE" and a["data_mode"] == "SIMULATED"
    shifted = reference.sample(2000, random_state=2026).copy()
    shifted["lag1_temp_mean"] += 15
    store.append(shifted.to_dict("records"), "SIMULATED")
    b = approved_evaluation(REPOSITORY_ROOT, "recorded_simulated", observation_store=store)
    assert b["status"] == "DRIFTED" and b["drifted_features"] == 1
    assert b["current_rows"] == 2000 and b["current_provenance"]["mode"] == "SIMULATED"
    assert approved_evaluation(REPOSITORY_ROOT, "recorded_live", observation_store=store)["status"] == "INSUFFICIENT_DATA"


def test_persistent_volume_and_sustained_alert_contract():
    import yaml
    from app.backend.core.config import REPOSITORY_ROOT
    root = REPOSITORY_ROOT
    for rel in ("docker-compose.yml", "deploy/docker-compose.prod.yml"):
        compose = yaml.safe_load((root / rel).read_text())
        assert "solarselect-observations:/srv/solarselect/runtime" in compose["services"]["api"]["volumes"]
        assert "solarselect-observations" in compose["volumes"]
    rules = yaml.safe_load((root / "monitoring/configs/prometheus_alert_rules.yml").read_text())
    rule = next(r for group in rules["groups"] for r in group["rules"] if r["alert"] == "DataDriftSustained")
    assert rule["for"] == "5m"
    assert ">= 100" in rule["expr"] and "< 600" in rule["expr"]
    assert "group_left(mode)" in rule["expr"] and 'status="DRIFTED"' in rule["expr"]
