#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "[Setup] Created .env from .env.example"
fi

if [ ! -d ".venv" ]; then
  echo "[Setup] Creating Python virtual environment in .venv ..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip -q
  .venv/bin/python -m pip install -r requirements.txt
fi

exec .venv/bin/python -u backend/server.py "$@"
