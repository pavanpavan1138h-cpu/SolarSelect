# SolarSelect — Person 4 Governance & Responsible AI

## Current verified workspace — FINAL_MLOPs_NITH, 2026-12-02

Published verification evidence is available in [reports/phase9/person4_governance/final_nith](reports/phase9/person4_governance/final_nith). These are unchanged copies of the fresh local test results, recovery/preservation checks, HTTP/monitoring responses and genuine monitoring capture. Private environments, audit state and temporary registries stay local. Earlier statements about no Git commits/pushes describe the verification stage, before the user's subsequent explicit publication request.

Use `C:\Users\nithe\SOLAR-MLOPS-3 FINAL\FINAL_MLOPs_NITH`. This is the direct extraction of `SolarSelect_Complete_Working_Project_2026-12-02_141251.zip`, with its wrapper renamed as requested. Previous workspace source files match the packaged versions; the archive omitted `dvc.lock`. That exact file was recovered from the previous workspace after its recorded hashes matched all 18 packaged DVC output files. No dataset, approved model or production registry was replaced.

Fresh isolated Python 3.13.9 verification: **710 passed, 0 failed, 4 Docker-dependent skips**, including 51 governance cases and 129 API-selected cases. The 47 affected retraining checks also passed independently. All 435 packaged protected dataset/model/registry files remain SHA-identical, and the original ZIP is unchanged. Native Prometheus checked all 11 rules and passed their rule scenarios. All six pages were checked in Chrome; historical prediction and placement were executed. Stable/shifted simulated drift was correctly classified. Live eight-row prediction parity passed across all three API providers.

Running local services from this workspace:

- Streamlit: <http://127.0.0.1:19501>.
- Frozen FastAPI: <http://127.0.0.1:19000/docs>.
- Approved registered champion API: <http://127.0.0.1:19001/docs>.
- Person 3 versioned API, disposable registry copy: <http://127.0.0.1:19010/docs>.
- Prometheus: <http://127.0.0.1:19090>.
- Grafana: <http://127.0.0.1:13000/d/solarselect-mon/solarselect-monitoring>.

Local launcher and raw verification evidence: `.person4-local/nith-verification/`. Start the launcher only after its listed ports are free; it preserves occupied services. The local environment is `.person4-local/venv`. Native monitoring binaries are reused from the earlier local runtime; they are external prerequisites, not newly packaged project files. `services.json` identifies the owned processes.

Current checklist: **46 COMPLETE, 6 PARTIAL, 4 DOCUMENTED**; all 12 deliverables are present. Local monitoring is now exercised, including a real governance-rejection firing state; no external notification delivery or production deployment is claimed. Real approvers, threshold sign-off, rights/legal review and GOSL decisions remain human responsibilities. Earlier URLs and counts below are historical handoff evidence, superseded by this section.

This folder was extracted from the latest Person 3 cumulative ZIP. Existing frozen models, datasets and registry history are preserved. No Git changes were committed or pushed.

- Read [verification and handoff](docs/governance/person4/GOVERNANCE_VERIFICATION_REPORT.md).
- Read the [56-item status matrix](reports/phase9/person4_governance/CHECKLIST_TRACEABILITY.md).
- All twelve deliverables are in `docs/governance/person4/`.
- Fresh HTTP, model, UI, test and preservation evidence is in `reports/phase9/person4_governance/`.
- Exact source/document/test changes are listed in `reports/phase9/person4_governance/changed_files.json`.

Local URLs while the owned processes are running:

- Dashboard: <http://127.0.0.1:8501> → Model & MLOps Centre → Governance and Responsible AI.
- API docs: <http://127.0.0.1:8000/docs>.
- Read-only governance summary: <http://127.0.0.1:8000/api/v1/governance/summary>.
- Metrics: <http://127.0.0.1:8000/metrics>.

Use the project dependency pins and approved Python runtime for a transferable deployment. The private `.person4-local/venv` is a local verification environment, borrowing installed dependency libraries and adding project-pinned numeric packages; it is not a distributable environment. From this folder it can run:

```powershell
.\.person4-local\venv\Scripts\python.exe -B -m uvicorn app.backend.main:app --host 127.0.0.1 --port 8000
.\.person4-local\venv\Scripts\python.exe -B -m streamlit run app/frontend/main.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

Do not start duplicate processes on occupied ports. The verified live demo uses the explicit frozen local provider. Archived CSV conversion now reproduces the original registry smoke hashes; inference-tree reproduction and registered-provider HTTP parity pass without changing approved artifacts. Full Cohort metrics are reconciled to the executed final notebook and actual frozen/registered model; Person1 must acknowledge the historical reporting erratum. The real approver roster is intentionally empty. Named appointments, policy thresholds, source rights, legal applicability, operational monitoring/notifications and GOSL require human decisions. No certification or full production-governance claim is made.

Verification commands from this folder (see the report for actual results):

```powershell
.\.person4-local\venv\Scripts\python.exe -B -m pytest -q tests/phase9/governance
.\.person4-local\venv\Scripts\python.exe -B -m pytest -q tests -k test_api
.\.person4-local\venv\Scripts\python.exe -B -m pytest -q tests
.\.person4-local\venv\Scripts\python.exe -B -m scripts.collect_governance_evidence
```

The complete inherited regression suite fits temporary candidate models as part of its existing tests; it must remain isolated from production. The evidence collector performs only read-only inference and signature/database inspection. The archive extraction manifest under `.person4-local` is required by that collector to check original bytes before loading models.

Original registered-provider verification is also running at <http://127.0.0.1:8010/docs>, using a private exact registry copy. Current full suite:710passed,0failed,4Docker-dependent skips,0errors. See TECHNICAL_RESOLUTION_REPORT.md and REMAINING_ITEMS_REVIEW.md in reports/phase9/person4_governance/.
