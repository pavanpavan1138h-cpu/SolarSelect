"""Task 1 (trigger logic) and policy integrity."""
import copy
import json

import numpy as np
import pandas as pd
import pytest

from src.model_lifecycle.policy import PolicyError, load_policy
from src.model_lifecycle.triggers import evaluate_triggers
from tests.phase9.retraining.conftest import ROOT, merged


class Zero:
    """Champion stand-in that predicts nothing useful -> MAE far above reference."""
    def predict(self, X):
        return np.zeros(len(X))


class Oracle:
    def __init__(self, frame):
        self.frame = frame

    def predict(self, X):
        return self.frame.loc[X.index, "target_daily_yield"].to_numpy()


def test_policy_loads_and_forbids_auto_promotion(tmp_path, policy):
    bad = copy.deepcopy(policy)
    bad["promotion"]["auto_promote"] = True
    path = tmp_path / "p.json"
    path.write_text(json.dumps(bad))
    with pytest.raises(PolicyError, match="auto_promote"):
        load_policy(ROOT, path)
    del bad["promotion"]["auto_promote"]
    path.write_text(json.dumps(bad))
    with pytest.raises(PolicyError):
        load_policy(ROOT, path)


def test_policy_hash_changes_with_content(tmp_path, policy):
    a = tmp_path / "a.json"
    a.write_text(json.dumps(policy))
    b = tmp_path / "b.json"
    b.write_text(json.dumps(merged(policy, triggers={"cooldown_days": 99})))
    assert load_policy(ROOT, a)[1] != load_policy(ROOT, b)[1]


def test_trigger_thresholds_match_monitoring_alert_rules(policy):
    rules = {r["name"]: r for r in json.loads((ROOT / "monitoring/configs/alert_rules.json").read_text())["rules"]}
    assert policy["triggers"]["performance_mae_ratio"] == rules["PerformanceDegradation"]["threshold"]
    assert policy["triggers"]["drift_max_psi"] == rules["FeatureDriftAlert"]["threshold"]


def test_real_data_triggers_reproduce_phase5_mae_and_recommend_retrain(frame, names, policy, champion_meta, frozen_model):
    r = evaluate_triggers(policy, frame, names, champion_meta=champion_meta, champion_model=frozen_model)
    perf = r["signals"]["performance"]
    assert perf["n"] == 1128 and perf["mae"] == pytest.approx(0.9050, abs=5e-4)   # matches Phase 5 held-out MAE
    assert r["hard_triggers"] == []                                           # no confirmed degradation
    assert {t["trigger"] for t in r["soft_triggers"]} == {"new_labelled_data", "feature_drift"}
    assert r["decision"] == "RETRAIN" and r["reason"] == "soft triggers corroborate"


def test_calendar_features_are_excluded_from_drift_scan(frame, names, policy, champion_meta, frozen_model):
    r = evaluate_triggers(policy, frame, names, champion_meta=champion_meta, champion_model=frozen_model)
    scanned = r["signals"]["feature_drift"]
    assert "month" not in scanned["features"] and scanned["features_scanned"] == len(names) - len(policy["triggers"]["drift_excluded_features"])


def test_no_action_when_nothing_new(frame, names, policy, champion_meta, frozen_model):
    old = frame[frame["Date"] <= "2022-03-03"].reset_index(drop=True)
    r = evaluate_triggers(policy, old, names, champion_meta=champion_meta, champion_model=frozen_model)
    assert r["decision"] == "NO_ACTION" and r["hard_triggers"] == [] and r["soft_triggers"] == []
    assert r["signals"]["performance"]["status"] == "NO_LABELS"


def test_performance_degradation_is_a_hard_trigger(frame, names, policy, champion_meta):
    r = evaluate_triggers(policy, frame, names, champion_meta=champion_meta, champion_model=Zero())
    assert r["decision"] == "RETRAIN" and r["reason"] == "hard trigger"
    assert r["hard_triggers"][0]["trigger"] == "performance_degradation"
    assert r["signals"]["performance"]["mae_ratio_to_reference"] > policy["triggers"]["performance_mae_ratio"]


def test_manual_request_is_a_hard_trigger(frame, names, policy, champion_meta):
    old = frame[frame["Date"] <= "2022-03-03"].reset_index(drop=True)
    r = evaluate_triggers(policy, old, names, champion_meta=champion_meta, manual_reason="new site onboarded")
    assert r["decision"] == "RETRAIN" and r["hard_triggers"][0]["trigger"] == "manual_request"


def test_single_soft_trigger_is_not_enough_but_two_are(frame, names, policy, champion_meta, frozen_model):
    p1 = merged(policy, triggers={"drift_max_psi": 1e9})                     # drift can never fire
    r1 = evaluate_triggers(p1, frame, names, champion_meta=champion_meta, champion_model=frozen_model)
    assert [t["trigger"] for t in r1["soft_triggers"]] == ["new_labelled_data"] and r1["decision"] == "NO_ACTION"
    p2 = merged(p1, triggers={"max_model_age_days": 30})                      # age now corroborates
    r2 = evaluate_triggers(p2, frame, names, champion_meta=champion_meta, champion_model=frozen_model)
    assert {t["trigger"] for t in r2["soft_triggers"]} == {"new_labelled_data", "model_age"} and r2["decision"] == "RETRAIN"


def test_cooldown_suppresses_soft_but_not_hard_triggers(frame, names, policy, champion_meta, frozen_model):
    soft = evaluate_triggers(policy, frame, names, champion_meta=champion_meta, champion_model=frozen_model,
                             last_candidate_date="2022-04-20")
    assert soft["cooldown"]["active"] and soft["decision"] == "NO_ACTION" and soft["reason"] == "cooldown active"
    hard = evaluate_triggers(policy, frame, names, champion_meta=champion_meta, champion_model=Zero(),
                             last_candidate_date="2022-04-20")
    assert hard["decision"] == "RETRAIN"


def test_insufficient_new_data_never_computes_a_performance_ratio(frame, names, policy, champion_meta, frozen_model):
    few = frame[frame["Date"] <= "2022-03-02"].reset_index(drop=True)
    r = evaluate_triggers(policy, few, names, champion_meta=champion_meta, champion_model=Zero())
    assert r["signals"]["performance"]["status"] == "NO_LABELS" and r["hard_triggers"] == []
