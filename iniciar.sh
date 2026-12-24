#!/usr/bin/env bash
# macOS / Linux: cria ambiente isolado na 1a vez e abre o app no navegador.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then python3 -m venv .venv; .venv/bin/pip install -q -r requirements.txt; fi
PYTHONPATH=src .venv/bin/python -m sigagenda "$@"
