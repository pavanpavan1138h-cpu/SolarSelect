"""Load and validate configs/retraining_policy.json."""
import hashlib
import json
from pathlib import Path

POLICY_RELATIVE = "configs/retraining_policy.json"

_REQUIRED = {
    "model": ["registered_name", "cohort", "target", "units", "trusted_skops_types"],
    "dataset": ["features_file", "feature_dictionary", "date_column", "site_column", "target_column", "min_train_rows"],
    "training": ["seed", "hyperparameters"],
    "triggers": ["performance_mae_ratio", "performance_min_labelled_rows", "drift_max_psi", "drift_min_rows",
                 "min_new_labelled_rows", "max_model_age_days", "soft_triggers_required", "cooldown_days"],
    "evaluation": ["holdout_days", "min_eval_rows", "bootstrap_iterations", "bootstrap_seed", "min_site_rows"],
    "acceptance": ["max_mae_regression_pct", "max_rmse_regression_pct", "max_r2_drop", "max_abs_bias",
                   "reject_if_significantly_worse", "max_site_mae_regression_pct", "max_sites_regressed",
                   "must_beat_persistence", "improvement_threshold_pct"],
    "promotion": ["required_evaluation_verdict", "require_named_approver", "auto_promote",
                  "serving_smoke_rows", "serving_parity_atol"],
}


class PolicyError(ValueError):
    pass


def load_policy(root, path=None):
    """Return (policy dict, sha256 of the file bytes). Raises PolicyError on any gap."""
    p = Path(path) if path else Path(root) / POLICY_RELATIVE
    raw = p.read_bytes()
    policy = json.loads(raw)
    for section, keys in _REQUIRED.items():
        if section not in policy:
            raise PolicyError(f"policy section missing: {section}")
        missing = [k for k in keys if k not in policy[section]]
        if missing:
            raise PolicyError(f"policy keys missing in {section}: {missing}")
    t, a, e = policy["triggers"], policy["acceptance"], policy["evaluation"]
    if t["performance_mae_ratio"] <= 1 or t["drift_max_psi"] <= 0:
        raise PolicyError("trigger thresholds must be positive and the MAE ratio must exceed 1")
    if t["soft_triggers_required"] < 1:
        raise PolicyError("soft_triggers_required must be >= 1")
    if e["holdout_days"] < 1 or e["min_eval_rows"] < 1 or e["bootstrap_iterations"] < 100:
        raise PolicyError("evaluation window/bootstrap settings out of range")
    if min(a["max_mae_regression_pct"], a["max_rmse_regression_pct"], a["max_r2_drop"], a["max_abs_bias"]) < 0:
        raise PolicyError("acceptance tolerances must be non-negative")
    if policy["promotion"]["auto_promote"] is not False:
        raise PolicyError("auto_promote must stay false: promotion requires a named human approver")
    return policy, hashlib.sha256(raw).hexdigest()
