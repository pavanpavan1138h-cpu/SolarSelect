"""Task 2: candidate-vs-champion evaluation and the accept/reject criteria."""
import numpy as np
import pandas as pd
import pytest

from src.model_lifecycle import dataset as ds
from src.model_lifecycle.evaluation import evaluate, paired_date_bootstrap, regression_metrics
from tests.phase9.retraining.conftest import ROOT, merged


class Fn:
    def __init__(self, f):
        self.f = f

    def predict(self, X):
        return self.f(X)


@pytest.fixture(scope="module")
def setup(frame, policy, names, frozen_model):
    w = ds.make_windows(frame, policy)
    ev = w.evaluation
    return {"ev": ev, "w": w.info, "champ": frozen_model, "y": ev["target_daily_yield"].to_numpy()}


def run(setup, policy, names, candidate, cand_end="2022-04-02", pol=None):
    return evaluate(candidate, setup["champ"], setup["ev"], names, pol or policy, windows=setup["w"],
                    candidate_meta={"version": "9", "train_end": cand_end, "train_rows": 1, "artifact_sha256": "x"},
                    champion_meta={"version": "1", "train_end": "2022-02-28", "train_rows": 5328, "artifact_sha256": "y",
                                   "reference_mae": 0.905})


def test_metrics_match_sklearn_and_phase5_conventions():
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    rng = np.random.default_rng(0)
    y, p = rng.random(200) * 5, rng.random(200) * 5
    m = regression_metrics(y, p)
    assert m["mae"] == pytest.approx(mean_absolute_error(y, p)) and m["r2"] == pytest.approx(r2_score(y, p))
    assert m["rmse"] == pytest.approx(mean_squared_error(y, p) ** 0.5)
    assert m["bias_actual_minus_pred"] == pytest.approx((y - p).mean())          # Phase 5: actual minus predicted


def test_persistence_baseline_reproduces_phase5_reference(policy):
    test = pd.read_csv(ROOT / "data/processed/unisolar/peer_cohort/test.csv")
    m = regression_metrics(test["target_daily_yield"], test["lag1_daily_yield"])
    assert (round(m["mae"], 4), round(m["rmse"], 4), round(m["r2"], 4)) == (1.0875, 1.3713, -0.2187)


def test_identical_candidate_is_accepted_as_non_inferior(setup, policy, names):
    r = run(setup, policy, names, setup["champ"])
    assert r["verdict"] == "ACCEPT" and r["improvement"] == "NON_INFERIOR" and r["failed_checks"] == []
    assert r["relative_change_vs_champion_pct"]["mae"] == pytest.approx(0, abs=1e-9)


def test_oracle_candidate_is_accepted_as_significantly_improved(setup, policy, names):
    y = setup["y"]
    r = run(setup, policy, names, Fn(lambda X: y + 0.01))
    assert r["verdict"] == "ACCEPT" and r["improvement"] == "IMPROVED"
    assert r["bootstrap"]["relative_mae_diff_pct_hi"] < 0


def test_biased_candidate_is_rejected_on_regression_bias_and_significance(setup, policy, names):
    base = setup["champ"]
    r = run(setup, policy, names, Fn(lambda X: base.predict(X) + 1.0))
    assert r["verdict"] == "REJECT"
    assert {"mae_non_regression", "absolute_bias_bound", "no_significant_regression"} <= set(r["failed_checks"])


def test_small_regression_within_tolerance_passes_but_beyond_fails(setup, policy, names):
    base, y = setup["champ"], setup["y"]
    shrink = lambda k: Fn(lambda X: k * base.predict(X) + (1 - k) * y)           # k<1 moves toward truth, k>1 away
    assert "mae_non_regression" not in run(setup, policy, names, shrink(1.005))["failed_checks"]
    assert "mae_non_regression" in run(setup, policy, names, shrink(1.30))["failed_checks"]


def test_candidate_that_saw_the_evaluation_window_is_rejected(setup, policy, names):
    r = run(setup, policy, names, setup["champ"], cand_end="2022-04-10")
    assert r["verdict"] == "REJECT" and "candidate_trained_before_evaluation_window" in r["failed_checks"]


def test_champion_overlapping_the_window_invalidates_the_comparison(frame, policy, names, frozen_model):
    w = ds.make_windows(frame, policy, eval_start="2022-02-20", train_end="2022-02-19")
    r = evaluate(frozen_model, frozen_model, w.evaluation, names, policy, windows=w.info,
                 candidate_meta={"version": "9", "train_end": "2022-02-19", "train_rows": 1, "artifact_sha256": "x"},
                 champion_meta={"version": "1", "train_end": "2022-02-28", "train_rows": 5328, "artifact_sha256": "y", "reference_mae": 0.905})
    assert "champion_trained_before_evaluation_window" in r["failed_checks"]


def test_non_finite_predictions_are_rejected(setup, policy, names):
    base = setup["champ"]
    def bad(X):
        p = base.predict(X)
        p[0] = np.nan
        return p
    r = run(setup, policy, names, Fn(bad))
    assert r["verdict"] == "REJECT" and "finite_predictions" in r["failed_checks"]


def test_candidate_must_beat_persistence(setup, policy, names):
    r = run(setup, policy, names, Fn(lambda X: X["lag1_daily_yield"].to_numpy() * 1.0 + 0.0))
    assert r["persistence_baseline"]["metrics"]["mae"] == pytest.approx(r["candidate"]["metrics"]["mae"])
    assert "beats_persistence" in r["failed_checks"]


def test_site_collapse_is_caught_even_when_average_is_fine(setup, policy, names):
    base, ev = setup["champ"], setup["ev"]
    sites = sorted(ev["SiteKey"].unique())[:6]
    mask = ev["SiteKey"].isin(sites).to_numpy()
    y = setup["y"]
    def collapse(X):                                                              # 6 sites far worse, other sites slightly better
        p = base.predict(X)
        return np.where(mask, p + 3.0 * np.sign(p - y + 1e-9), 0.97 * p + 0.03 * y)
    loose = merged(policy, acceptance={"max_mae_regression_pct": 500.0, "max_rmse_regression_pct": 500.0,
                                       "max_r2_drop": 9.0, "max_abs_bias": 9.0, "reject_if_significantly_worse": False,
                                       "must_beat_persistence": False})
    r = run(setup, policy, names, Fn(collapse), pol=loose)
    assert r["failed_checks"] == ["site_level_regression_guard"] and len(r["sites_regressed"]) > 3


def test_minimum_rows_policy(setup, policy, names):
    tight = merged(policy, evaluation={"min_eval_rows": 10_000})
    assert "minimum_evaluation_rows" in run(setup, policy, names, setup["champ"], pol=tight)["failed_checks"]


def test_bootstrap_is_deterministic_and_resamples_dates():
    dates = np.repeat(np.arange(10), 5)
    a, b = np.random.default_rng(1).random(50), np.random.default_rng(2).random(50)
    r1 = paired_date_bootstrap(dates, a, b, 500, 7)
    assert r1 == paired_date_bootstrap(dates, a, b, 500, 7) and r1["dates"] == 10
    assert r1["relative_mae_diff_pct_lo"] <= r1["relative_mae_diff_pct_hi"]


def test_report_contains_every_acceptance_check(setup, policy, names):
    r = run(setup, policy, names, setup["champ"])
    assert len(r["checks"]) == 11 and all({"check", "passed", "observed", "threshold", "basis"} <= set(c) for c in r["checks"])
