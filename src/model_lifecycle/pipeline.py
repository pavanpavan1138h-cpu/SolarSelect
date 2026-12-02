"""Retraining workflow: triggers -> dataset checks -> candidate training -> registration -> evaluation -> gate.

The workflow ends at ``validated`` or ``rejected``. Promotion to production is a separate,
explicit, human-approved step (``LifecycleRegistry.promote``).
"""
import time

import numpy as np
import pandas as pd

from src.model_lifecycle import dataset as ds
from src.model_lifecycle.evaluation import evaluate
from src.model_lifecycle.provenance import code_version, environment, sha256_json
from src.model_lifecycle.training import prediction_fingerprint, train_candidate
from src.model_lifecycle.triggers import evaluate_triggers


def check_triggers(root, policy, registry, *, dataset_path=None, as_of=None, manual_reason=None):
    frame, info = ds.load_features_frame(root, policy, dataset_path)
    prod = registry.production_version()
    champion = registry.champion_meta(prod)
    _, raw, _ = registry.load_model(prod)
    last = None
    for v in reversed(registry.list_versions()):
        tag = registry.version_info(v["version"])["tags"].get("data_as_of")
        if tag:
            last = tag
            break
    result = evaluate_triggers(policy, frame, ds.contract_features(), champion_meta=champion, champion_model=raw,
                               as_of=as_of, manual_reason=manual_reason, last_candidate_date=last)
    result["dataset"] = info
    return result


def run_retraining(root, policy, policy_sha, registry, *, actor, dataset_path=None, train_end=None, eval_start=None,
                   eval_end=None, as_of=None, manual_reason=None, force=False):
    started = time.time()
    names, dcfg = ds.contract_features(), policy["dataset"]
    frame, ds_info = ds.load_features_frame(root, policy, dataset_path)
    dataset_checks = ds.validate_frame(frame, root, policy)

    prod = registry.production_version()
    champion = registry.champion_meta(prod)
    trig = check_triggers(root, policy, registry, dataset_path=dataset_path, as_of=as_of, manual_reason=manual_reason)
    if trig["decision"] != "RETRAIN" and not force:
        return {"trained": False, "trigger": trig, "message": "No retraining trigger fired (use --force or --reason to override)."}
    if trig["decision"] != "RETRAIN":
        trig["forced"] = True

    windows = ds.make_windows(frame, policy, train_end=train_end, eval_start=eval_start, eval_end=eval_end)
    model = train_candidate(windows.train, names, dcfg["target_column"], policy["training"]["hyperparameters"],
                            policy["training"]["seed"])
    eval_pred = model.predict(windows.evaluation[names])
    code, env = code_version(root), environment()
    manifest = {"policy_sha256": policy_sha, "policy_version": policy["policy_version"], "seed": policy["training"]["seed"],
                "hyperparameters": policy["training"]["hyperparameters"], "windows": windows.info, "dataset": ds_info,
                "code": code, "environment": env, "trigger": {k: trig[k] for k in ("decision", "reason", "as_of", "hard_triggers", "soft_triggers")},
                "evaluation_prediction_fingerprint": prediction_fingerprint(eval_pred), "parent_version": prod}
    manifest_sha = sha256_json(manifest)
    params = {**policy["training"]["hyperparameters"], "seed": policy["training"]["seed"], "algorithm": policy["model"]["algorithm"],
              "train_start": windows.info["train_start"], "train_end": windows.info["train_end"],
              "train_rows": windows.info["train_rows"], "eval_start": windows.info["eval_start"],
              "eval_end": windows.info["eval_end"], "parent_version": prod, "policy_sha256": policy_sha}
    version = registry.register_candidate(
        model, run_name=f"retrain-candidate-{windows.info['train_end']}", params=params,
        metrics={"train_rows": windows.info["train_rows"], "eval_rows": windows.info["eval_rows"],
                 "trigger_hard": len(trig["hard_triggers"]), "trigger_soft": len(trig["soft_triggers"])},
        tags={"source": "retraining_pipeline", "parent_version": str(prod), "git_commit": code["commit"],
              "dataset_sha256": ds_info["sha256"], "manifest_sha256": manifest_sha, "actor": actor},
        version_tags={"train_start": windows.info["train_start"], "train_end": windows.info["train_end"],
                      "train_rows": windows.info["train_rows"], "eval_start": windows.info["eval_start"],
                      "eval_end": windows.info["eval_end"], "data_as_of": trig["as_of"],
                      "dataset_path": ds_info["path"], "dataset_sha256": ds_info["sha256"],
                      "dataset_dvc_md5": ds_info["dvc_recorded_md5"] or ds_info["md5"],
                      "train_keys_sha256": windows.info["train_keys_sha256"], "policy_sha256": policy_sha,
                      "git_commit": code["commit"], "seed": policy["training"]["seed"], "parent_version": prod,
                      "manifest_sha256": manifest_sha, "source": "retraining_pipeline",
                      "trigger_decision": trig["decision"],
                      "trigger_reasons": ",".join(t["trigger"] for t in trig["hard_triggers"] + trig["soft_triggers"]) or "forced",
                      "reference_mae": "pending"},
        artifacts={"retrain_manifest.json": manifest, "trigger_decision.json": trig}, actor=actor)

    cand_pyfunc, cand_raw, cand_info = registry.load_model(version)
    registry.smoke_check(version, cand_pyfunc, cand_info)
    _, champ_raw, champ_info = registry.load_model(prod)
    report = evaluate(cand_raw, champ_raw, windows.evaluation, names, policy, windows=windows.info,
                      candidate_meta={"version": version, "train_end": windows.info["train_end"],
                                      "train_rows": windows.info["train_rows"], "run_id": cand_info["run_id"],
                                      "artifact_sha256": cand_info["tags"]["artifact_sha256"]},
                      champion_meta={"version": prod, "train_end": champion["train_end"], "train_rows": champion["train_rows"],
                                     "artifact_sha256": champion["artifact_sha256"], "reference_mae": champion["reference_mae"]})
    report["trigger"] = {k: trig[k] for k in ("decision", "reason", "as_of", "hard_triggers", "soft_triggers", "signals")}
    report["reproducibility"] = {"manifest_sha256": manifest_sha, "seed": policy["training"]["seed"], "policy_sha256": policy_sha,
                                 "evaluation_prediction_fingerprint": manifest["evaluation_prediction_fingerprint"],
                                 "code": code, "dataset": ds_info}
    # The candidate's reference MAE (for later performance triggers) is its measured held-out MAE.
    registry.client.set_model_version_tag(registry.name, version, "reference_mae", str(report["candidate"]["metrics"]["mae"]))
    registry.record_evaluation(version, report, actor)
    stage = registry.validate(version, actor)
    return {"trained": True, "version": version, "stage": stage, "verdict": report["verdict"],
            "improvement": report["improvement"], "failed_checks": report["failed_checks"],
            "metrics": {"candidate": report["candidate"]["metrics"], "champion": report["champion"]["metrics"],
                        "persistence": report["persistence_baseline"]["metrics"]},
            "relative_change_vs_champion_pct": report["relative_change_vs_champion_pct"],
            "manifest_sha256": manifest_sha, "elapsed_seconds": round(time.time() - started, 2), "trigger": trig}


def reproduce_frozen_champion(root, policy):
    """Retrain on the frozen Phase 5 window and compare with the frozen artifact (read-only).

    Separates exact inference-tree reproduction from strict all-statistics
    equality. Both diagnostics remain visible; no frozen bytes are changed.
    """
    import joblib
    from src.model_lifecycle.training import trees_equal
    names = ds.contract_features()
    frame, info = ds.load_features_frame(root, policy)
    window = ds.frozen_phase5_window(root, policy)
    model = train_candidate(window, names, policy["dataset"]["target_column"], policy["training"]["hyperparameters"],
                            policy["training"]["seed"])
    twin = train_candidate(window, names, policy["dataset"]["target_column"], policy["training"]["hyperparameters"],
                           policy["training"]["seed"])
    frozen = joblib.load(root / "models/phase5/final/peer_cohort/final_extra_trees.joblib")
    probe = frame[frame["split"] == "test"][names]
    diff = float(np.max(np.abs(model.predict(probe) - frozen.predict(probe))))
    diagnostics = {"parameters_equal": model.get_params(deep=False) == frozen.get_params(deep=False), "tree_fields": {}}
    for name in ('children_left', 'children_right', 'feature', 'threshold', 'value', 'impurity', 'n_node_samples', 'weighted_n_node_samples'):
        arrays = [(getattr(a.tree_, name), getattr(b.tree_, name)) for a,b in zip(model.estimators_, frozen.estimators_)]
        shapes_equal = all(a.shape == b.shape for a,b in arrays)
        diagnostics['tree_fields'][name] = {'shapes_equal':shapes_equal, 'exact':shapes_equal and all(np.array_equal(a,b) for a,b in arrays),
                                           'max_abs_diff':max(float(np.max(np.abs(a-b))) for a,b in arrays) if shapes_equal else None}
    return {"train_rows": int(len(window)), "trees_identical_to_frozen_champion": bool(trees_equal(model, frozen)),
            "inference_trees_identical_to_frozen_champion": bool(trees_equal(model, frozen, include_impurity=False)),
            "two_fresh_runs_identical": bool(trees_equal(model, twin)), "max_abs_prediction_diff_vs_frozen": diff,
            "probe_rows": int(len(probe)), "dataset_sha256": info["sha256"], "diagnostics":diagnostics}
