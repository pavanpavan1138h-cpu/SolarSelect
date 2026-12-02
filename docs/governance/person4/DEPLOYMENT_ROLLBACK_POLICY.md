# Deployment Authorization and Rollback

Review date: 2026-12-02 (Asia/Calcutta). Context: local academic demonstration. Policy owner: Person 4 role; appointed accountable individual and formal sign-off: TBD.

```mermaid
flowchart LR
  M[Monitor] --> D[Detect risk]
  D --> I[Investigate]
  I --> E[Evaluate candidate]
  E --> H[Human approval]
  E --> R[Reject and preserve champion]
  H --> P[Promote verified version]
  P --> V[Deploy and verify ready / identity / parity]
  V --> M
  V --> B[Authorized rollback to available prior production version]
  B --> M
```

Serving modes remain explicit: frozen local is the running verified demo; original Person1 registry provider requires its verified handoff; Person3 versioned provider reads lifecycle production pointer at startup. Restart/new process is needed to pick up a changed pointer. Displayed registry state and active serving source must not be confused. The new summary distinguishes them. Frozen fallback must be chosen explicitly and visibly; do not silently fall back from a broken registry and report registry health.

Before release: verify the exact registry path, immutable artifacts, policy/evaluation binding, approval, smoke input/hash/output, readiness, identity, genuine-record batch/single parity and existing endpoint behavior. Verify gateway/authentication/TLS, deployment runtime, secrets handling and monitoring. Production deployments require appointed Person3 executor and independent release approver TBD. No deployment performed here.

Rollback: preserve original champion package, pointer, previous-production and ledger. A permitted target must be a real existing version that previously served production, retain valid artifacts and pass load/smoke. Capture incident, target, reason and approval binding to current champion. Execute inherited rollback state machine, restart the serving process, verify identity/readiness/parity and monitor. Rejected or never-production versions are not rollback targets. If no verified target exists, disable affected inference and investigate rather than fabricate a registration or bypass hashes.

Safety evidence uses isolated exact registry copies. Portable CSV conversion now reproduces the original registered smoke input hash on this runtime. Original model bytes, smoke files and tags are unchanged. The updated test no longer rebinds even disposable references: synthetic TEST ONLY approvals authorize copied-store promotionv2, HTTPservingv2, rollbackv1 and HTTPservingv1. The genuine registry remains v1production/v2validated. The live8010 verification API serves the originalv1 from a private copy;8000 remains the frozen provider. Real production authorization/deployment requires appointed roles and approved infrastructure and was not performed.
