"""Candidate-versus-champion evaluation and the acceptance gate.

Metric conventions follow Phase 5: errors are in kWh/kWp/day and bias is
mean(actual - predicted). The persistence baseline is the lag-1 daily yield.
"""
import numpy as np
import pandas as pd

BASELINE_COLUMN = "lag1_daily_yield"


def regression_metrics(y_true, y_pred):
    y, p = np.asarray(y_true, float), np.asarray(y_pred, float)
    err = y - p
    ss_tot = float(((y - y.mean()) ** 2).sum())
    return {"n": int(len(y)), "mae": float(np.abs(err).mean()), "rmse": float(np.sqrt((err ** 2).mean())),
            "r2": float(1 - (err ** 2).sum() / ss_tot) if ss_tot > 0 else float("nan"),
            "bias_actual_minus_pred": float(err.mean()), "target_mean": float(y.mean()),
            "mae_pct_of_mean": float(np.abs(err).mean() / y.mean() * 100) if y.mean() else float("nan")}


def paired_date_bootstrap(dates, abs_err_candidate, abs_err_champion, iterations, seed):
    """95% interval for (MAE_candidate - MAE_champion) / MAE_champion, resampling whole dates.

    Site-days on the same date share weather, so dates (not rows) are the exchangeable unit.
    """
    codes, uniques = pd.factorize(pd.Series(dates))
    n_dates = len(uniques)
    sum_c = np.bincount(codes, weights=abs_err_candidate, minlength=n_dates)
    sum_h = np.bincount(codes, weights=abs_err_champion, minlength=n_dates)
    cnt = np.bincount(codes, minlength=n_dates).astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_dates, size=(iterations, n_dates))
    rel = (sum_c[idx].sum(1) / cnt[idx].sum(1)) / (sum_h[idx].sum(1) / cnt[idx].sum(1)) - 1.0
    lo, hi = np.percentile(rel, [2.5, 97.5])
    return {"relative_mae_diff_pct_lo": float(lo * 100), "relative_mae_diff_pct_hi": float(hi * 100),
            "dates": int(n_dates), "iterations": int(iterations)}


def site_breakdown(frame, site_col, y, p_candidate, p_champion, min_rows):
    rows = []
    for site, g in frame.groupby(site_col):
        if len(g) < min_rows:
            continue
        ix = g.index.to_numpy()
        c, h = np.abs(y[ix] - p_candidate[ix]).mean(), np.abs(y[ix] - p_champion[ix]).mean()
        rows.append({"site": int(site), "n": int(len(g)), "mae_candidate": float(c), "mae_champion": float(h),
                     "relative_diff_pct": float((c / h - 1) * 100) if h > 0 else 0.0})
    return rows


def monthly_breakdown(frame, date_col, y, p_candidate, p_champion):
    out = []
    month = frame[date_col].dt.strftime("%Y-%m").to_numpy()
    for m in sorted(set(month)):
        ix = np.where(month == m)[0]
        out.append({"month": m, "n": int(len(ix)), "mae_candidate": float(np.abs(y[ix] - p_candidate[ix]).mean()),
                    "mae_champion": float(np.abs(y[ix] - p_champion[ix]).mean())})
    return out


def evaluate(candidate, champion, eval_frame, feature_names, policy, *, windows, candidate_meta, champion_meta):
    """Score both models on the same unseen window and apply the acceptance policy.

    Returns a JSON-serialisable record. ``verdict`` is ACCEPT only if every hard check passes.
    """
    ds, a, ev = policy["dataset"], policy["acceptance"], policy["evaluation"]
    X, y = eval_frame[feature_names], eval_frame[ds["target_column"]].to_numpy(float)
    p_cand = np.asarray(candidate.predict(X), float).reshape(-1)
    p_champ = np.asarray(champion.predict(X), float).reshape(-1)
    p_base = eval_frame[BASELINE_COLUMN].to_numpy(float)
    finite = bool(np.isfinite(p_cand).all() and np.isfinite(p_champ).all() and p_cand.shape == y.shape)
    m_c, m_h, m_b = (regression_metrics(y, p) for p in (p_cand, p_champ, p_base))

    err_c, err_h = np.abs(y - p_cand), np.abs(y - p_champ)
    boot = paired_date_bootstrap(eval_frame[ds["date_column"]].to_numpy(), err_c, err_h,
                                 ev["bootstrap_iterations"], ev["bootstrap_seed"])
    sites = site_breakdown(eval_frame, ds["site_column"], y, p_cand, p_champ, ev["min_site_rows"])
    regressed = [s for s in sites if s["relative_diff_pct"] > a["max_site_mae_regression_pct"]]

    def pct(new, old):
        return (new / old - 1) * 100 if old else 0.0

    mae_reg, rmse_reg = pct(m_c["mae"], m_h["mae"]), pct(m_c["rmse"], m_h["rmse"])
    checks = [
        ("candidate_trained_before_evaluation_window", candidate_meta["train_end"] < windows["eval_start"],
         candidate_meta["train_end"], f"< {windows['eval_start']}", "No evaluation row may be a training row."),
        ("champion_trained_before_evaluation_window", champion_meta["train_end"] < windows["eval_start"],
         champion_meta["train_end"], f"< {windows['eval_start']}", "Comparison is unbiased only if neither model saw the window."),
        ("minimum_evaluation_rows", m_c["n"] >= ev["min_eval_rows"], m_c["n"], f">= {ev['min_eval_rows']}", "Policy minimum."),
        ("finite_predictions", finite, finite, True, "API contract: one finite value per row."),
        ("mae_non_regression", mae_reg <= a["max_mae_regression_pct"], round(mae_reg, 3),
         f"<= +{a['max_mae_regression_pct']}%", "Relative MAE change vs champion."),
        ("rmse_non_regression", rmse_reg <= a["max_rmse_regression_pct"], round(rmse_reg, 3),
         f"<= +{a['max_rmse_regression_pct']}%", "Relative RMSE change vs champion."),
        ("r2_non_regression", m_c["r2"] >= m_h["r2"] - a["max_r2_drop"], round(m_c["r2"] - m_h["r2"], 4),
         f">= -{a['max_r2_drop']}", "R2 change vs champion."),
        ("no_significant_regression", (not a["reject_if_significantly_worse"]) or boot["relative_mae_diff_pct_lo"] <= 0,
         {"ci95_relative_mae_change_pct": [round(boot["relative_mae_diff_pct_lo"], 2), round(boot["relative_mae_diff_pct_hi"], 2)]},
         "95% interval must not lie wholly above 0",
         "Paired date-block bootstrap: rejects a candidate only when it is demonstrably worse than the champion."),
        ("absolute_bias_bound", abs(m_c["bias_actual_minus_pred"]) <= a["max_abs_bias"],
         round(abs(m_c["bias_actual_minus_pred"]), 4), f"<= {a['max_abs_bias']}", "kWh/kWp/day."),
        ("site_level_regression_guard", len(regressed) <= a["max_sites_regressed"], len(regressed),
         f"<= {a['max_sites_regressed']} sites worse by >{a['max_site_mae_regression_pct']}%",
         "Avoids a candidate that is fine on average but collapses on individual sites."),
    ]
    if a["must_beat_persistence"]:
        checks.append(("beats_persistence", m_c["mae"] < m_b["mae"] and m_c["rmse"] < m_b["rmse"],
                       {"candidate_mae": round(m_c["mae"], 4), "persistence_mae": round(m_b["mae"], 4)},
                       "MAE and RMSE below lag-1 persistence", "Minimum bar for a forecasting model."))
    results = [{"check": n, "passed": bool(ok), "observed": obs, "threshold": thr, "basis": basis}
               for n, ok, obs, thr, basis in checks]
    accepted = all(r["passed"] for r in results)
    improved = accepted and mae_reg <= -a["improvement_threshold_pct"] and boot["relative_mae_diff_pct_hi"] < 0   # significant gain
    return {
        "verdict": "ACCEPT" if accepted else "REJECT",
        "improvement": "IMPROVED" if improved else ("NON_INFERIOR" if accepted else "NOT_ACCEPTED"),
        "failed_checks": [r["check"] for r in results if not r["passed"]],
        "checks": results,
        "windows": windows,
        "candidate": {**candidate_meta, "metrics": m_c},
        "champion": {**champion_meta, "metrics": m_h},
        "persistence_baseline": {"definition": f"{BASELINE_COLUMN} used as the forecast", "metrics": m_b},
        "relative_change_vs_champion_pct": {"mae": mae_reg, "rmse": rmse_reg, "r2_abs_diff": m_c["r2"] - m_h["r2"]},
        "bootstrap": boot,
        "sites_evaluated": len(sites), "sites_regressed": regressed,
        "by_month": monthly_breakdown(eval_frame, ds["date_column"], y, p_cand, p_champ),
        "by_site": sites,
    }
