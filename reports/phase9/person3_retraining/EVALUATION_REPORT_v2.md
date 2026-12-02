# Evaluation report: candidate v2 vs production v1

**Verdict: ACCEPT** (NON_INFERIOR). Units: kWh/kWp/day. Bias = mean(actual - predicted).

## Data and windows
- Candidate training: 2021-05-01 to 2022-04-02 (6003 site-days)
- Champion training ended 2022-02-28 (5328 site-days)
- Evaluation (unseen by both): 2022-04-03 to 2022-04-23 (453 site-days, 21 dates)
- Dataset SHA-256 `40b0367fc531fcfe...`, DVC MD5 `8869a1969ca3b4f163aaf57093ddbd60`, policy `c85b762afe8f...`, code commit `b5fd39b7c937`

## Metrics on the evaluation window

| Model | MAE | RMSE | R2 | Bias | MAE % of mean |
|---|---|---|---|---|---|
| Candidate v2 | 0.8643 | 1.0201 | 0.1102 | +0.1010 | 36.06 |
| Champion v1 | 0.8834 | 1.0660 | 0.0283 | -0.2710 | 36.86 |
| Persistence (lag 1) | 0.9135 | 1.1885 | -0.2077 | +0.0968 | 38.11 |

Relative change vs champion: MAE -2.17%, RMSE -4.31%, R2 +0.0819 (absolute).
Paired date-block bootstrap, 95% interval of the relative MAE change: [-22.1%, +22.7%] (2000 resamples of 21 dates).

## Acceptance checks

| Check | Result | Observed | Threshold |
|---|---|---|---|
| candidate_trained_before_evaluation_window | PASS | "2022-04-02" | < 2022-04-03 |
| champion_trained_before_evaluation_window | PASS | "2022-02-28" | < 2022-04-03 |
| minimum_evaluation_rows | PASS | 453 | >= 300 |
| finite_predictions | PASS | true | True |
| mae_non_regression | PASS | -2.169 | <= +2.0% |
| rmse_non_regression | PASS | -4.307 | <= +2.0% |
| r2_non_regression | PASS | 0.0819 | >= -0.02 |
| no_significant_regression | PASS | {"ci95_relative_mae_change_pct": [-22.14, 22.75]} | 95% interval must not lie wholly above 0 |
| absolute_bias_bound | PASS | 0.101 | <= 0.3 |
| site_level_regression_guard | PASS | 0 | <= 3 sites worse by >30.0% |
| beats_persistence | PASS | {"candidate_mae": 0.8643, "persistence_mae": 0.9135} | MAE and RMSE below lag-1 persistence |

## Reading this result
- The gate protects against regression; it does not claim superiority. With a short window the daily model-vs-model error difference is noisy, so an interval that spans zero means the two models are statistically indistinguishable.
- Thresholds are provisional engineering defaults (`configs/retraining_policy.json`), pending project-owner confirmation.

## Trigger context
Decision: RETRAIN (soft triggers corroborate) as of 2022-04-23.
- new_labelled_data: 1128 labelled site-days since 2022-02-28
- feature_drift: max PSI 3.340 on lag1_temp_mean
