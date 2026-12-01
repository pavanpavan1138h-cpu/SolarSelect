"""Person 2 acceptance tests using genuine fit data and explicit synthetic shifts."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.backend.contracts import HistoricalFeatures
from app.backend.core.config import REPOSITORY_ROOT as ROOT
from app.backend.main import create_app
from monitoring.data_drift import (INTEGER_FEATURES, SOURCES, approved_evaluation, evaluate,
                                   load_reference, publish_metrics)
from monitoring.metrics import Registry


@pytest.fixture(scope="module")
def reference():
    return load_reference(ROOT)[0]


@pytest.fixture
def current(reference):
    return reference.sample(1000, random_state=33).reset_index(drop=True).copy()


def test_real_fit_reference_and_signature(reference, real_provider):
    _, provenance = load_reference(ROOT)
    assert len(reference) == 5328
    assert list(reference) == real_provider.feature_names == list(HistoricalFeatures.model_fields)
    assert len(INTEGER_FEATURES) == 5
    assert all(np.equal(reference[n], np.floor(reference[n])).all() for n in INTEGER_FEATURES)
    assert [p["path"].split("/")[-1] for p in provenance["files"]] == ["train.csv", "validation.csv"]
    assert all(len(p["sha256"]) == 64 for p in provenance["files"])


@pytest.mark.parametrize("seed", range(10))
def test_disjoint_stable_and_shift_sensitivity(reference, seed):
    shuffled = reference.sample(frac=1, random_state=seed)
    ref, cur = shuffled.iloc[:3000], shuffled.iloc[3000:].copy()
    assert set(ref.index).isdisjoint(cur.index)
    assert evaluate(ref, cur)["status"] == "STABLE"
    for magnitude in (0.5, 1.0, 2.0):
        shifted = cur.copy()
        shifted["lag1_temp_mean"] += magnitude * ref.lag1_temp_mean.std()
        report = evaluate(ref, shifted)
        assert report["status"] == "DRIFTED"
        assert report["features"]["lag1_temp_mean"]["drift_detected"]
        assert report["drifted_features"] == 1


def test_small_shift_is_reported_with_effect_and_threshold(reference):
    shuffled = reference.sample(frac=1, random_state=7)
    cur = shuffled.iloc[3000:].copy()
    cur["lag1_temp_mean"] += 0.1 * shuffled.iloc[:3000].lag1_temp_mean.std()
    f = evaluate(shuffled.iloc[:3000], cur)["features"]["lag1_temp_mean"]
    assert 0 < f["score"] < f["threshold"]
    assert f["status"] == "STABLE"  # below the predeclared 10-percentage-point practical effect


def test_multiple_features_and_integer_distributions(reference, current):
    current["lag1_temp_mean"] += 15
    current["lag1_daily_yield"] += 10
    current["has_valid_lag1"] = 0
    report = evaluate(reference, current)
    assert report["status"] == "DRIFTED"
    for n in ("lag1_temp_mean", "lag1_daily_yield", "has_valid_lag1"):
        assert report["features"][n]["status"] == "DRIFTED"


@pytest.mark.parametrize("value,kind", [(None, "missing"), (np.nan, "missing"),
    (np.inf, "invalid"), (-np.inf, "invalid"), ("bad", "invalid"), ("12.3", "invalid"),
    (True, "invalid"), (1e300, "invalid"), (complex(1, 2), "invalid")])
def test_bad_values_never_become_stable(reference, current, value, kind):
    current["lag1_temp_mean"] = current.lag1_temp_mean.astype(object)
    current.loc[0, "lag1_temp_mean"] = value
    report = evaluate(reference, current)
    f = report["features"]["lag1_temp_mean"]
    assert report["status"] == f["status"] == "INVALID_DATA"
    assert f["current"][kind] == 1
    assert f["current"][kind + "_rate"] == pytest.approx(.001)
    assert f["current"]["valid"] == 999
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("feature", sorted(INTEGER_FEATURES))
def test_integer_features_are_not_truncated(reference, current, feature):
    current[feature] = current[feature].astype(float)
    current.loc[0, feature] += .5
    report = evaluate(reference, current)
    assert report["features"][feature]["current"]["invalid"] == 1
    assert report["status"] == "INVALID_DATA"


@pytest.mark.parametrize("feature,value", [("kWp", -1), ("lat", 91), ("Lon", 181),
    ("month", 13), ("day_of_week", 7), ("has_valid_lag1", 2), ("day_of_year", 400)])
def test_contract_bounds(reference, current, feature, value):
    current.loc[0, feature] = value
    assert evaluate(reference, current)["status"] == "INVALID_DATA"


def test_calendar_consistency(reference, current):
    current.loc[0, "month"] = 1
    current.loc[0, "day_of_year"] = 250
    assert evaluate(reference, current)["features"]["day_of_year"]["status"] == "INVALID_DATA"


@pytest.mark.parametrize("rows", [0, 1, 20, 99])
def test_small_data_has_all_feature_results(reference, rows):
    report = evaluate(reference, reference.head(rows))
    assert report["status"] == "INSUFFICIENT_DATA"
    assert len(report["features"]) == 29
    assert all(f["status"] == "INSUFFICIENT_DATA" for f in report["features"].values())


def test_minimum_boundary(reference):
    assert evaluate(reference, reference.sample(100, random_state=22))["status"] != "INSUFFICIENT_DATA"


def test_columns_order_missing_unexpected_and_duplicates(reference, current):
    normal = evaluate(reference, current)
    reverse = evaluate(reference, current[list(reversed(current.columns))])
    assert reverse["features"] == normal["features"] and reverse["schema"]["reordered"]
    missing = evaluate(reference, current.drop(columns="month"))
    assert missing["status"] == "INVALID_DATA"
    assert missing["features"]["month"]["current"]["column_missing"]
    assert evaluate(reference, current.assign(secret_extra=1))["status"] == "INVALID_DATA"
    assert evaluate(reference, pd.concat([current, current[["month"]]], axis=1))["status"] == "INVALID_DATA"


def test_all_missing_and_reference_quality(reference, current):
    current["lag1_temp_mean"] = np.nan
    assert evaluate(reference, current)["status"] == "INVALID_DATA"
    bad_ref = reference.copy()
    bad_ref.loc[0, "lag1_temp_mean"] = np.inf
    assert evaluate(bad_ref, reference.head(1000))["status"] == "INVALID_DATA"
    assert evaluate(reference.head(20), reference.head(1000))["status"] == "INSUFFICIENT_DATA"


def test_constants_and_tails(reference, current):
    ref = reference.copy()
    ref["lat"] = -37
    current["lat"] = -37
    f = evaluate(ref, current)["features"]["lat"]
    assert f["score"] == 0 and f["status"] == "STABLE"
    current["lat"] = -36
    f = evaluate(ref, current)["features"]["lat"]
    assert f["score"] == 1 and f["status"] == "DRIFTED"
    assert f["distribution"]["current"] == [0, 0, 1]
    current["lag1_temp_mean"] = 1e20
    assert evaluate(reference, current)["features"]["lag1_temp_mean"]["status"] == "DRIFTED"


def test_repeatability_and_aggregation(reference, current):
    a, b = evaluate(reference, current), evaluate(reference, current)
    a.pop("evaluated_at"); b.pop("evaluated_at")
    assert a == b
    current["lag1_temp_mean"] += 15
    current.loc[0, "month"] = np.nan
    report = evaluate(reference, current)
    assert report["status"] == "INVALID_DATA" and report["drifted_features"] >= 1


def test_approved_sources_and_provenance():
    for source in SOURCES:
        report = approved_evaluation(ROOT, source)
        assert report["current_provenance"]["kind"] != "production"
        assert report["monitored_features"] == 29
    assert approved_evaluation(ROOT, "heldout")["status"] == "DRIFTED"
    assert approved_evaluation(ROOT, "calibration_stable")["status"] == "STABLE"
    assert approved_evaluation(ROOT, "calibration_shifted")["status"] == "DRIFTED"
    invalid = approved_evaluation(ROOT, "calibration_invalid")
    assert invalid["status"] == "INVALID_DATA"
    assert invalid["features"]["lag1_temp_mean"]["current"]["missing"] == 1
    assert invalid["features"]["month"]["current"]["invalid"] == 1
    assert approved_evaluation(ROOT, "live_window")["status"] == "INSUFFICIENT_DATA"
    with pytest.raises(ValueError):
        approved_evaluation(ROOT, "../../etc/passwd")


def test_metrics_are_aggregate_and_status_is_one_hot(reference, current):
    registry = Registry()
    publish_metrics(evaluate(reference, current), registry)
    publish_metrics(approved_evaluation(ROOT, "calibration_shifted"), registry)
    text = registry.render_prometheus()
    assert 'solarselect_data_drift_status{status="DRIFTED"} 1.0' in text
    assert 'solarselect_data_drift_status{status="STABLE"} 0.0' in text
    assert "solarselect_data_drift_last_evaluation_timestamp_seconds" in text
    assert "solarselect_data_drift_valid_observations 1000.0" in text
    assert "lat=" not in text and "SiteKey" not in text and "lag1_temp_mean" not in text


def test_api_failure_recovery_and_inference_unchanged(real_client, historical_body, monkeypatch):
    before = real_client.post("/api/v1/predict", json=historical_body).json()
    ok = real_client.post("/api/v1/monitoring/drift/evaluate", json={"source": "calibration_stable"})
    assert ok.status_code == 200 and ok.json()["status"] == "STABLE"
    import monitoring.drift_routes as routes
    with monkeypatch.context() as m:
        def fail(*a, **k):
            raise OSError("sensitive path must not be exposed")
        m.setattr(routes, "approved_evaluation", fail)
        failed = real_client.post("/api/v1/monitoring/drift/evaluate", json={"source": "heldout"})
        assert failed.status_code == 503 and "sensitive path" not in failed.text
        assert real_client.get("/api/v1/monitoring/drift").json() == ok.json()
    recovered = real_client.post("/api/v1/monitoring/drift/evaluate", json={"source": "calibration_shifted"})
    assert recovered.json()["status"] == "DRIFTED"
    assert "solarselect_data_drift_evaluation_failures_total 1.0" in real_client.get("/metrics").text
    assert real_client.post("/api/v1/monitoring/drift/evaluate", json={"source": "../../secret"}).status_code == 422
    assert real_client.get("/api/v1/monitoring/drift/sources").json()["mode"] == "manual"
    after = real_client.post("/api/v1/predict", json=historical_body).json()
    key = "predicted_specific_yield_kwh_per_kwp_day"
    # ExtraTrees n_jobs=-1 can change summation order at ~1e-15; the existing
    # frozen/registry contract uses 1e-8. Require agreement within 1e-12 here.
    assert before[key] == pytest.approx(after[key], rel=0, abs=1e-12)


def test_concurrent_evaluation_is_bounded(real_client):
    lock = real_client.app.state.drift_lock
    with lock:
        result = real_client.post("/api/v1/monitoring/drift/evaluate", json={"source": "heldout"})
        assert result.status_code == 409


def test_distribution_visualization_and_dashboard_rendering(tmp_path):
    from app.frontend.components.data_drift import distribution_plot
    from streamlit.testing.v1 import AppTest
    report = approved_evaluation(ROOT, "calibration_shifted")
    f = report["features"]["lag1_temp_mean"]
    fig = distribution_plot("lag1_temp_mean", f)
    assert len(fig.data) == 2 and len(fig.data[0].x) == len(fig.data[1].y)
    assert sum(fig.data[1].y) == pytest.approx(1)
    source = '''
from pathlib import Path
from types import SimpleNamespace
from monitoring.data_drift import approved_evaluation
from app.frontend.components.data_drift import render_data_drift
service = SimpleNamespace(api=lambda path, body: approved_evaluation(Path.cwd(), body['source']))
render_data_drift(service)
'''
    # A named .py file remains valid when earlier whole-app tests enabled
    # Streamlit's legacy pages-directory discovery in the same process.
    script = tmp_path / "drift_dashboard.py"
    script.write_text(source, encoding="utf-8")
    app = AppTest.from_file(str(script)).run(timeout=30)
    assert not app.exception
    app.selectbox[0].select("calibration_shifted").run()
    app.button[0].click().run(timeout=30)
    assert not app.exception
    assert app.metric[0].value == "DRIFTED" and app.metric[1].value == "29"
    assert len(app.dataframe) == 2 and app.get("plotly_chart")
    assert app.dataframe[0].value.iloc[-1]["Status"] == "DRIFTED"
    app.selectbox[0].select("live_window").run()
    app.button[0].click().run(timeout=30)
    assert not app.exception and app.metric[0].value == "INSUFFICIENT_DATA"
    app.selectbox[0].select("calibration_invalid").run()
    app.button[0].click().run(timeout=30)
    assert not app.exception and app.metric[0].value == "INVALID_DATA"
