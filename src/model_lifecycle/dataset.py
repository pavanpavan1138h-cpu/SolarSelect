"""Updated-dataset loading, contract validation and chronological windows for retraining.

The dataset is the output of ``src/prepare_phase3_data.py`` (the DVC stage that
builds every calendar, solar-geometry, lag, rolling and weather feature). This
module only validates and slices it, so training and serving cannot disagree on
a feature definition.
"""
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from app.backend.contracts import HistoricalFeatures
from app.backend.model_loaders.verified_registry import INTEGER_FEATURES
from src.model_lifecycle.provenance import dvc_md5_for, md5_file, sha256_file, sha256_json
from src.model_lifecycle.csv_compat import read_phase5_csv


class DatasetError(ValueError):
    pass


def contract_features():
    """The 29 serving features in API/estimator order."""
    return list(HistoricalFeatures.model_fields)


@dataclass
class Windows:
    train: pd.DataFrame
    evaluation: pd.DataFrame
    info: dict = field(default_factory=dict)


def load_features_frame(root, policy, path=None):
    """Read the processed feature table. ``path`` may override it with an updated file of identical schema."""
    ds = policy["dataset"]
    p = Path(path) if path else Path(root) / ds["features_file"]
    if not p.is_absolute():
        p = Path(root) / p
    if not p.exists():
        raise DatasetError(f"dataset not found: {p}")
    frame = read_phase5_csv(p)
    frame[ds["date_column"]] = pd.to_datetime(frame[ds["date_column"]], errors="raise")
    relative = p.resolve().relative_to(Path(root).resolve()).as_posix() if p.resolve().is_relative_to(Path(root).resolve()) else None
    info = {"path": relative or str(p), "sha256": sha256_file(p), "md5": md5_file(p), "rows": int(len(frame)),
            "dvc_recorded_md5": dvc_md5_for(root, relative) if relative else None}
    return frame, info


def validate_frame(frame, root, policy):
    """Fail closed on any schema, leakage or value problem. Returns the list of checks performed."""
    ds = policy["dataset"]
    names, target = contract_features(), ds["target_column"]
    checks = []

    def record(name, ok, detail=""):
        checks.append({"check": name, "passed": bool(ok), "detail": detail})
        if not ok:
            raise DatasetError(f"{name}: {detail}")

    required = [ds["site_column"], ds["date_column"], target] + names
    missing = [c for c in required if c not in frame.columns]
    record("required_columns", not missing, f"missing={missing}")
    record("target_not_a_feature", target not in names, target)
    sub = frame[names + [target]]
    record("numeric_columns", all(pd.api.types.is_numeric_dtype(sub[c]) for c in sub.columns), "all feature/target columns numeric")
    record("no_missing_or_nonfinite", bool(np.isfinite(sub.to_numpy(float)).all()), "no NaN/inf in features or target")
    key = [ds["site_column"], ds["date_column"]]
    record("unique_site_day", not frame.duplicated(key).any(), f"duplicates={int(frame.duplicated(key).sum())}")
    record("target_non_negative", bool((frame[target] >= 0).all()), "daily specific yield >= 0")
    record("integer_features_integral", all(((frame[c] % 1) == 0).all() for c in INTEGER_FEATURES), sorted(INTEGER_FEATURES).__repr__())

    dictionary = pd.read_csv(Path(root) / ds["feature_dictionary"], encoding="utf-8-sig").set_index("Feature")
    bad = [n for n in names if n not in dictionary.index or dictionary.loc[n, "Is_Predictive_Input"] != "Yes"
           or dictionary.loc[n, "Is_Target_Derived"] != "No"]
    record("feature_dictionary_leakage_audit", not bad, f"non-predictive or target-derived features={bad}")

    # Row-level contract: exactly the bounds the HTTP API enforces at inference time.
    violations = 0
    for row in frame[names].to_dict("records"):
        try:
            HistoricalFeatures.model_validate({k: (int(v) if k in INTEGER_FEATURES else float(v)) for k, v in row.items()})
        except Exception:  # pydantic.ValidationError; any failure counts
            violations += 1
    record("serving_contract_bounds", violations == 0, f"rows violating HistoricalFeatures bounds={violations}")
    return checks


def make_windows(frame, policy, *, train_end=None, eval_start=None, eval_end=None):
    """Chronological train/evaluation split. Defaults: last ``holdout_days`` dates form the evaluation window."""
    ds, ev = policy["dataset"], policy["evaluation"]
    dcol = ds["date_column"]
    last = frame[dcol].max()
    eval_end = pd.Timestamp(eval_end) if eval_end else last
    eval_start = pd.Timestamp(eval_start) if eval_start else eval_end - pd.Timedelta(days=ev["holdout_days"] - 1)
    train_end = pd.Timestamp(train_end) if train_end else eval_start - pd.Timedelta(days=1)
    if not train_end < eval_start <= eval_end:
        raise DatasetError("windows must satisfy train_end < eval_start <= eval_end")
    # Canonical row order (site, date) so a retrain does not depend on how the input file happens to be sorted.
    order = [ds["site_column"], dcol]
    train = frame[frame[dcol] <= train_end].sort_values(order, kind="stable")
    evaluation = frame[(frame[dcol] >= eval_start) & (frame[dcol] <= eval_end)].sort_values(order, kind="stable")
    if len(train) < ds["min_train_rows"]:
        raise DatasetError(f"training window has {len(train)} rows; policy minimum is {ds['min_train_rows']}")
    if len(evaluation) < ev["min_eval_rows"]:
        raise DatasetError(f"evaluation window has {len(evaluation)} rows; policy minimum is {ev['min_eval_rows']}")
    keys = lambda f: f[[ds["site_column"], dcol]].assign(**{dcol: f[dcol].dt.strftime("%Y-%m-%d")}).values.tolist()
    info = {"train_start": str(train[dcol].min().date()), "train_end": str(train_end.date()),
            "train_rows": int(len(train)), "eval_start": str(eval_start.date()), "eval_end": str(eval_end.date()),
            "eval_rows": int(len(evaluation)), "train_keys_sha256": sha256_json(keys(train)),
            "eval_keys_sha256": sha256_json(keys(evaluation)), "overlap_rows": 0}
    return Windows(train=train.reset_index(drop=True), evaluation=evaluation.reset_index(drop=True), info=info)


def frozen_phase5_window(root, policy):
    """Exact rows the frozen champion was fitted on: peer_cohort train.csv then validation.csv, in file order.

    Row order matters for bit-exact tree reproduction, which is why this reads the original split files
    instead of filtering features.csv (whose rows are ordered differently).
    """
    base = (Path(root) / policy["dataset"]["features_file"]).parent
    return pd.concat([read_phase5_csv(base / "train.csv"), read_phase5_csv(base / "validation.csv")], ignore_index=True)
