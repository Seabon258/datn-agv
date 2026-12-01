#!/bin/sh
# Cai dashboard (Pi hoac laptop): venv + thu vien + .env (token ngau nhien) + token cho xe. Chay lai nhieu lan van an toan.
set -e
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}
if [ ! -x .venv/bin/python ]; then
  $PY -m venv .venv 2>/dev/null || { $PY -m venv --without-pip .venv && curl -sSL https://bootstrap.pypa.io/get-pip.py | .venv/bin/python; }
fi
env -u PYTHONPATH .venv/bin/python -m pip install -q --upgrade pip
env -u PYTHONPATH .venv/bin/python -m pip install -q -r requirements.txt
mkdir -p data secrets report_assets
chmod 700 secrets
if [ ! -f .env ]; then
  TOK=$(.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(24))")
  SEC=$(.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(48))")
  sed -e "s|^INGEST_TOKEN=.*|INGEST_TOKEN=$TOK|" -e "s|^SESSION_SECRET=.*|SESSION_SECRET=$SEC|" .env.example > .env
  [ -f ../agv/station_map.yaml ] && sed -i "s|^STATION_MAP_PATH=.*|STATION_MAP_PATH=$(cd ../agv && pwd)/station_map.yaml|" .env
  chmod 600 .env
  echo "$TOK" > "$HOME/.agv_ingest_token"; chmod 600 "$HOME/.agv_ingest_token"
  echo "Da tao .env va ~/.agv_ingest_token (token noi bo xe <-> backend)."
fi
echo "Xong. Tao tai khoan: .venv/bin/python scripts/create_admin.py admin"
