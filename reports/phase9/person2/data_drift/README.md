# Person 2 Data Drift — completion evidence

Status: **COMPLETE for the defined manual/offline workflow**, verified 1 December 2026. Production observations were unavailable. **GOSL is undefined and has not been claimed passed.**

## Project and data provenance

The authoritative input was `SolarSelect 6.zip` in the parent workspace, matching the latest SolarSelect archive in Downloads. Its SHA-256 remains `68d560d437c0bad781b829b136daeed3e041117bb79748316245bcc4ae022113`. The archive contained substantial uncommitted integrated work; the supplied Git status was recorded in `baseline_git_status.txt`. Changes were compared against ZIP contents, rather than attributing everyone else's Git changes to this task.

The frozen estimator, final metadata, HTTP fields and approved champion signature agree on **29 ordered inputs: 24 double and 5 long**. Existing frozen and actual MLflow champion regression tests pass. The primary estimator consumes the prepared numeric matrix; drift evaluation does not transform inference or refit preprocessing. Historical CSVs already contain the project's lag/rolling features and training-imputed values, documented in `data/processed/unisolar/peer_cohort/preprocessing_metadata.json` and the feature dictionary.

The final primary model was fitted on **5,328 combined pretest rows**, so the new evaluator uses actual `train.csv` (4,383) plus `validation.csv` (945), covering 2021-05-01 through 2022-02-28. It does not reconstruct reference observations from quantiles. The older `monitoring/drift.py` PSI interface and its existing 4,383-row summary remain intact for their callers; the new dashboard uses `monitoring/data_drift.py`.

The default current source is genuine **offline** `data/processed/unisolar/peer_cohort/test.csv`: 1,128 historical rows, 2022-03-01 through 2022-04-23. Validation is also selectable, explicitly noting its overlap with the reference. Calibration options are labelled synthetic tests: a reference resample, a +15°C temperature shift, and missing temperature/fractional month inputs. The manual bounded API window is labelled **unverified**, because replay/test requests cannot establish production provenance. It was empty during the insufficiency check. File hashes, source definitions and calibration details are in [evidence.json](evidence.json).

## Method and decision policy

For each input, compute `D = max_x |F_reference(x) - F_current(x)|`, the two-sample ECDF/KS distance. For binary inputs this is the absolute change in event proportion; integer inputs retain their exact values, and point masses/constants are supported. SciPy supplies only the statistic: its continuous-distribution KS p-value is deliberately not used for tied/discrete data ([SciPy documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ks_2samp.html)).

With `m = 29`, family alpha `0.05`, and valid counts `nr`, `nc`, drift requires:

```text
D > max(0.10, sqrt(log(4*m/0.05)/(2*nr)) + sqrt(log(4*m/0.05)/(2*nc)))
```

The statistical threshold follows the Dvoretzky–Kiefer–Wolfowitz bound for each empirical CDF and a union bound over the two samples and 29 features. The report includes the corresponding conservative p-value upper bound. DKW's independence assumptions are material: historical site-days share weather, seasonality and lag history. Thus nominal family error control is not a production significance guarantee; the independent resampling checks below characterize this offline workflow. See the [primary discussion of the empirical-distribution inequality](https://luc.devroye.org/devroye-uniformempirical.pdf).

The practical floor `D > 0.10` means a change exceeding ten percentage points in cumulative probability somewhere in the distribution. This is an interpretable manual monitoring policy, not an accuracy or physical-unit tolerance. It was fixed before calibration; thresholds were not adjusted to force passing results. Constant features can be sensitive to tiny numerical changes in their support. Thresholds should be reviewed against genuine operational data before production use.

Minimum size is **100 valid observations per feature in each dataset**, retaining the existing monitor's minimum. Small windows have explicitly larger decision thresholds: with 5,328 reference rows and 100 current rows, approximately 0.224 is required. With 1,000 current rows, the 0.10 practical floor dominates.

No values are imputed, clipped or silently coerced from strings. NaN/None are missing; infinity, booleans, strings, complex values, fractional integer fields, contract-bound violations, calendar inconsistencies and values outside the estimator's finite float32 representable range are invalid. Counts/rates and valid sample sizes are reported separately. Valid values outside the fitted support remain observable drift, including explicit tail bins. Reordered columns are accepted by name and results follow the authoritative order. Missing, unexpected or duplicate feature columns are reported as invalid. Known dataset identifiers/targets are projected out only by the approved source loader, never treated as model inputs.

Status priority is **INVALID_DATA → INSUFFICIENT_DATA → DRIFTED → STABLE**. Any missing/invalid value makes that feature invalid; fewer than 100 valid values makes a clean feature insufficient. One eligible feature over both thresholds is enough for drift. Quality problems take priority in the overall status, while detected feature shifts remain counted. Missing or insufficient data never produces a stable conclusion. Histogram bars compare fractions of valid observations in common reference-quantile bins, with explicit tails; raw rows are not returned.

## Ordered monitored features

Types/units follow the approved signature and project feature dictionary; no new feature engineering was introduced.

| Order | Feature | Type | Unit |
|---:|---|---|---|
| 1 | kWp | double | kWp |
| 2 | lat | double | degrees, signed latitude |
| 3 | Lon | double | degrees east |
| 4 | day_of_year | long | 1–366 |
| 5 | month | long | 1–12 |
| 6 | day_of_week | long | 0–6, Monday=0 |
| 7 | is_weekend | long | binary |
| 8 | sin_doy | double | dimensionless |
| 9 | cos_doy | double | dimensionless |
| 10 | sin_month | double | dimensionless |
| 11 | cos_month | double | dimensionless |
| 12 | solar_declination_deg | double | degrees |
| 13 | solar_noon_elevation_deg | double | degrees |
| 14 | solar_noon_zenith_deg | double | degrees |
| 15 | daylight_hours | double | hours |
| 16 | extraterrestrial_radiation_h0 | double | kWh/m²/day |
| 17 | has_valid_lag1 | long | binary |
| 18 | lag1_daily_yield | double | kWh/kWp/day |
| 19 | lag2_daily_yield | double | kWh/kWp/day |
| 20 | lag7_daily_yield | double | kWh/kWp/day |
| 21 | rolling_mean_7d_yield | double | kWh/kWp/day |
| 22 | rolling_std_7d_yield | double | kWh/kWp/day |
| 23 | rolling_mean_14d_yield | double | kWh/kWp/day |
| 24 | rolling_mean_30d_yield | double | kWh/kWp/day |
| 25 | lag1_temp_mean | double | °C |
| 26 | lag1_temp_max | double | °C |
| 27 | lag1_temp_min | double | °C |
| 28 | lag1_temp_range | double | °C |
| 29 | lag1_rh_mean | double | % |

## Execution and dashboard

From the extracted `SolarSelect` directory, with the existing dependencies installed:

```powershell
.\.venv\Scripts\python.exe -m monitoring.scripts.evaluate_data_drift --source heldout
.\.venv\Scripts\python.exe -m monitoring.scripts.evaluate_data_drift --source calibration_shifted
.\.venv\Scripts\python.exe -m uvicorn app.backend.main:app --host 127.0.0.1 --port 18000
```

In another shell:

```powershell
$env:SOLARSELECT_API_URL='http://127.0.0.1:18000'
$env:SOLARSELECT_PROMETHEUS_URL='http://127.0.0.1:9090'
$env:SOLARSELECT_PROMETHEUS_BROWSER_URL='http://127.0.0.1:9090'
$env:SOLARSELECT_GRAFANA_URL='http://127.0.0.1:3000'
$env:SOLARSELECT_GRAFANA_BROWSER_URL='http://127.0.0.1:3000'
.\.venv\Scripts\python.exe -m streamlit run app/frontend/main.py --server.address=127.0.0.1 --server.port=18501 --server.headless=true
```

Open **Model & MLOps Centre → Data Drift**, select the labelled source, then **Evaluate data drift**. Select a feature to compare its distributions; expand methodology/provenance or download the aggregate report. The displayed evaluated-source label remains attached to its result even if a different next source is selected.

The reusable `evaluate(reference, current)` function also accepts operator-approved feature-only DataFrames for other offline analysis. The UI/API intentionally allow only existing approved sources and labelled test cases; they accept no arbitrary filesystem paths or raw uploaded rows. Access uses the existing project's local workflow; no new authentication service was added.

Manual endpoints are `GET /api/v1/monitoring/drift/sources`, `POST /api/v1/monitoring/drift/evaluate` with `{"source":"heldout"}`, and `GET /api/v1/monitoring/drift`. They are excluded from the published OpenAPI schema to preserve the existing serving contract. Evaluation runs separately from inference, allows one evaluation per app at a time, retains the last completed report on failure, increments a failure counter, and releases its lock for recovery.

## Monitoring and actual browser checks

Five metric families are exported on the existing `/metrics`: `solarselect_data_drift_status` (four bounded one-hot labels), `solarselect_data_drift_drifted_features`, `solarselect_data_drift_valid_observations` (minimum per-feature valid count), `solarselect_data_drift_last_evaluation_timestamp_seconds`, and `solarselect_data_drift_evaluation_failures_total`. Status/count/time gauges are absent before evaluation and reset on restart. A completed invalid/insufficient assessment updates the evaluation timestamp and its explicit status; it is not evidence of clean data. Exceptions retain the previous report and timestamp. No raw values, feature names, user IDs or coordinates are metric labels.

One **Manual Data Drift Evaluation** panel was appended to the existing Grafana dashboard; all 18 original panels and four original sections remain. Instant queries prevent historical statuses being presented as current. Existing alert rules remain intact; no new automatic drift alert, schedule, retraining or notification delivery is claimed. This manual-gauge integration supplements older monitoring documentation that described drift as offline-only Python PSI.

Docker was unavailable. Portable copies of the same pinned Prometheus 2.55.1 and Grafana 11.3.0 ran locally using copies of the existing provisioning configuration, with local paths/targets adapted in ignored `.person2-local/drift-runtime/`. Both services are bound to loopback; the isolated Grafana has anonymous Viewer access for this local check. Compose/container execution was not verified.

Installed **Google Chrome** was operated through native computer-use because its browser connector was unavailable. Actual interactions verified all six existing pages, held-out analysis, stable/shifted scenarios, a selected temperature distribution plot, empty-window warnings, invalid/missing input warnings, Prometheus metric values, and the Grafana instant-status panel. Screenshots are actual captures of different labelled scenarios:

- [Held-out result](dashboard_heldout.png), [stable test](dashboard_stable.png), [shifted distribution](dashboard_shifted_distribution.png).
- [Insufficient data](dashboard_insufficient.png), [invalid/missing inputs](dashboard_invalid.png).
- [Prometheus metrics](prometheus_metrics.png), [Grafana panel](grafana_drift.png).

Live API queries through **both Prometheus and Grafana's datasource proxy** subsequently agreed with the final held-out result: `DRIFTED=1`, 23 drifted features, 1,128 valid observations. Exact responses are in `evidence.json`; exposition is in `metrics.prom`. Different screenshot timestamps explain their different scenario values.

## Validation results and limits

| Check | Observed result |
|---|---|
| Original integrated ZIP baseline | 531 passed, 4 skipped |
| Final entire repository suite | **581 passed, 0 failed, 0 errors, 4 skipped** |
| New drift acceptance tests | 49 passed in final suite |
| Frozen/actual MLflow champion inference | Existing parity, signature, integrity and OpenAPI tests passed |
| Stable disjoint samples | **0/20** trials flagged; 3,000 reference and 2,328 disjoint current rows per seed |
| Single temperature shifts of 0.1 reference SD | 12/20 detected; small-shift sensitivity varies with tied empirical distributions |
| Shifts of 0.5, 1 and 2 reference SD | **20/20 detected at each magnitude** |
| Genuine held-out seasonal comparison | **DRIFTED; 23/29 inputs**, not an accuracy verdict |
| Missing/invalid/empty/small/constant/extreme inputs | Acceptance tests passed; no false stable status |
| Visualization, metrics, failure recovery | Acceptance tests and actual UI checks passed |
| Native promtool | Existing 8 rules, local scrape configuration, and alert unit tests passed |
| ZIP/protected file audit | ZIP unchanged; all **142 original model/data/registry files checked unchanged** |

Run the final suite with:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp=reports/phase9/person2/data_drift/tmp_check
```

`verified_tests.log` / `verified_tests.xml` contain the final complete result. The four skips require Docker (three promtool wrapper checks plus an image build/run check); the three monitoring checks were also executed successfully with native promtool. The canonical requirements still specify Python 3.13.9; this machine's available bundled runtime was Python 3.12.14. Numerical/model packages and API versions were matched to project pins; no requirement pins were changed.

Earlier failures are retained and summarized in `evidence.json`: sandbox socket restrictions and default temp-folder permissions; duplicate-column handling; parallel tree summation roundoff addressed with a 1e-12 tolerance (stricter than the existing 1e-8 parity contract); unintended OpenAPI additions; a Streamlit AppTest filename interaction; and Windows JSON re-encoding. These were resolved before the final passing suite. Browser verification also found and fixed Grafana's historical-status display. No known introduced regression remains.

Remaining limitations: no saved production observations; manual evaluation only; in-memory window/reports/metrics reset per process; correlated site-days limit statistical interpretation; no accuracy/concept-drift conclusion without outcome-label evaluation; no Docker image build or canonical Python 3.13 run on this machine; **GOSL undefined**. No model retraining, DVC dataset changes, registry replacements, commit, push, merge or deployment occurred.

## Completion checklist

- [x] Latest integrated ZIP inspected and preserved; existing implementation/baseline identified.
- [x] Genuine approved fit reference and clearly labelled offline/test sources used.
- [x] All 29 inputs monitored with types/order, quality counts, scores, thresholds and distribution plots.
- [x] Stable/disjoint and controlled shift calibration executed; quality/insufficiency handled safely.
- [x] Existing dashboard integration and actual Chrome interactions verified.
- [x] Existing Prometheus/Grafana integration verified with real values.
- [x] Entire regression suite passed; frozen and MLflow serving preserved.
- [x] Concise evidence, actual screenshots and exact change manifest saved here.
- [ ] GOSL acceptance: cannot assess because no definition was supplied.

Exact task changes are listed in [changed_files.txt](changed_files.txt), relative to the extracted project. Ignored runtime dependencies, service state and test temporary directories are not source changes. The running dashboard is [localhost:18501](http://127.0.0.1:18501), API [localhost:18000/docs](http://127.0.0.1:18000/docs), Prometheus [localhost:9090](http://127.0.0.1:9090), and Grafana [SolarSelect dashboard](http://127.0.0.1:3000/d/solarselect-mon/solarselect-monitoring).
