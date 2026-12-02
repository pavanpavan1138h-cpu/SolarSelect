# Incident Management and Evidence Preservation

Review date: 2026-12-02 (Asia/Calcutta). Context: local academic demonstration. Policy owner: Person 4 role; appointed accountable individual and formal sign-off: TBD.

## Triggers and roles

Treat compromised model/lineage, audit corruption, unavailable champion, unsafe decision advice, suspected data exposure and unauthorized release attempts as potential incidents. An expected unsupported-roof409 alone is not a security breach. Person2 triages API/drift; Person1 investigates sources/models; Person3 contains deployments and verifies recovery; Person4 maintains risk/decision records. Incident commander, security point of contact, legal reviewer and out-of-hours rota are TBD; no external contacts or notification delivery are invented.

Suggested local priority: critical for integrity compromise/exposure/unavailable verified service; high for sustained inference errors or suspected material model degradation; normal for expected validation/unsupported-scope rejections. These are proposed operational categories, not approved SLA promises.

## Procedure

1. Detect and record incident ID, UTC observation time, safe affected component/version, bounded error code and reporter role. Keep identifying reporter details in a restricted record, not a public card.
2. Preserve hashes, version/pointer/ledger head, evaluation references, safe request ID and relevant logs. Never attach full customer payloads/secrets to public evidence. Record evidence custodian/location and every material decision.
3. Contain: freeze promotion; restrict access; stop only affected serving where required. Audit-persistence failure blocks release. Original API rejection responses remain safe even if writing their private rejection audit fails; the failure counter increases, so successful audit delivery must not be assumed.
4. Investigate data mode, scope, missing lags, anomalous sites, source changes, artifact availability and runtime differences. Do not repair a corrupt hash chain by rewriting production history.
5. Recover through an authorized available prior version and smoke/HTTP checks, or continue explicitly identified frozen demo mode only after operator review. Keep a clear active provider identity.
6. Decide notification obligations with legal/security review immediately; covered CERT-In incidents can require reporting within six hours of notice, and applicable operative DPDP breach duties have different timing. Do not wait for a convenient internal SLA or conflate them. This project does not implement external regulatory reporting.
7. Close with actual root cause, corrective/preventive actions, verification, retained evidence, residual risk owner and review/sign-off. Restore release permissions only after evidence integrity and policy authority are confirmed.

Monitoring rules and Grafana panels are configuration artifacts. No Docker/Prometheus/Grafana runtime or Alertmanager delivery was available during this verification; live metrics export and dashboard configuration were checked, while external dashboard screenshots/delivery remain blocked. Independently protected audit backups and secure incident retention are required before commercial deployment.
