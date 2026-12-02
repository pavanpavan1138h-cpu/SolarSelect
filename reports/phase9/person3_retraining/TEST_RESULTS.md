# Person 3 (retraining and versioning) - test results

Environment: Python 3.13.16, macOS arm64, numpy 2.3.5, pandas 2.3.3, scikit-learn 1.7.2, mlflow 3.18.0, skops 0.16.0, fastapi 0.162.4 (from `requirements-ci.txt`). Run 2026-12-02.

| Run | Command | Result |
|---|---|---|
| New tests | `python -m pytest -q tests/phase9/retraining` | **72 passed**, 0 failed, 0 skipped, 27 s (`junit_person3_retraining.xml`) |
| Full project suite incl. new tests | `python -m pytest -q tests` | **659 passed**, 0 failed, 4 skipped, 81 s (`junit_full_suite.xml`) |
| Baseline before any new file (pristine copy of the archive) | `python -m pytest -q tests` | 587 passed, 0 failed, 4 skipped, 97 s |

659 = 587 existing + 72 new; the same 4 tests skip as in the baseline. No existing test was changed or removed. An earlier full run failed only because the laptop disk filled up (`No space left on device`) and one new-test assertion was too strict (2e-14 float noise); both were fixed and the suite re-run clean.

## Coverage by checklist task (72 new tests)

| File | Tests | What it proves |
|---|---|---|
| `test_policy_and_triggers.py` | 11 | policy validation (auto-promote forbidden), policy hash, thresholds equal the monitoring alert rules, real-data trigger decision reproduces the Phase 5 MAE 0.9050, hard vs soft triggers, cooldown, no ratio on too few labels |
| `test_dataset_and_training.py` | 19 | dataset accepted / each class of defect rejected (missing column, NaN, duplicate, negative target, fractional integer, out-of-contract value, target-derived feature), windows chronological and disjoint, input order irrelevant, updated data changes the windows, DVC lineage, **retraining reproduces the frozen champion tree-for-tree**, determinism, seed sensitivity, feature order |
| `test_evaluation_gate.py` | 14 | metrics equal scikit-learn, persistence baseline reproduces Phase 5 (MAE 1.0875), identical candidate accepted, oracle candidate IMPROVED, biased / regressing / window-leaking / NaN / persistence-level / site-collapsing candidates rejected, bootstrap determinism |
| `test_lifecycle_flow.py` | 28 | bootstrap fidelity, new versions on each retrain without disturbing old ones, metadata/params/metrics/lineage recorded, signature, hash-chained ledger and tamper detection, reproducible retraining, rejected / unevaluated / stale / tampered-report candidates cannot be promoted, promotion + API serving the promoted version with matching predictions, frozen API unchanged and equal to registry v1, rollback (incl. no toggling back, never-served/rejected refused, explicit roll-forward), corrupt pointer fails closed (503, no fallback) and `reconcile` recovers, simulated crash after the ledger write detected and repaired, tampered ledger blocks changes, tampered model bytes refused, registry relocation |

## End-to-end drill (real commands, throwaway registry)
`reports/phase9/person3_retraining/lifecycle_drill_output.txt` (`scripts/run_lifecycle_drill.sh`): bootstrap -> reproduce (identical trees) -> triggers (RETRAIN) -> retrain (v2 validated) -> promote v2 -> API serves v2 -> rollback -> API serves v1 -> corrupt pointer -> reconcile -> API serves v1; final ledger of 6 entries intact and consistent.
