#!/usr/bin/env bash
# One-command setup + verification for a fresh download. Needs Python 3.13 (see .python-version).
#   ./scripts/quickstart.sh            create .venv, install, run the new tests, show registry status
#   ./scripts/quickstart.sh --full     also run the whole project test suite (~2 min)
set -euo pipefail
cd "$(dirname "$0")/.."
PYBIN="${PYTHON:-python3.13}"
command -v "$PYBIN" >/dev/null || { echo "Python 3.13 not found. Install it (macOS: brew install python@3.13) or set PYTHON=/path/to/python3.13"; exit 1; }
[ -d .venv ] || "$PYBIN" -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements-ci.txt
export MLFLOW_DISABLE_AGENT_HINT=1
echo "== Person 3 tests (retraining & versioning) =="
.venv/bin/python -m pytest -q tests/phase9/retraining
echo "== registry status =="
.venv/bin/python scripts/lifecycle.py status 2>/dev/null
if [ "${1:-}" = "--full" ]; then
  echo "== full project suite =="
  .venv/bin/python -m pytest -q tests
fi
echo "OK. Next: read RUN_ME.md"
