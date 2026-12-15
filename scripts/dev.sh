#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -x .venv/bin/python ]]; then
    if command -v uv >/dev/null; then
        uv venv --python 3.12 .venv
    else
        for python in python3.12 python3.11 python3.13 python3.14 python3; do
            if command -v "$python" >/dev/null; then
                "$python" -m venv .venv
                break
            fi
        done
    fi
fi
if [[ ! -x .venv/bin/python ]]; then
    echo "Zainstaluj Python 3.12 lub uv." >&2
    exit 1
fi
exec .venv/bin/python scripts/dev.py "$@"
