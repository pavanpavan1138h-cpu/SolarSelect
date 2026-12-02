# Dataset Provenance, Rights and Quality

Review date: 2026-12-02 (Asia/Calcutta). Context: local academic demonstration. Policy owner: Person 4 role; appointed accountable individual and formal sign-off: TBD.

## Actual chain

UNISOLAR source telemetry/site metadata/weather → `src/prepare_phase3_data.py` → DVC stage `prepare_phase3_data` → full `data/processed/unisolar/` and peer `peer_cohort/` feature/split files → frozen Phase 5 models and evaluation → MLflow packages → lifecycle imported v1 and separate validated candidate v2. `dvc.yaml` / `dvc.lock` and `.dvc` pointers record lineage; content hashes identify exact archived bytes. No DVC pull/push or dataset regeneration was performed. Existence of a configured remote does not prove access to it or grant distribution rights.

Peer train/validation/test counts are 4,383 / 945 / 1,128; full 4,770 / 1,037 / 1,232. Frozen models fit combined pre-test 5,328 and 5,807 respectively. Site/date metadata is excluded from model inputs; 29 engineered predictors include historical weather and yield lags. Targets and diagnostic target derivatives are marked separately in the feature dictionary. A lag can be target-related yet valid at prediction time if it refers only to genuinely available prior days. Do not label this as automatically leakage-free: inspect upstream median fitting, chronology and missing-lag availability; a static pre-imputed matrix does not prove per-fold imputation isolation.

## Source rights register

| Source | Located evidence and use | Rights status / required action |
| --- | --- | --- |
| UNISOLAR / CDAC-lab research repository | Public README describes La Trobe campus PV/weather collection and citation; primary SolarSelect modeling source | Public access/citation request is not a verified redistribution or commercial-use license. Person 1 must provide the actual publisher license/permission and dataset version. Rights UNVERIFIED. |
| Kaggle solar generation benchmark | Separate benchmark/inherited project source, not pooled with UNISOLAR peer fitting | Inherited ODbL/CC BY-SA statements are not independently substantiated. Record authoritative dataset-page license and obligations before reuse. Rights UNVERIFIED. |
| Compiled panel/datasheet catalogue | Engineering inputs and manufacturer summaries used by roof-fit | Confirm original manufacturer URL/version and redistribution permission; a compiled summary is not a license or certified installation design. |
| Derived predictions/models | Exact source/model/test hashes and original reference metrics | Derived status does not erase upstream restrictions. No new source permission or model approval created here. |

Official source inspected 2026-12-02: [UNISOLAR README](https://github.com/CDAC-lab/UNISOLAR) and [benchmark dataset page](https://www.kaggle.com/datasets/anikannal/solar-power-generation-data). License text was not reliably retrieved/established; this is an explicit blocker to a rights-clearance assertion.

## Quality and access policy

Preserve site/capacity anomaly flags; do not silently correct Sites 19/24. Validate schema/order/finiteness, chronological splits, unique site-date keys, target exclusions and DVC content identity. Retain rejected rows/exclusion reasons. Operator-supplied raw feature requests cannot independently prove timestamp freshness, original site identity or upstream rights. Future authenticated data ingestion is outside the present service contract.

Academic campus telemetry is not automatically personal data; campus/site IDs alone do not establish an identifiable individual. Precise household locations, future customer identifiers, roof IDs linked to people, OS approval names and operational logs can become personal data. Complete an actual identity/linkability inventory before deployment. Observation storage holds model features locally while private rejection audit avoids feature payloads. Restrict local access, isolate backups and remove credentials from distributed packages. Windows ACL/security-hardening evidence and legal retention decisions are pending; existing 30-day observation retention does not prove CERT-In/DPDP satisfaction.

See `model_evidence.json`, `protected_artifact_verification.json`, original `ARCHIVE_MANIFEST.json`, and the new extraction manifest for byte-level evidence. Manifest hashes establish continuity from the supplied ZIP, not independent authenticity of its publisher or legal rights.
