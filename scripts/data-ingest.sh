#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ -n "${PIPELINE_PYTHON:-}" ]; then exec "$PIPELINE_PYTHON" pipeline/simple_catalog.py "$@"; fi
if [ -x .venv/bin/python ]; then exec .venv/bin/python pipeline/simple_catalog.py "$@"; fi
exec python3 pipeline/simple_catalog.py "$@"
