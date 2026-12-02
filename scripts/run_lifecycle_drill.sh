#!/usr/bin/env bash
# End-to-end lifecycle drill in a THROWAWAY registry: bootstrap -> trigger check -> retrain -> promote -> API check
# -> rollback -> API check -> recovery from a corrupted pointer. Prints every step's JSON; exits non-zero on failure.
# Usage: scripts/run_lifecycle_drill.sh [registry_dir]   (default: a fresh temp directory)
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-python}"
DIR="${1:-$(mktemp -d)/registry}"
export MLFLOW_DISABLE_AGENT_HINT=1
L() { "$PY" scripts/lifecycle.py --registry-dir "$DIR" "$@" 2> >(grep -v -E 'INFO|Warning|warn|"event"' >&2); }
step() { echo; echo "### $*"; }

step "1. bootstrap: import frozen Phase 5 champion as v1 (production)"; L bootstrap --approved-by "drill-operator"
step "2. reproduce: retraining pipeline rebuilds the frozen champion exactly"; L reproduce
step "3. triggers: should retraining happen?"; L triggers | "$PY" -c "import json,sys; d=json.load(sys.stdin); print(json.dumps({k:d[k] for k in ('decision','reason','as_of','hard_triggers','soft_triggers')},indent=1))"
step "4. retrain: train candidate, register, evaluate vs production, gate"; L retrain --actor "drill-pipeline" | "$PY" -c "import json,sys; d=json.load(sys.stdin); d.pop('trigger',None); print(json.dumps(d,indent=1))"
step "5. status before promotion (v2 validated, v1 production)"; L status | "$PY" -c "import json,sys; d=json.load(sys.stdin); print(json.dumps({k:d[k] for k in ('versions','production_per_ledger','alias_production','alias_validated','consistent')},indent=1))"
step "6. promote v2 with a named approver"; L promote --version 2 --approved-by "drill-approver"
step "7. API serves v2"; L verify-api --expect-version 2
step "8. rollback to v1"; L rollback --approved-by "drill-oncall" --reason "rollback drill"
step "9. API serves v1 again"; L verify-api --expect-version 1
step "10. corrupt the production pointer: API must fail closed, reconcile must recover"
echo '{"tampered": true}' > "$DIR/production.json"
L status | "$PY" -c "import json,sys; d=json.load(sys.stdin); print(json.dumps({'pointer':d['pointer'],'consistent':d['consistent']},indent=1))"
L reconcile > /dev/null; L verify-api --expect-version 1
step "11. final status"; L status | "$PY" -c "import json,sys; d=json.load(sys.stdin); print(json.dumps({k:d[k] for k in ('versions','ledger','production_per_ledger','pointer','consistent')},indent=1))"
echo; echo "DRILL COMPLETE: registry at $DIR"
