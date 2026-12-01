"""Manual input drift evaluation against actual approved Phase 5 fit rows.

The older PSI summary API in drift.py is retained for its existing callers.
This evaluator never reconstructs observations from quantiles or alters inference.
"""
import hashlib
import json
import math
from datetime import datetime, timezone
from numbers import Real
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from app.backend.contracts import HistoricalFeatures
from app.backend.model_loaders.verified_registry import INTEGER_FEATURES

MIN_SAMPLES = 100
FAMILY_ALPHA = 0.05
MIN_CDF_EFFECT = 0.10
STATUSES = ("STABLE", "DRIFTED", "INSUFFICIENT_DATA", "INVALID_DATA")
SOURCES = {
    "heldout": "Offline approved held-out test (March–April 2022)",
    "validation": "Offline validation (already included in fit reference)",
    "calibration_stable": "Synthetic test: reference resample, seed 2026",
    "calibration_shifted": "Synthetic test: reference resample +15 C lag1_temp_mean",
    "calibration_invalid": "Synthetic test: missing temperature and fractional month",
    "live_window": "Manual API input window (process memory; traffic origin unverified)",
    "recorded_live": "Persisted LIVE inputs (operator-declared; last 7 days / 2,000 rows)",
    "recorded_historical": "Persisted HISTORICAL/OFFLINE inputs (last 7 days / 2,000 rows)",
    "recorded_simulated": "Persisted SIMULATED requests (collection test; never production)",
}


def file_provenance(path, root):
    return {"path": Path(path).relative_to(root).as_posix(),
            "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest()}


def load_reference(root):
    """Final estimator fit was train + validation: 4383 + 945 = 5328 rows."""
    root = Path(root)
    metadata = json.loads((root / "models/phase5/final_model_metadata.json").read_text())
    names = metadata["feature_space"]["predictive_feature_names"]
    handoff = json.loads((root / "configs/registry_peer_champion.json").read_text())
    signature = handoff["signature"]["inputs"]
    if (names != list(HistoricalFeatures.model_fields) or names != handoff["feature_names"]
            or names != [f["name"] for f in signature]
            or {f["name"] for f in signature if f["type"] == "long"} != INTEGER_FEATURES
            or any(f["type"] != ("long" if f["name"] in INTEGER_FEATURES else "double") for f in signature)):
        raise ValueError("Approved model contracts disagree")
    paths = [root / f"data/processed/unisolar/peer_cohort/{s}.csv" for s in ("train", "validation")]
    frames = [pd.read_csv(p) for p in paths]
    expected = metadata["peer_cohort_models"]["primary_model"]["training_sample_count"]
    if [len(f) for f in frames] != [4383, 945] or sum(map(len, frames)) != expected:
        raise ValueError("Approved fit reference has unexpected row counts")
    return pd.concat(frames, ignore_index=True)[names], {
        "label": "Approved Phase 5 Peer Cohort combined pretest fit reference",
        "kind": "training_reference", "rows": expected,
        "date_range": "2021-05-01 to 2022-02-28",
        "files": [file_provenance(p, root) for p in paths],
    }


def _values(frame, name, constraints):
    n = len(frame)
    if name not in frame:
        return np.array([], dtype=float), {"rows": n, "valid": 0, "missing": n, "invalid": 0,
                                          "missing_rate": 1.0, "invalid_rate": 0.0, "column_missing": True}
    series = frame[name]
    missing = series.isna().to_numpy()
    numeric = series.map(lambda v: isinstance(v, Real) and not isinstance(v, (bool, np.bool_))).to_numpy(bool)
    values = pd.to_numeric(series.where(numeric), errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    valid = numeric & np.isfinite(values) & (np.abs(values) <= np.finfo(np.float32).max)
    if name in INTEGER_FEATURES:
        valid &= values == np.floor(values)
    for key, op in (("minimum", np.greater_equal), ("maximum", np.less_equal),
                    ("exclusiveMinimum", np.greater), ("exclusiveMaximum", np.less)):
        if key in constraints:
            valid &= op(values, constraints[key])
    # Mirror the HTTP contract's calendar consistency without modifying rows.
    if name == "is_weekend" and "day_of_week" in frame:
        days = pd.to_numeric(frame["day_of_week"], errors="coerce").to_numpy(dtype=float, na_value=np.nan)
        valid &= values == (days >= 5)
    if name == "day_of_year" and "month" in frame:
        months = pd.to_numeric(frame["month"], errors="coerce").to_numpy(dtype=float, na_value=np.nan)
        good_month = np.isfinite(months) & (months >= 1) & (months <= 12) & (months == np.floor(months))
        indices = np.where(good_month, months - 1, 0).astype(int)
        starts = np.array((1, 32, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335))[indices]
        lengths = np.array((31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31))[indices]
        ends = np.minimum(366, starts + lengths - 1 + (indices >= 2))
        valid &= good_month & (values >= starts) & (values <= ends)
    invalid = ~missing & ~valid
    return values[valid], {"rows": n, "valid": int(valid.sum()), "missing": int(missing.sum()),
        "invalid": int(invalid.sum()), "missing_rate": float(missing.mean()) if n else 0.0,
        "invalid_rate": float(invalid.mean()) if n else 0.0, "column_missing": False}


def _distribution(ref, cur):
    """Common histogram edges with explicit overflow bins; no raw observations returned."""
    if not len(ref):
        return {"bins": [], "reference": [], "current": []}
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, 11)))
    labels = ["below reference min"]
    if len(edges) == 1:
        # Three bins distinguish a point mass from either direction of movement.
        x = float(edges[0])
        counts = lambda a: [int((a < x).sum()), int((a == x).sum()), int((a > x).sum())]
        r, c = counts(ref), counts(cur)
        labels = ["below reference value", "reference value", "above reference value"]
    else:
        bounds = np.r_[-np.inf, edges, np.inf]
        r, c = np.histogram(ref, bounds)[0], np.histogram(cur, bounds)[0]
        labels += [f"{a:.6g} to {b:.6g}" for a, b in zip(edges[:-1], edges[1:])]
        labels += ["at/above reference max"]
    return {"bins": labels, "reference": [float(v / len(ref)) for v in r],
            "current": [float(v / len(cur)) if len(cur) else 0.0 for v in c]}


def evaluate(reference, current, *, reference_provenance=None, current_provenance=None):
    """Conservative two-sample ECDF/DKW bound, Bonferroni across all 29 inputs.

    DKW handles ties/discrete inputs and constants, unlike continuous KS p-values.
    Nominal error control assumes independent observations; these historical
    site-day rows are correlated, so production significance is not asserted.
    """
    names = list(HistoricalFeatures.model_fields)
    constraints = HistoricalFeatures.model_json_schema()["properties"]
    schema = {"missing_columns": [n for n in names if n not in current],
              "unexpected_columns": [str(n) for n in current.columns if n not in names],
              "duplicate_columns": bool(current.columns.duplicated().any()),
              "reordered": list(current.columns) != names}
    duplicate = schema["duplicate_columns"] or bool(reference.columns.duplicated().any())
    features = {}
    for name in names:
        r, rq = _values(pd.DataFrame(columns=names) if duplicate else reference, name, constraints[name])
        c, cq = _values(pd.DataFrame(columns=names) if duplicate else current, name, constraints[name])
        nr, nc = len(r), len(c)
        threshold = None
        score = None
        detected = False
        bound = None
        if nr >= MIN_SAMPLES and nc >= MIN_SAMPLES:
            log_term = math.log(4 * len(names) / FAMILY_ALPHA) / 2
            threshold = max(MIN_CDF_EFFECT, math.sqrt(log_term / nr) + math.sqrt(log_term / nc))
            score = float(stats.ks_2samp(r, c, method="asymp").statistic)
            bound = min(1.0, 4 * math.exp(-2 * (score / (1 / math.sqrt(nr) + 1 / math.sqrt(nc))) ** 2))
            detected = score > threshold
        quality_problem = duplicate or any(q["missing"] or q["invalid"] or q["column_missing"] for q in (rq, cq))
        status = ("INVALID_DATA" if quality_problem else "INSUFFICIENT_DATA" if score is None
                  else "DRIFTED" if detected else "STABLE")
        features[name] = {"status": status, "drift_detected": detected,
            "type": "int64" if name in INTEGER_FEATURES else "float64",
            "method": "two-sample ECDF / DKW + Bonferroni", "score": score,
            "threshold": threshold, "minimum_cdf_effect": MIN_CDF_EFFECT,
            "p_value_upper_bound": bound, "alpha_per_feature": FAMILY_ALPHA / len(names),
            "reference": rq, "current": cq, "distribution": _distribution(r, c)}
    statuses = [f["status"] for f in features.values()]
    overall = next((s for s in ("INVALID_DATA", "INSUFFICIENT_DATA", "DRIFTED") if s in statuses), "STABLE")
    if schema["unexpected_columns"] or duplicate:
        overall = "INVALID_DATA"
    report = {"status": overall, "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "monitored_features": len(names), "drifted_features": sum(f["drift_detected"] for f in features.values()),
        "valid_observations": min(f["current"]["valid"] for f in features.values()),
        "reference_rows": len(reference), "current_rows": len(current), "schema": schema,
        "reference_provenance": reference_provenance or {"kind": "caller_supplied_reference"},
        "current_provenance": current_provenance or {"kind": "caller_supplied_offline"},
        "policy": {"minimum_samples_per_feature": MIN_SAMPLES, "family_alpha": FAMILY_ALPHA,
            "minimum_cdf_effect": MIN_CDF_EFFECT, "missing_policy": "No imputation; any missing or invalid input makes status INVALID_DATA",
            "decision": "Any feature above both statistical and practical thresholds; quality/insufficiency takes priority",
            "caution": "Manual evaluation. Nominal statistical bound assumes independent observations; temporal/site correlation limits interpretation. Drift is not an accuracy verdict."},
        "features": features}
    kind = report["current_provenance"].get("kind")
    report["data_mode"] = ("INSUFFICIENT_DATA" if overall == "INSUFFICIENT_DATA" else
        report["current_provenance"].get("mode", "SIMULATED" if kind == "synthetic_test" else "HISTORICAL_OFFLINE"))
    return report


def approved_evaluation(root, source, window=None, observation_store=None):
    if source not in SOURCES:
        raise ValueError("Select an approved evaluation source")
    reference, provenance = load_reference(root)
    current_provenance = {"label": SOURCES[source], "kind": "offline_evaluation"}
    if source.startswith("recorded_"):
        from monitoring.observations import ObservationStore
        store = observation_store or ObservationStore(Path(root) / ".person2-local/observations.sqlite3")
        mode = {"recorded_live": "LIVE", "recorded_historical": "HISTORICAL_OFFLINE", "recorded_simulated": "SIMULATED"}[source]
        current, current_provenance = store.current(mode)
    elif source in ("heldout", "validation"):
        path = Path(root) / f"data/processed/unisolar/peer_cohort/{'test' if source == 'heldout' else source}.csv"
        current = pd.read_csv(path)[list(reference)]
        current_provenance["files"] = [file_provenance(path, Path(root))]
        current_provenance["overlaps_reference"] = source == "validation"
    elif source.startswith("calibration_"):
        current = reference.sample(1000, random_state=2026).copy()
        current_provenance.update(kind="synthetic_test", seed=2026, overlaps_reference=True)
        if source == "calibration_shifted":
            current["lag1_temp_mean"] += 15
            current_provenance["change"] = "lag1_temp_mean +15 degrees C"
        elif source == "calibration_invalid":
            current = current.reset_index(drop=True)
            current.loc[0, "lag1_temp_mean"] = np.nan
            current["month"] = current["month"].astype(float)
            current.loc[1, "month"] = 1.5
            current_provenance["change"] = "One missing lag1_temp_mean; one fractional month (never sent to inference)"
    else:
        current = window.frame() if window is not None else pd.DataFrame(columns=reference.columns)
        if current.empty:
            current = pd.DataFrame(columns=reference.columns)
        current_provenance.update(kind="unverified_api_window", production_verified=False,
                                  note="Inputs can include historical replay/tests; not proof of production observations")
    return evaluate(reference, current, reference_provenance=provenance, current_provenance=current_provenance)


def publish_metrics(report, registry):
    for mode in ("LIVE", "HISTORICAL_OFFLINE", "SIMULATED", "INSUFFICIENT_DATA"):
        registry.set_gauge("solarselect_data_drift_mode", int(mode == report["data_mode"]), mode=mode)
    for status in STATUSES:
        registry.set_gauge("solarselect_data_drift_status", int(status == report["status"]), status=status)
    registry.set_gauge("solarselect_data_drift_drifted_features", report["drifted_features"])
    registry.set_gauge("solarselect_data_drift_valid_observations", report["valid_observations"])
    registry.set_gauge("solarselect_data_drift_last_evaluation_timestamp_seconds",
                       datetime.fromisoformat(report["evaluated_at"]).timestamp())
