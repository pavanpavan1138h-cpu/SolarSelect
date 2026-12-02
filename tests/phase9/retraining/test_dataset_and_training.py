"""Task 1 (correct updated dataset, preprocessing consistency, reproducibility)."""
import numpy as np
import pandas as pd
import pytest

from src.model_lifecycle import dataset as ds
from src.model_lifecycle.pipeline import reproduce_frozen_champion
from src.model_lifecycle.training import prediction_fingerprint, train_candidate, trees_equal
from tests.phase9.retraining.conftest import ROOT, SMALL_FOREST, merged


def test_real_dataset_passes_every_check(frame, policy):
    checks = ds.validate_frame(frame, ROOT, policy)
    assert all(c["passed"] for c in checks) and len(checks) >= 9


def test_contract_features_match_frozen_model_order(names, frozen_model):
    assert names == list(frozen_model.feature_names_in_) and len(names) == 29


@pytest.mark.parametrize("mutate,expected", [
    (lambda f: f.drop(columns=["lag1_daily_yield"]), "required_columns"),
    (lambda f: f.assign(kWp=f["kWp"].where(f.index != 3, np.nan)), "no_missing_or_nonfinite"),
    (lambda f: pd.concat([f, f.iloc[[0]]], ignore_index=True), "unique_site_day"),
    (lambda f: f.assign(target_daily_yield=f["target_daily_yield"].where(f.index != 5, -1.0)), "target_non_negative"),
    (lambda f: f.assign(month=f["month"].astype(float).where(f.index != 7, 5.5)), "integer_features_integral"),
    (lambda f: f.assign(kWp=f["kWp"].where(f.index != 9, -4.0)), "serving_contract_bounds"),
])
def test_invalid_updated_dataset_is_rejected(frame, policy, mutate, expected):
    with pytest.raises(ds.DatasetError, match=expected):
        ds.validate_frame(mutate(frame.copy()), ROOT, policy)


def test_target_derived_feature_in_dictionary_is_rejected(tmp_path, frame, policy):
    root = tmp_path / "root"
    (root / "data/processed/unisolar").mkdir(parents=True)
    d = pd.read_csv(ROOT / policy["dataset"]["feature_dictionary"], encoding="utf-8-sig")
    d.loc[d["Feature"] == "lag1_daily_yield", "Is_Target_Derived"] = "Yes"
    d.to_csv(root / policy["dataset"]["feature_dictionary"], index=False)
    with pytest.raises(ds.DatasetError, match="leakage"):
        ds.validate_frame(frame, root, policy)


def test_default_windows_are_chronological_and_disjoint(frame, policy):
    w = ds.make_windows(frame, policy)
    assert w.info["eval_end"] == "2022-04-23" and w.info["eval_start"] == "2022-04-03" and w.info["train_end"] == "2022-04-02"
    assert w.train["Date"].max() < w.evaluation["Date"].min()
    assert set(map(tuple, w.train[["SiteKey", "Date"]].values)).isdisjoint(map(tuple, w.evaluation[["SiteKey", "Date"]].values))
    assert w.info["train_rows"] + w.info["eval_rows"] <= len(frame)


def test_window_order_is_canonical_regardless_of_input_order(frame, policy):
    shuffled = frame.sample(frac=1.0, random_state=1).reset_index(drop=True)
    a, b = ds.make_windows(frame, policy), ds.make_windows(shuffled, policy)
    pd.testing.assert_frame_equal(a.train, b.train)
    assert a.info["train_keys_sha256"] == b.info["train_keys_sha256"]


@pytest.mark.parametrize("kwargs,msg", [
    ({"train_end": "2022-04-10", "eval_start": "2022-04-03"}, "train_end < eval_start"),
    ({"eval_start": "2022-04-22"}, "evaluation window has"),
    ({"train_end": "2021-06-01", "eval_start": "2021-06-02", "eval_end": "2022-04-23"}, "training window has"),
])
def test_bad_windows_are_refused(frame, policy, kwargs, msg):
    with pytest.raises(ds.DatasetError, match=msg):
        ds.make_windows(frame, policy, **kwargs)


def test_retraining_uses_the_updated_dataset_not_a_stale_one(frame, policy):
    older = frame[frame["Date"] <= "2022-04-10"]
    w_old, w_new = ds.make_windows(older, policy), ds.make_windows(frame, policy)
    assert w_old.info["eval_end"] == "2022-04-10" and w_new.info["eval_end"] == "2022-04-23"
    assert w_new.info["train_rows"] > w_old.info["train_rows"]


def test_loader_records_sha256_md5_and_dvc_lineage(policy):
    _, info = ds.load_features_frame(ROOT, policy)
    assert len(info["sha256"]) == 64 and info["rows"] == 6456
    assert info["dvc_recorded_md5"] == info["md5"]          # file on disk is the DVC-recorded output of prepare_phase3_data


def test_pipeline_reproduces_frozen_inference_trees_exactly(policy, tmp_path):
    r = reproduce_frozen_champion(ROOT, policy)
    import json
    (tmp_path/'reproduction_evidence.json').write_text(json.dumps(r, indent=2))
    print(json.dumps(r, indent=2))
    assert r["train_rows"] == 5328
    # All inference fields/leaf values must be EXACT; same-runtime twin fits
    # remain strict including impurity. Only cross-compiler training impurity
    # is a separately reported diagnostic, never silently called bit-identical.
    assert r["inference_trees_identical_to_frozen_champion"] and r["two_fresh_runs_identical"], r
    assert r["max_abs_prediction_diff_vs_frozen"] < 1e-12


def test_training_is_deterministic_and_seed_sensitive(frame, policy, names):
    w = ds.make_windows(frame, policy)
    hp = SMALL_FOREST
    a = train_candidate(w.train, names, "target_daily_yield", hp, 42)
    b = train_candidate(w.train, names, "target_daily_yield", hp, 42)
    c = train_candidate(w.train, names, "target_daily_yield", hp, 43)
    assert trees_equal(a, b) and not trees_equal(a, c)
    X = w.evaluation[names]
    assert prediction_fingerprint(a.predict(X)) == prediction_fingerprint(b.predict(X)) != prediction_fingerprint(c.predict(X))


def test_candidate_feature_order_is_the_serving_contract(frame, policy, names):
    w = ds.make_windows(frame, policy)
    m = train_candidate(w.train, names, "target_daily_yield", SMALL_FOREST, 42)
    assert list(m.feature_names_in_) == names
    with pytest.raises(Exception):
        m.predict(w.evaluation[list(reversed(names))])        # a reordered frame is refused by sklearn (names mismatch order)
