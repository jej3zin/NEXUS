#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$PROJECT_ROOT/apps/backend"
SERVICE_NAME=nexus-foundation.service
PYTHON_BIN="$BACKEND_DIR/.venv/bin/python"

if [[ ! -x "$PYTHON_BIN" ]] || ! "$PYTHON_BIN" -c 'import uvicorn' >/dev/null 2>&1; then
  echo "Ambiente do Foundation indisponível. Execute uv sync --locked em apps/backend." >&2
  exit 1
fi

systemd_path() {
  local value="$1"
  if [[ "$value" == *$'\n'* || "$value" == *$'\r'* ]]; then
    echo "O caminho do repositório contém uma quebra de linha." >&2
    return 1
  fi
  value="${value//%/%%}"
  value="${value//\\/\\\\}"
  value="${value//\"/\\\"}"
  printf '%s' "$value"
}

UNIT_BACKEND_DIR="$(systemd_path "$BACKEND_DIR")"
UNIT_PYTHON_BIN="$(systemd_path "$PYTHON_BIN")"

SERVICE_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$SERVICE_DIR"

cat > "$SERVICE_DIR/$SERVICE_NAME" <<EOF
[Unit]
Description=NEXUS Foundation backend
After=default.target

[Service]
Type=simple
ExecStart=:"$UNIT_PYTHON_BIN" -m uvicorn nexus.main:app --app-dir "$UNIT_BACKEND_DIR" --host 127.0.0.1 --port 8765
Restart=on-failure
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable "$SERVICE_NAME"
systemctl --user restart "$SERVICE_NAME"

echo "NEXUS backend habilitado para iniciar automaticamente na sessão do usuário."
echo "Verifique com: systemctl --user status $SERVICE_NAME"
