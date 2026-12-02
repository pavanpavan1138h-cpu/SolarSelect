# SolarSelect Formal Model Cards

Review date: 2026-12-02 (Asia/Calcutta). Context: local academic demonstration. Policy owner: Person 4 role; appointed accountable individual and formal sign-off: TBD.

## Verified contract shared by the two frozen models

Both actual estimators expose exactly the ordered 29 feature names below. The lifecycle skops packages declare 24 doubles and five longs, and one double output `target_daily_yield`. Inspect `model_evidence.json` for every discovered MLmodel path and signature; finding other experiment signatures is not approval to serve those experiments. The public Pydantic contract accepts strict finite numeric values and enforces integral calendar indicators before the registry adapter casts these five fields. Identifiers/date/target are excluded as predictive inputs.

| Order | Feature | MLflow type | Unit / upstream availability |
| --- | --- | --- | --- |
| 1 | kWp | double | kWp; Static Metadata |
| 2 | lat | double | Degrees South; Static Metadata |
| 3 | Lon | double | Degrees East; Static Metadata |
| 4 | day_of_year | long | 1-366; Deterministic Calendar |
| 5 | month | long | 1-12; Deterministic Calendar |
| 6 | day_of_week | long | 0-6; Deterministic Calendar |
| 7 | is_weekend | long | Binary (0/1); Deterministic Calendar |
| 8 | sin_doy | double | [-1, 1]; Deterministic Calendar |
| 9 | cos_doy | double | [-1, 1]; Deterministic Calendar |
| 10 | sin_month | double | [-1, 1]; Deterministic Calendar |
| 11 | cos_month | double | [-1, 1]; Deterministic Calendar |
| 12 | solar_declination_deg | double | Degrees; Deterministic Astronomical |
| 13 | solar_noon_elevation_deg | double | Degrees; Deterministic Astronomical |
| 14 | solar_noon_zenith_deg | double | Degrees; Deterministic Astronomical |
| 15 | daylight_hours | double | Hours; Deterministic Astronomical |
| 16 | extraterrestrial_radiation_h0 | double | kWh / m2 / day; Deterministic Astronomical |
| 17 | has_valid_lag1 | long | Binary (0/1); Historical (tau >= 24h) |
| 18 | lag1_daily_yield | double | kWh / kWp / day; Historical (tau >= 24h) |
| 19 | lag2_daily_yield | double | kWh / kWp / day; Historical (tau >= 48h) |
| 20 | lag7_daily_yield | double | kWh / kWp / day; Historical (tau >= 168h) |
| 21 | rolling_mean_7d_yield | double | kWh / kWp / day; Historical (tau >= 24h) |
| 22 | rolling_std_7d_yield | double | kWh / kWp / day; Historical (tau >= 24h) |
| 23 | rolling_mean_14d_yield | double | kWh / kWp / day; Historical (tau >= 24h) |
| 24 | rolling_mean_30d_yield | double | kWh / kWp / day; Historical (tau >= 24h) |
| 25 | lag1_temp_mean | double | °C; Historical (tau >= 24h) |
| 26 | lag1_temp_max | double | °C; Historical (tau >= 24h) |
| 27 | lag1_temp_min | double | °C; Historical (tau >= 24h) |
| 28 | lag1_temp_range | double | °C; Historical (tau >= 24h) |
| 29 | lag1_rh_mean | double | %; Historical (tau >= 24h) |

Output: daily specific yield, **kWh/kWp/day**, not kWh without capacity conversion and not a prediction interval. The system retains negative raw outputs with a warning rather than silently correcting historical predictions. Energy basis remains `UNVERIFIED_ASSUMED_AC`.

## A. Peer Cohort ExtraTrees

Registry name `SolarSelect-Yield-PeerCohort`, original version 1 alias `champion`; lifecycle import v1 alias `production`. These are separate stores/pointers, not interchangeable approvals. The frozen primary is accepted in Phase 5 metadata. The existing bootstrap actor is a technical import label, not independent human deployment approval. The lifecycle v2 remains validated and unpromoted. Appointed model owner/reviewer and deployment approver: TBD (Person 1 model accountability, Person 3 execution).

Intended use: historical Campus 1 site-days with the exact historical feature engineering and real prior yields/weather. Prohibited: new roofs, new geographic climates, individual-site advice from anomaly-contaminated full-cohort models, guaranteed savings, design certification, future weather/lag invention, causal conclusions. Peer cohort excludes Sites 19 and 24 and contains 22 sites. Training combined May 2021–February 2022, 5,328 rows; original held-out March 1–April 23, 2022, 1,128 rows over 53 active dates. Earlier chronological train/validation split is preserved. This final test is historical evaluation evidence, not a fresh unseen dataset for every later candidate comparison.

Actual frozen estimator is direct ExtraTreesRegressor, 100 trees, depth 12, max_features .8, seed 42. No scaler exists inside that artifact. Upstream lag/rolling/weather preparation must already have occurred. Final impurity rankings are calculated from this hash-verified model, not substituted from Phase 4 fits. Correlated lags can distribute importance; high-cardinality/continuous feature bias applies. No SHAP or local causal explanation was computed.

Frozen artifact: `models/phase5/final/peer_cohort/final_extra_trees.joblib`. SHA-256 `39b4a11beb5423dff926e43b4594b7938957183daaa16f16bdea7e5dc54ecfe9`; DVC MD5 `420ea113a69405396faab910e25a04a5`. Held-out source `data/processed/unisolar/peer_cohort/test.csv`, SHA-256 `64a404afcd3ad819cf6d3d69611c87ff3ab5880d2809a33900e00946f7b8b018`.

| Metric | Phase 5 recorded | Measured in this environment |
| --- | --- | --- |
| mae | 0.905 | 0.9049679701742345 |
| rmse | 1.07 | 1.070044738663775 |
| r2 | 0.258 | 0.257957339502925 |
| bias actual minus prediction | -0.1036 | -0.10356736476879869 |

Actual model explanation (top 10; complete ranking in JSON):

| Feature | Value |
| --- | --- |
| rolling_mean_14d_yield | 0.10077296598724889 |
| rolling_mean_30d_yield | 0.10014542680053246 |
| cos_month | 0.08756208586038117 |
| solar_noon_zenith_deg | 0.0839972464772603 |
| daylight_hours | 0.07341037322921905 |
| solar_noon_elevation_deg | 0.06531728219024432 |
| solar_declination_deg | 0.053179367823973894 |
| extraterrestrial_radiation_h0 | 0.05094264383470691 |
| cos_doy | 0.04697081062560762 |
| lag1_rh_mean | 0.03398998920559064 |

## B. Full Cohort ElasticNet

Registry name `SolarSelect-Yield-FullCohort`, original version 1 alias `campus-tracking-conditional`. Phase 5 acceptance is conditional campus-level tracking only. This model is not enabled in the default API. Do not make single-site panel or rooftop recommendations from it. Includes all 24 sites, including unresolved Sites 19 and 24. Training 5,807 pre-test rows; held-out 1,232 rows in the same March–April 2022 window. Actual frozen object is ElasticNet (alpha .05, l1_ratio .9, max_iter 5,000), not a fitted preprocessing Pipeline; no internal scaler was found. Do not invent or prepend a missing scaler. Feature preparation remains upstream. Coefficient magnitudes depend on feature units/correlations and cannot be compared as causal effects or standardized importances.

The final executed notebook's cached cell8 table agrees with the frozen and registered final ElasticNet (MAE1.1160, RMSE1.9462, R².7416, bias-.3274). The separate metadata/CSV and tracking metrics copied from that CSV report different figures. This reporting inconsistency is technically reconciled using genuine existing evidence; no corrective scaler or replacement artifact is needed. Original historical records remain unchanged. Person1 must formally acknowledge the reporting erratum; see full_cohort_reconciliation.json and TECHNICAL_RESOLUTION_REPORT.md.

Frozen artifact: `models/phase5/final/full_cohort/final_elastic_net.joblib`. SHA-256 `93cb7b3b0a486c7e0e1f1fc974dfa9926236cb1b461d1c7321d7e315b9b4f49e`; DVC MD5 `2ea38e4cca315095f76e07d63c4c2064`. Held-out source `data/processed/unisolar/test.csv`, SHA-256 `0e0c208ea9173352b3f8ff32857ce9a38ddbd8d0d73c0c65eb0837375b0a4e25`.

| Metric | Phase 5 recorded | Measured in this environment |
| --- | --- | --- |
| mae | 1.1463 | 1.116020982276195 |
| rmse | 1.9494 | 1.9461600651800934 |
| r2 | 0.7407 | 0.741614056199897 |
| bias actual minus prediction | -0.3144 | -0.3274002544713195 |

Actual model explanation (top 10; complete ranking in JSON):

| Feature | Value |
| --- | --- |
| rolling_mean_30d_yield | 0.8476426862907935 |
| lag1_daily_yield | 0.1242105558901837 |
| rolling_std_7d_yield | 0.09991873863400276 |
| lag1_temp_max | -0.046000317904449396 |
| rolling_mean_14d_yield | 0.04343349532305478 |
| lag1_temp_min | -0.04155787941248826 |
| lag1_rh_mean | -0.026901032617146464 |
| lag1_temp_mean | -0.018742270346100567 |
| day_of_week | 0.01819184010705938 |
| solar_declination_deg | -0.015054107239434148 |

## Generalization, anomalies, uncertainty and human review

All training coordinates resolve to Campus 1 (-37.71828652, 145.0509752). Geographic acceptance is a coarse lineage-bound check, not proof of climate generalization. Temporal history covers one annual sequence; evaluation covers autumn only. Global/aggregate metrics cannot establish site, capacity or demographic fairness. No protected-attribute analysis or calibrated uncertainty intervals exist. Bootstrap candidate comparison intervals describe aggregate relative MAE differences, not individual predictive uncertainty. A high full-cohort R² is inflated by anomaly-driven target variance and is not evidence of rooftop suitability.

Site 19 unusually high normalized yield (reported up to about 40) suggests a metering/normalization problem; the shared feeder explanation remains unverified. Site 24 has a documented capacity mismatch hypothesis. Neither is diagnosed by these models. Source/capacity/meter review is required before reinclusion or causal claims. The per-site and three descriptive capacity buckets below are observational slices with unequal row counts, not protected-group tests or newly approved fairness tolerances.

### peer_cohort capacity slices

| Bucket | Rows | MAE | RMSE | Bias actual-pred |
| --- | --- | --- | --- | --- |
| medium_21.39_to_100 | 973 | 0.903064 | 1.066802 | -0.10435 |
| large_gt_100 | 155 | 0.916921 | 1.090182 | -0.098654 |

Per-site measured evidence:

| Site | kWp | Rows | MAE | Bias actual-pred |
| --- | --- | --- | --- | --- |
| 15 | 94.24 | 51 | 0.844602 | -0.119026 |
| 16 | 30.0 | 44 | 0.520394 | -0.26513 |
| 17 | 45.26 | 53 | 0.980765 | -0.0503 |
| 18 | 167.97 | 53 | 1.082519 | 0.021426 |
| 20 | 77.22 | 53 | 1.093738 | 0.010049 |
| 21 | 39.27 | 51 | 0.985548 | -0.0951 |
| 22 | 72.27 | 52 | 0.933497 | -0.08413 |
| 23 | 58.9 | 52 | 0.932143 | -0.083187 |
| 25 | 384.12 | 51 | 1.043267 | 0.03878 |
| 26 | 38.94 | 52 | 0.904792 | -0.093168 |
| 27 | 539.8 | 51 | 0.618485 | -0.360876 |
| 30 | 42.16 | 50 | 0.946029 | -0.135976 |
| 31 | 76.23 | 53 | 1.033076 | -0.016044 |
| 32 | 35.64 | 51 | 0.791485 | -0.16075 |
| 33 | 87.78 | 49 | 0.917928 | -0.085748 |
| 34 | 21.39 | 49 | 0.924758 | -0.059346 |
| 35 | 29.45 | 52 | 0.969478 | -0.05715 |
| 36 | 49.83 | 51 | 0.965418 | -0.094154 |
| 37 | 51.15 | 53 | 0.876229 | -0.122015 |
| 38 | 56.76 | 53 | 0.962216 | -0.068962 |
| 39 | 47.74 | 52 | 0.698568 | -0.228116 |
| 40 | 84.81 | 52 | 0.813669 | -0.202954 |

### full_cohort capacity slices

| Bucket | Rows | MAE | RMSE | Bias actual-pred |
| --- | --- | --- | --- | --- |
| medium_21.39_to_100 | 1077 | 1.156744 | 2.043147 | -0.349619 |
| large_gt_100 | 155 | 0.833063 | 1.048389 | -0.173013 |

Per-site measured evidence:

| Site | kWp | Rows | MAE | Bias actual-pred |
| --- | --- | --- | --- | --- |
| 15 | 94.24 | 51 | 0.802902 | -0.30062 |
| 16 | 30.0 | 44 | 0.492045 | -0.035328 |
| 17 | 45.26 | 53 | 0.91262 | -0.215949 |
| 18 | 167.97 | 53 | 1.004385 | -0.277587 |
| 19 | 34.32 | 52 | 6.35977 | -3.400945 |
| 20 | 77.22 | 53 | 1.011838 | -0.232434 |
| 21 | 39.27 | 51 | 0.937327 | -0.280396 |
| 22 | 72.27 | 52 | 0.877873 | -0.2601 |
| 23 | 58.9 | 52 | 0.896932 | -0.262173 |
| 24 | 40.26 | 52 | 1.812689 | 0.009174 |
| 25 | 384.12 | 51 | 0.944064 | -0.191174 |
| 26 | 38.94 | 52 | 0.845133 | -0.268935 |
| 27 | 539.8 | 51 | 0.544021 | -0.046176 |
| 30 | 42.16 | 50 | 0.87683 | -0.157535 |
| 31 | 76.23 | 53 | 0.951372 | -0.160629 |
| 32 | 35.64 | 51 | 0.716116 | -0.174407 |
| 33 | 87.78 | 49 | 0.860056 | -0.227858 |
| 34 | 21.39 | 49 | 0.859904 | -0.190072 |
| 35 | 29.45 | 52 | 0.918866 | -0.176638 |
| 36 | 49.83 | 51 | 0.913637 | -0.278424 |
| 37 | 51.15 | 53 | 0.814282 | -0.211818 |
| 38 | 56.76 | 53 | 0.90418 | -0.248583 |
| 39 | 47.74 | 52 | 0.643854 | -0.025075 |
| 40 | 84.81 | 52 | 0.734827 | -0.177334 |

## Model-selection rationale and release limits

The peer primary follows the existing Phase 5 selection: ExtraTrees beats persistence on MAE/RMSE and captures nonlinear relationships with limited hyperparameters. The corrected authorized 50/50 peer blend has slightly lower recorded error (MAE .8767, RMSE 1.0444) and remains a fallback, not an unapproved replacement champion. Full ElasticNet was retained for conditional macro tracking because the original evaluation favored it on the anomalous full cohort; its reconciled historical reporting erratum now requires owner acknowledgement. Do not choose another algorithm merely because of a cross-cohort R² comparison. Peer and full target distributions differ. No new neural model, boosted tree, or algorithm search was evaluated in this task, so no superiority or inferiority claim is justified. Changing selection requires a separate governed development/evaluation decision.

Serving parity: frozen and original registered v1 predictions agree within1e-9 on eight genuine records. Portable archived CSV conversion now reproduces the exact original smoke input hash; unchanged v1 andv2 smoke references pass. The live copied-registry API servesv1 correctly. No smoke/tag rebinding, model replacement or real production promotion occurred. Strict retrained impurity-statistic equality is reported separately from exact inference-tree equality. See verification report. A qualified engineer must review physical/roof/layout assumptions; a financial reviewer must review tariffs, degradation, losses and financial recommendations. Human decisions, threshold approval and appointment records remain TBD.
