#!/usr/bin/env bash
set -euo pipefail
project_root="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
verification_python="${DELIVERY_PYTHON:-$project_root/.venv/bin/python}"
if [[ ! -x "$verification_python" ]]; then
  printf '%s\n' 'Verification Python is missing. Create .venv and install requirements-verification.txt, or set DELIVERY_PYTHON.' >&2
  exit 1
fi
exec "$verification_python" "$project_root/scripts/verify.py" "$@"
