"""Retraining trigger logic.

Drift alone never forces a retrain (Person 4 runbook: feature drift is not proof of
degraded accuracy). Hard triggers act on confirmed accuracy loss or an explicit
operator request; soft triggers must corroborate each other.
"""
import numpy as np
import pandas as pd

from monitoring.drift import psi


def _psi_scan(reference, current, names, min_rows):
    if len(reference) < min_rows or len(current) < min_rows:
        return {"status": "INSUFFICIENT_DATA", "max_psi": None, "worst_feature": None, "features": {}}
    scores = {}
    for n in names:
        v = psi(reference[n], current[n])
        if v is not None:
            scores[n] = v
    if not scores:
        return {"status": "INSUFFICIENT_DATA", "max_psi": None, "worst_feature": None, "features": {}}
    worst = max(scores, key=scores.get)
    return {"status": "OK", "max_psi": scores[worst], "worst_feature": worst,
            "features": {k: round(v, 4) for k, v in sorted(scores.items(), key=lambda kv: -kv[1])[:8]}}


def evaluate_triggers(policy, frame, feature_names, *, champion_meta, champion_model=None, as_of=None,
                      manual_reason=None, last_candidate_date=None):
    """Decide whether to retrain. ``as_of`` defaults to the newest labelled date (deterministic, not wall clock)."""
    t, ds = policy["triggers"], policy["dataset"]
    dcol, target = ds["date_column"], ds["target_column"]
    as_of = pd.Timestamp(as_of) if as_of else frame[dcol].max()
    train_end = pd.Timestamp(champion_meta["train_end"])
    reference = frame[frame[dcol] <= train_end]
    new = frame[(frame[dcol] > train_end) & (frame[dcol] <= as_of)]
    signals, hard, soft = {}, [], []

    # 1. Outcome-based: needs labels. Hard trigger.
    perf = {"status": "NO_LABELS", "n": int(len(new))}
    if champion_model is not None and len(new) >= t["performance_min_labelled_rows"]:
        pred = np.asarray(champion_model.predict(new[feature_names]), float).reshape(-1)
        mae = float(np.abs(pred - new[target].to_numpy(float)).mean())
        ratio = mae / champion_meta["reference_mae"]
        perf = {"status": "OK", "n": int(len(new)), "mae": mae, "reference_mae": champion_meta["reference_mae"],
                "mae_ratio_to_reference": ratio, "threshold": t["performance_mae_ratio"]}
        if ratio > t["performance_mae_ratio"]:
            hard.append({"trigger": "performance_degradation",
                         "detail": f"MAE ratio {ratio:.3f} > {t['performance_mae_ratio']} on {len(new)} labelled rows"})
    signals["performance"] = perf

    # 2. Operator request. Hard trigger.
    if manual_reason:
        hard.append({"trigger": "manual_request", "detail": manual_reason})

    # 3. New labelled data volume. Soft trigger.
    signals["new_labelled_rows"] = {"rows": int(len(new)), "since": str(train_end.date()),
                                    "threshold": t["min_new_labelled_rows"]}
    if len(new) >= t["min_new_labelled_rows"]:
        soft.append({"trigger": "new_labelled_data", "detail": f"{len(new)} labelled site-days since {train_end.date()}"})

    # 4. Model age relative to the newest data. Soft trigger.
    age = int((as_of - train_end).days)
    signals["model_age_days"] = {"days": age, "threshold": t["max_model_age_days"]}
    if age >= t["max_model_age_days"]:
        soft.append({"trigger": "model_age", "detail": f"training data ends {age} days before {as_of.date()}"})

    # 5. Input drift. Soft trigger.
    excluded = set(t.get("drift_excluded_features", []))
    scanned = [n for n in feature_names if n not in excluded]
    drift = _psi_scan(reference, new, scanned, t["drift_min_rows"])
    drift["features_scanned"] = len(scanned)
    signals["feature_drift"] = {**drift, "threshold": t["drift_max_psi"]}
    if drift["status"] == "OK" and drift["max_psi"] >= t["drift_max_psi"]:
        soft.append({"trigger": "feature_drift", "detail": f"max PSI {drift['max_psi']:.3f} on {drift['worst_feature']}"})

    # Cooldown prevents retrain storms; hard triggers bypass it.
    cooldown = {"active": False, "days": t["cooldown_days"]}
    if last_candidate_date is not None:
        since = int((as_of - pd.Timestamp(last_candidate_date)).days)
        cooldown.update(active=0 <= since < t["cooldown_days"], days_since_last_candidate=since)

    if hard:
        decision, why = "RETRAIN", "hard trigger"
    elif len(soft) >= t["soft_triggers_required"]:
        decision, why = ("NO_ACTION", "cooldown active") if cooldown["active"] else ("RETRAIN", "soft triggers corroborate")
    else:
        decision, why = "NO_ACTION", f"{len(soft)} of {t['soft_triggers_required']} required soft triggers"
    return {"decision": decision, "reason": why, "as_of": str(as_of.date()), "hard_triggers": hard,
            "soft_triggers": soft, "cooldown": cooldown, "signals": signals,
            "champion_version": champion_meta.get("version"),
            "note": "Drift is advisory; retraining output is a candidate and is never promoted automatically."}
