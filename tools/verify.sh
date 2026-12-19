#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

fresh=""
[ -d .venv ] || { "${PYTHON:-python}" -m venv .venv; fresh=1; }
py=$([ -d .venv/Scripts ] && echo .venv/Scripts/python || echo .venv/bin/python)
[ -z "$fresh" ] || "$py" -m pip install --quiet -r requirements.txt
[ -d frontend/node_modules ] || npm --prefix frontend ci --no-audit --no-fund

"$py" -m pytest -q
npm --prefix frontend run check
