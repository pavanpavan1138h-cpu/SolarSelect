"""Tasks 3-5: registration, versioning, promotion, API loading, rollback and recovery.

One registry is driven through an ordered scenario (tests below depend on earlier ones, in file order);
negative-path tests that corrupt state use their own private registry.
"""
import json
import shutil

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.backend.core.config import Settings
from app.backend.main import create_app
from app.backend.model_loaders import LocalFrozenModelProvider
from app.backend.model_loaders.verified_registry import INTEGER_FEATURES
from src.model_lifecycle import dataset as ds
from src.model_lifecycle.ledger import Ledger
from src.model_lifecycle.pipeline import run_retraining
from src.model_lifecycle.provenance import sha256_file
from src.model_lifecycle.registry import LifecycleError, LifecycleRegistry
from src.model_lifecycle.serving import create_versioned_app, verify_api_serves
from tests.phase9.retraining.conftest import ROOT, merged

ACTOR = "pytest"


@pytest.fixture(scope="module")
def flow(tmp_path_factory, policy, policy_sha, small_policy):
    reg = LifecycleRegistry(ROOT, policy, tmp_path_factory.mktemp("flow") / "registry")
    reg.bootstrap("pytest-bootstrap")
    state = {"reg": reg, "policy": policy, "sha": policy_sha, "small": small_policy}
    state["v2"] = run_retraining(ROOT, policy, policy_sha, reg, actor=ACTOR)                 # real trigger-driven retrain
    return state


def api_client(reg):
    return TestClient(create_versioned_app(Settings(root=ROOT, model_source="lifecycle_registry"), reg.dir))


def smoke_body(reg):
    rows = reg._smoke_frame().to_dict("records")
    return {"rows": [{"scenario": "historical_site_day",
                      "features": {k: (int(v) if k in INTEGER_FEATURES else float(v)) for k, v in r.items()}} for r in rows]}


# ---------------------------------------------------------------- Task 3: registry and versioning
def test_bootstrap_imports_frozen_champion_as_production_v1(flow):
    reg = flow["reg"]
    info = reg.version_info(1)
    assert info["stage"] == "production" and info["tags"]["source"] == "frozen_phase5_import"
    assert info["tags"]["frozen_joblib_sha256"] == "39b4a11beb5423dff926e43b4594b7938957183daaa16f16bdea7e5dc54ecfe9"
    assert reg.ledger.entries()[0]["event"] == "BOOTSTRAPPED" and reg.ledger.entries()[0]["details"]["fitted_trees_equal_to_frozen"] == 100
    _, raw, _ = reg.load_model(1)
    import joblib
    from src.model_lifecycle.training import trees_equal
    assert trees_equal(raw, joblib.load(ROOT / "models/phase5/final/peer_cohort/final_extra_trees.joblib"))


def test_retrain_created_and_validated_a_new_version(flow):
    r, reg = flow["v2"], flow["reg"]
    assert r["trained"] and r["version"] == "2" and r["stage"] == "validated" and r["verdict"] == "ACCEPT"
    assert reg.production_version() == "1"                          # retraining never changes production
    assert [v["stage"] for v in reg.list_versions()] == ["production", "validated"]
    assert reg.status()["alias_validated"] == "2"


def test_version_metadata_params_metrics_and_dataset_lineage_are_recorded(flow, policy):
    reg = flow["reg"]
    info = reg.version_info(2)
    t = info["tags"]
    _, ds_info = ds.load_features_frame(ROOT, policy)
    assert t["dataset_sha256"] == ds_info["sha256"] and t["dataset_dvc_md5"] == ds_info["dvc_recorded_md5"]
    assert (t["train_end"], t["eval_start"], t["eval_end"], t["parent_version"], t["seed"]) == ("2022-04-02", "2022-04-03", "2022-04-23", "1", "42")
    assert t["git_commit"] and t["policy_sha256"] == flow["sha"] and t["lifecycle_stage"] == "validated"
    assert t["artifact_sha256"] == sha256_file(info["artifact_dir"] / "model.skops")
    run = reg.client.get_run(info["run_id"])
    assert run.data.params["n_estimators"] == "100" and run.data.params["train_rows"] == "6003" and run.data.params["parent_version"] == "1"
    assert {"eval_mae", "eval_rmse", "eval_r2", "eval_relative_mae_change_pct"} <= set(run.data.metrics)
    names = {a.path for a in reg.client.list_artifacts(info["run_id"])}
    assert {"retrain_manifest.json", "trigger_decision.json", "evaluation"} <= names


def test_registered_signature_is_the_29_feature_serving_contract(flow, names):
    pyfunc, raw, info = flow["reg"].load_model(2)
    sig = pyfunc.metadata.get_input_schema()
    assert sig.input_names() == names and [str(c.type) for c in sig.inputs].count("DataType.long") == 5
    assert list(raw.feature_names_in_) == names


def test_registered_model_is_scored_not_just_the_in_memory_model(flow):
    reg = flow["reg"]
    report = reg._load_evaluation(2, reg.version_info(2))
    assert report["candidate"]["artifact_sha256"] == reg.version_info(2)["tags"]["artifact_sha256"]
    assert report["windows"]["eval_rows"] == 453 and report["champion"]["version"] == "1"
    assert report["champion"]["metrics"]["mae"] == pytest.approx(0.8834, abs=1e-4)


def test_ledger_is_hash_chained_and_tamper_evident(flow, tmp_path):
    reg = flow["reg"]
    ok, problems = reg.ledger.verify()
    assert ok and problems == []
    events = [e["event"] for e in reg.ledger.entries()]
    assert events == ["BOOTSTRAPPED", "CANDIDATE_REGISTERED", "EVALUATED", "VALIDATED"]
    copy = tmp_path / "ledger.jsonl"
    lines = reg.ledger.path.read_text().splitlines()
    edited = json.loads(lines[2]); edited["details"]["verdict"] = "ACCEPT"; edited["details"]["failed_checks"] = ["x"]
    copy.write_text("\n".join([lines[0], lines[1], json.dumps(edited, sort_keys=True), lines[3]]) + "\n")
    ok, problems = Ledger(copy).verify()
    assert not ok and "content hash mismatch" in problems[0]
    copy.write_text("\n".join([lines[0], lines[2], lines[3]]) + "\n")        # a removed entry
    assert not Ledger(copy).verify()[0]


def test_each_retrain_creates_a_new_version_and_does_not_disturb_older_ones(flow):
    reg, small = flow["reg"], flow["small"]
    before = sha256_file(reg.version_info(2)["artifact_dir"] / "model.skops")
    r = run_retraining(ROOT, small, flow["sha"], reg, actor=ACTOR, train_end="2022-03-31", eval_start="2022-04-01", force=True)
    assert r["version"] == "3" and r["stage"] in ("validated", "rejected")
    assert sha256_file(reg.version_info(2)["artifact_dir"] / "model.skops") == before
    flow["v3"] = r
    assert reg.status()["alias_validated"] == (("3" if r["stage"] == "validated" else "2"))


def test_reproducible_retraining_gives_identical_models_and_predictions(flow):
    reg, small = flow["reg"], flow["small"]
    a = run_retraining(ROOT, small, flow["sha"], reg, actor=ACTOR, train_end="2022-03-31", eval_start="2022-04-01", force=True)
    assert a["manifest_sha256"] == flow["v3"]["manifest_sha256"]                       # same data/params/seed/code -> same manifest
    ra, rb = (reg._load_evaluation(v, reg.version_info(v)) for v in ("3", a["version"]))
    assert ra["reproducibility"]["evaluation_prediction_fingerprint"] == rb["reproducibility"]["evaluation_prediction_fingerprint"]
    assert ra["candidate"]["metrics"] == pytest.approx(rb["candidate"]["metrics"], rel=1e-12, abs=1e-12)   # n_jobs=-1 summation order (QA F-1)
    flow["v4"] = a


# ---------------------------------------------------------------- Task 2/4: gating
def test_a_failing_candidate_is_rejected_and_cannot_be_promoted(flow):
    reg = flow["reg"]
    strict = merged(flow["small"], acceptance={"max_mae_regression_pct": -50.0})        # demands a 50% improvement
    r = run_retraining(ROOT, strict, flow["sha"], reg, actor=ACTOR, force=True)
    assert r["verdict"] == "REJECT" and r["stage"] == "rejected" and "mae_non_regression" in r["failed_checks"]
    with pytest.raises(LifecycleError, match="not validated"):
        reg.promote(r["version"], "Alice")
    assert reg.production_version() == "1"
    flow["rejected"] = r["version"]


def test_an_unevaluated_candidate_cannot_be_promoted(flow, small_policy, frame, names):
    reg = flow["reg"]
    w = ds.make_windows(frame, small_policy)
    from src.model_lifecycle.training import train_candidate
    model = train_candidate(w.train, names, "target_daily_yield", small_policy["training"]["hyperparameters"], 42)
    v = reg.register_candidate(model, run_name="manual", params={"x": 1}, metrics={"m": 1.0}, tags={"a": "b"},
                               version_tags={"train_end": "2022-04-02", "train_rows": 1, "reference_mae": 1.0}, artifacts={}, actor=ACTOR)
    assert reg.version_info(v)["stage"] == "candidate"
    with pytest.raises(LifecycleError, match="not validated"):
        reg.promote(v, "Alice")
    with pytest.raises(LifecycleError, match="candidate can be validated|no evaluation"):
        reg.validate(v, ACTOR)


def test_promotion_requires_a_named_approver(flow):
    with pytest.raises(LifecycleError, match="named approver"):
        flow["reg"].promote(2, "  ")
    assert flow["reg"].production_version() == "1"


def test_tampered_evaluation_report_blocks_promotion(flow):
    reg = flow["reg"]
    path = reg.dir / "evaluations" / "v2.json"
    original = path.read_text()
    try:
        path.write_text(original.replace('"verdict": "ACCEPT"', '"verdict": "ACCEPT" ', 1))
        with pytest.raises(LifecycleError, match="altered"):
            reg.promote(2, "Alice")
    finally:
        path.write_text(original)


# ---------------------------------------------------------------- Task 4: promotion and API loading
def test_validated_model_is_promoted_and_the_api_serves_it(flow):
    reg = flow["reg"]
    r = reg.promote(2, "Alice (reviewer)")
    assert r == {"promoted": "2", "previous": "1", "ledger_seq": r["ledger_seq"]}
    s = reg.status()
    assert s["consistent"] and s["alias_production"] == "2" and s["alias_previous"] == "1"
    assert [v["stage"] for v in reg.list_versions() if v["version"] in (1, 2)] == ["archived", "production"]
    assert reg.read_pointer()["approved_by"] == "Alice (reviewer)"
    check = verify_api_serves(ROOT, reg.dir, "2")
    assert check["ok"], check
    with api_client(reg) as c:
        info = c.get("/api/v1/model/info").json()
        assert info["registered_version"] == "2" and info["source"] == "lifecycle_registry" and info["previous_version"] == "1"
        assert info["offline_test_metrics"]["mae"] == pytest.approx(flow["v2"]["metrics"]["candidate"]["mae"])
        out = c.post("/api/v1/predict/batch", json=smoke_body(reg)).json()
        served = [x["predicted_specific_yield_kwh_per_kwp_day"] for x in out["results"]]
        assert out["results"][0]["model"]["registered_version"] == "2"
        _, raw, _ = reg.load_model(2)
        assert np.allclose(served, raw.predict(reg._smoke_frame()), rtol=0, atol=1e-9)


def test_blend_variant_remains_unavailable_through_the_versioned_api(flow):
    reg = flow["reg"]
    body = smoke_body(reg)["rows"][0]
    body["model_variant"] = "fallback_blend_50_50"
    with api_client(reg) as c:
        r = c.post("/api/v1/predict", json=body)
    assert r.status_code == 409 and r.json()["error"]["code"] == "MODEL_VARIANT_NOT_ENABLED"


def test_existing_frozen_api_is_unchanged_and_agrees_with_registry_v1(flow):
    reg = flow["reg"]
    settings = Settings(root=ROOT, model_source="local")
    assert settings.model_source == "local"
    provider = LocalFrozenModelProvider(settings)
    with TestClient(create_app(settings, provider_factory=lambda _: provider)) as c:
        assert c.get("/api/v1/health/ready").status_code == 200
        frozen = [x["predicted_specific_yield_kwh_per_kwp_day"] for x in c.post("/api/v1/predict/batch", json=smoke_body(reg)).json()["results"]]
    _, raw, _ = reg.load_model(1)
    assert np.allclose(frozen, raw.predict(reg._smoke_frame()), rtol=0, atol=1e-9)


# ---------------------------------------------------------------- Task 4/5: rollback and recovery
def test_rollback_restores_previous_version_and_the_api_follows(flow):
    reg = flow["reg"]
    with pytest.raises(LifecycleError, match="approver and a reason"):
        reg.rollback("Bob", "")
    r = reg.rollback("Bob (on-call)", "post-promotion check failed")
    assert r["production"] == "1" and r["rolled_back_from"] == "2"
    s = reg.status()
    assert s["consistent"] and s["alias_production"] == "1" and s["alias_previous"] is None
    assert reg.version_info(2)["tags"]["rolled_back"] == "true" and reg.version_info(2)["stage"] == "archived"
    assert verify_api_serves(ROOT, reg.dir, "1")["ok"]
    with pytest.raises(LifecycleError, match="no previous production"):
        reg.rollback("Bob", "again")                               # no silent toggling back to the bad version


def test_rollback_refuses_never_served_or_rejected_versions(flow):
    reg = flow["reg"]
    with pytest.raises(LifecycleError, match="never in production"):
        reg.rollback("Bob", "x", to_version=flow["rejected"])
    with pytest.raises(LifecycleError, match="already the production"):
        reg.rollback("Bob", "x", to_version=1)


def test_explicit_roll_forward_to_a_previously_served_version(flow):
    reg = flow["reg"]
    r = reg.rollback("Bob", "incident cleared, restoring v2", to_version=2)
    assert r["production"] == "2" and verify_api_serves(ROOT, reg.dir, "2")["ok"]
    reg.rollback("Bob", "return to v1 for the rest of the scenario", to_version=1)
    assert reg.production_version() == "1"


# ---------------------------------------------------------------- Task 5: fail-closed behaviour and crash recovery
def test_corrupt_pointer_fails_closed_then_reconcile_recovers(flow):
    reg = flow["reg"]
    good = reg.pointer_path.read_text()
    reg.pointer_path.write_text(good.replace('"version": "1"', '"version": "2"'))
    with pytest.raises(LifecycleError, match="integrity"):
        reg.read_pointer()
    with api_client(reg) as c:                                       # API refuses to start serving: no silent fallback
        r = c.get("/api/v1/health/ready")
        assert r.status_code == 503 and r.json()["error"]["details"]["model"] == "INITIALIZATION_FAILED"
        assert c.post("/api/v1/predict/batch", json=smoke_body(reg)).status_code == 503
    reg.pointer_path.write_text("{not json")
    with pytest.raises(LifecycleError, match="unreadable"):
        reg.read_pointer()
    reg.reconcile()
    assert reg.read_pointer()["version"] == "1" and verify_api_serves(ROOT, reg.dir, "1")["ok"]


def test_crash_after_ledger_write_is_detected_and_repaired(flow):
    reg = flow["reg"]
    # Simulate a crash after the write-ahead ledger entry but before aliases/pointer were updated.
    art = reg.version_info(2)["tags"]["artifact_sha256"]
    reg.ledger.append("ROLLED_BACK", version="2", actor="crash-simulation", previous_version="1", rolled_back_from="1",
                      reason="simulated crash", artifact_sha256=art)
    s = reg.status()
    assert not s["consistent"] and not s["pointer"]["valid"] and "stale" in s["pointer"]["problem"]
    with api_client(reg) as c:
        assert c.get("/api/v1/health/ready").status_code == 503
    reg.reconcile()
    s = reg.status()
    assert s["consistent"] and s["alias_production"] == "2" and reg.read_pointer()["version"] == "2"
    reg.rollback("Bob", "back to v1", to_version=1)
    assert reg.status()["consistent"] and reg.production_version() == "1"


def test_tampered_ledger_blocks_every_state_change(flow):
    reg = flow["reg"]
    original = reg.ledger.path.read_text()
    try:
        lines = original.splitlines()
        edited = json.loads(lines[0]); edited["actor"] = "mallory"
        reg.ledger.path.write_text("\n".join([json.dumps(edited, sort_keys=True)] + lines[1:]) + "\n")
        with pytest.raises(LifecycleError, match="ledger integrity"):
            reg.read_pointer()
        with pytest.raises(Exception, match="ledger integrity"):
            reg.rollback("Bob", "x", to_version=2)
    finally:
        reg.ledger.path.write_text(original)
    assert reg.status()["ledger"]["intact"]


def test_status_summarises_all_versions(flow):
    s = flow["reg"].status()
    assert s["consistent"] and s["ledger"]["intact"] and len(s["versions"]) >= 5
    assert {v["stage"] for v in s["versions"]} >= {"production", "archived", "rejected"}


# ---------------------------------------------------------------- private-registry negative tests
def test_tampered_model_bytes_are_refused_before_deserialisation(fresh_registry):
    reg = fresh_registry
    f = reg.version_info(1)["artifact_dir"] / "model.skops"
    data = bytearray(f.read_bytes()); data[len(data) // 2] ^= 0xFF
    f.write_bytes(bytes(data))
    with pytest.raises(LifecycleError, match="SHA-256 differs"):
        reg.load_model(1)
    with pytest.raises(Exception):
        create_versioned_app(Settings(root=ROOT, model_source="lifecycle_registry"), reg.dir)
        from src.model_lifecycle.serving import VersionedRegistryProvider
        VersionedRegistryProvider(Settings(root=ROOT, model_source="lifecycle_registry"), reg.dir)


def test_bootstrap_refuses_a_second_initialisation(fresh_registry):
    with pytest.raises(LifecycleError, match="already initialised"):
        fresh_registry.bootstrap("again")


def test_registry_artifacts_resolve_after_the_directory_is_moved(fresh_registry, tmp_path):
    reg = fresh_registry
    moved = tmp_path / "moved"
    shutil.copytree(reg.dir / "artifacts", moved / "artifacts")
    probe = LifecycleRegistry(ROOT, reg.policy, moved)
    loc = "file:///nonexistent/machine/model_registry/artifacts/" + reg.version_info(1)["artifact_dir"].relative_to(reg.dir / "artifacts").as_posix()
    assert probe._resolve_artifact_dir(loc) == moved / reg.version_info(1)["artifact_dir"].relative_to(reg.dir)
    with pytest.raises(LifecycleError, match="not found"):
        probe._resolve_artifact_dir("file:///nonexistent/elsewhere/xyz")


def test_serving_requires_a_pointer(tmp_path, policy):
    empty = LifecycleRegistry(ROOT, policy, tmp_path / "empty")
    with pytest.raises(LifecycleError, match="unreadable"):
        empty.read_pointer()


def test_retrain_does_nothing_without_a_trigger_unless_forced(fresh_registry, policy, policy_sha, frame, tmp_path):
    old = frame[frame["Date"] <= "2022-03-03"]
    path = tmp_path / "old_features.csv"
    old.to_csv(path, index=False)
    r = run_retraining(ROOT, policy, policy_sha, fresh_registry, actor=ACTOR, dataset_path=path)
    assert r["trained"] is False and r["trigger"]["decision"] == "NO_ACTION"
    assert len(fresh_registry.list_versions()) == 1


def test_evaluation_against_a_different_champion_cannot_be_promoted(fresh_registry, policy, policy_sha):
    reg = fresh_registry
    r = run_retraining(ROOT, policy, policy_sha, reg, actor=ACTOR)
    assert r["stage"] == "validated"
    path = reg.dir / "evaluations" / f"v{r['version']}.json"
    report = json.loads(path.read_text())
    report["champion"]["version"] = "7"                         # as if it had been scored against another production model
    path.write_text(json.dumps(report, indent=1, sort_keys=True, default=str))
    reg.client.set_model_version_tag(reg.name, r["version"], "evaluation_report_sha256", sha256_file(path))
    with pytest.raises(LifecycleError, match="re-evaluate against the current production"):
        reg.promote(r["version"], "Alice")
    assert reg.production_version() == "1" and reg.status()["consistent"]
