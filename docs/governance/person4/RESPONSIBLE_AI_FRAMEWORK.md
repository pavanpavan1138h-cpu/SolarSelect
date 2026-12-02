# Responsible AI Framework and Review Checklist

Review date: 2026-12-02 (Asia/Calcutta). Context: local academic demonstration. Policy owner: Person 4 role; appointed accountable individual and formal sign-off: TBD.

| Principle | Actual control / review evidence | Residual gap |
| --- | --- | --- |
| Transparency / interpretability | Model cards expose units, feature order, hashes, measured vs recorded error, correct-model impurity/coefficient rankings | No local explanation or causal validity claim; historical metric discrepancy reconciled; formal erratum acknowledgement pending |
| Reliability / robustness | Finite/range/integral/all-or-nothing batch checks; frozen checksum and registry load/smoke checks | Input lag freshness and plausibility are not fully authenticated; future runtime changes require renewed smoke verification |
| Accountability | Person 1–4 responsibilities, protected local approval bindings, lifecycle and private audit | Named approvers, independent review and production ACL evidence TBD |
| Privacy / security | No feature payloads in governance audit; bounded labels; sanitized public summary | Observation DB intentionally contains feature rows; direct API does not enforce end-user auth/TLS; retention/ACL/security review required |
| Generalization / non-discrimination | Peer excludes unresolved anomaly sites; per-site/capacity error slices; historical geography rejection | No demographic fairness evidence, no validation on Indian climates/new rooftops; capacity outside training still needs human scope review |
| Human oversight | Local production promote/rollback rejects empty/unrecognized approvers; no UI release button | No formal individual appointment; administrator can edit configuration or bypass local code |
| Safe use | Prospective roof forecasts return pending lag-policy 409; geometry is a proposal, not engineering approval | Financial/legal/engineering review is a documented process, not an automatic sign-off |

Reviewer checklist before release:

- Confirm source usage rights, personal-data classification, approved audience and deployment geography.
- Verify model and reference hashes, exact feature contract, actual estimator preprocessing, lineage and supported providers.
- Inspect the two model cards and discrepancies. Do not treat high R² or low aggregate MAE as a per-site guarantee.
- Review stale/missing lags, chronological leakage risks, site/capacity slices, anomaly hypotheses and unvalidated climates.
- Confirm drift data mode/window/sample counts and distinguish offline replay from production evidence.
- Review every required quality gate and the limits of the statistical acceptance label.
- Appoint a release approver, confirm reviewed policy hash and create an authentic version-bound approval through the controlled operating process.
- Verify smoke references and provider parity in the approved environment, preserved prior model and safe rollback.
- Establish ACLs, authenticated gateway/TLS, independent audit backups, incident contacts and notification delivery before a public service.
- Record remaining risks, rationale, reviewer/time and decision. GOSL definition remains an external requirement, not inferred acceptance.

No fairness, reliability, legal compliance, ISO or NIST certification is asserted. Risk acceptance is a human governance decision. This checklist must not be converted into a fabricated approval record.
