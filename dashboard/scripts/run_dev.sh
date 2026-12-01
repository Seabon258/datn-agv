#!/bin/sh
# Chay backend + GIA LAP xe (khong can xe that). Mo http://127.0.0.1:8000  (Ctrl+C de dung ca hai)
cd "$(dirname "$0")/.."
TOK=$(grep '^INGEST_TOKEN=' .env 2>/dev/null | cut -d= -f2)
env -u PYTHONPATH .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} &
B=$!
sleep 3
env -u PYTHONPATH .venv/bin/python tools/simulate_agv.py --url http://127.0.0.1:${PORT:-8000} --token "${TOK:-dev-ingest-token}" --auto &
S=$!
trap 'kill $B $S 2>/dev/null' INT TERM EXIT
wait
