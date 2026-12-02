"""Evaluation report and evidence figures generated from the recorded evaluation (no numbers typed by hand)."""
import json
from pathlib import Path

SURFACE, INK, MUTED = "#fcfcfb", "#0b0b0b", "#52514e"
CHAMPION, CANDIDATE, BASELINE = "#2a78d6", "#eb6834", "#898780"   # categorical slots 1, 2 + neutral baseline


def _fmt(x, d=4):
    return f"{x:.{d}f}" if isinstance(x, float) else str(x)


def render_markdown(report, version, tags):
    c, h, b = (report[k]["metrics"] for k in ("candidate", "champion", "persistence_baseline"))
    w, bo = report["windows"], report["bootstrap"]
    L = [f"# Evaluation report: candidate v{version} vs production v{report['champion']['version']}", "",
         f"**Verdict: {report['verdict']}** ({report['improvement']}). Units: kWh/kWp/day. Bias = mean(actual - predicted).", "",
         "## Data and windows",
         f"- Candidate training: {w['train_start']} to {w['train_end']} ({w['train_rows']} site-days)",
         f"- Champion training ended {report['champion']['train_end']} ({report['champion']['train_rows']} site-days)",
         f"- Evaluation (unseen by both): {w['eval_start']} to {w['eval_end']} ({w['eval_rows']} site-days, {bo['dates']} dates)",
         f"- Dataset SHA-256 `{tags.get('dataset_sha256','')[:16]}...`, DVC MD5 `{tags.get('dataset_dvc_md5','')}`, policy `{tags.get('policy_sha256','')[:12]}...`, code commit `{tags.get('git_commit','')[:12]}`",
         "", "## Metrics on the evaluation window", "",
         "| Model | MAE | RMSE | R2 | Bias | MAE % of mean |", "|---|---|---|---|---|---|"]
    for name, m in (("Candidate v" + str(version), c), ("Champion v" + str(report["champion"]["version"]), h),
                    ("Persistence (lag 1)", b)):
        L.append(f"| {name} | {m['mae']:.4f} | {m['rmse']:.4f} | {m['r2']:.4f} | {m['bias_actual_minus_pred']:+.4f} | {m['mae_pct_of_mean']:.2f} |")
    r = report["relative_change_vs_champion_pct"]
    L += ["", f"Relative change vs champion: MAE {r['mae']:+.2f}%, RMSE {r['rmse']:+.2f}%, R2 {r['r2_abs_diff']:+.4f} (absolute).",
          f"Paired date-block bootstrap, 95% interval of the relative MAE change: [{bo['relative_mae_diff_pct_lo']:+.1f}%, {bo['relative_mae_diff_pct_hi']:+.1f}%] "
          f"({bo['iterations']} resamples of {bo['dates']} dates).", "",
          "## Acceptance checks", "", "| Check | Result | Observed | Threshold |", "|---|---|---|---|"]
    for ch in report["checks"]:
        L.append(f"| {ch['check']} | {'PASS' if ch['passed'] else 'FAIL'} | {json.dumps(ch['observed'])} | {ch['threshold']} |")
    L += ["", "## Reading this result",
          "- The gate protects against regression; it does not claim superiority. With a short window the daily model-vs-model error "
          "difference is noisy, so an interval that spans zero means the two models are statistically indistinguishable.",
          "- Thresholds are provisional engineering defaults (`configs/retraining_policy.json`), pending project-owner confirmation.",
          "", "## Trigger context", f"Decision: {report['trigger']['decision']} ({report['trigger']['reason']}) as of {report['trigger']['as_of']}."]
    for t in report["trigger"]["hard_triggers"] + report["trigger"]["soft_triggers"]:
        L.append(f"- {t['trigger']}: {t['detail']}")
    return "\n".join(L) + "\n"


def _figures(report, version, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    c, h, b = (report[k]["metrics"] for k in ("candidate", "champion", "persistence_baseline"))
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": MUTED, "xtick.color": MUTED,
                         "ytick.color": MUTED, "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "text.color": INK})
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
    for ax, key, title in zip(axes, ("mae", "rmse"), ("MAE (lower is better)", "RMSE (lower is better)")):
        vals = [h[key], c[key], b[key]]
        bars = ax.bar(["Champion\nv" + str(report["champion"]["version"]), "Candidate\nv" + str(version), "Persistence"],
                      vals, color=[CHAMPION, CANDIDATE, BASELINE], width=0.55)
        for bar, v in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, v, f"{v:.3f}", ha="center", va="bottom", fontsize=9)
        ax.set_title(title, loc="left", fontsize=10, color=INK)
        ax.set_ylabel("kWh/kWp/day")
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_ylim(0, max(vals) * 1.18)
    fig.suptitle(f"Evaluation window {report['windows']['eval_start']} to {report['windows']['eval_end']} (unseen by both models)", x=0.01, ha="left", fontsize=10, color=MUTED)
    fig.tight_layout()
    fig.savefig(out / f"metrics_v{version}.png", dpi=150)
    plt.close(fig)

    sites = sorted(report["by_site"], key=lambda s: s["relative_diff_pct"])
    fig, ax = plt.subplots(figsize=(7, 4.6))
    ax.barh([f"Site {s['site']}" for s in sites], [s["relative_diff_pct"] for s in sites],
            color=[BASELINE if s["relative_diff_pct"] > 0 else CANDIDATE for s in sites], height=0.65)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_xlabel("Candidate MAE vs champion MAE (%): left of zero = candidate better")
    ax.set_title("Per-site change (guard: no more than 3 sites worse by >30%)", loc="left", fontsize=10, color=INK)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out / f"per_site_v{version}.png", dpi=150)
    plt.close(fig)


def write_reports(registry, version, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    info = registry.version_info(version)
    report = registry._load_evaluation(version, info)
    (out / f"evaluation_v{version}.json").write_text(json.dumps(report, indent=1, sort_keys=True, default=str))
    (out / f"EVALUATION_REPORT_v{version}.md").write_text(render_markdown(report, version, info["tags"]))
    _figures(report, version, out)
    return {"written": sorted(p.name for p in out.glob(f"*v{version}*"))}
