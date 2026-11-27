#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$PROJECT_ROOT/app/backend"

UVICORN_BIN=""
for candidate in "$PROJECT_ROOT/.venv/bin/uvicorn" "$BACKEND_DIR/.venv/bin/uvicorn" "$BACKEND_DIR/venv/bin/uvicorn"; do
  if [[ -x "$candidate" ]]; then
    UVICORN_BIN="$candidate"
    break
  fi
done

if [[ -z "$UVICORN_BIN" ]] && command -v uvicorn >/dev/null 2>&1; then
  UVICORN_BIN="$(command -v uvicorn)"
fi

if [[ -z "$UVICORN_BIN" ]]; then
  echo "uvicorn não encontrado. Ative o ambiente Python do NEXUS e instale as dependências." >&2
  exit 1
fi

SERVICE_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$SERVICE_DIR"

cat > "$SERVICE_DIR/nexus-backend.service" <<EOF
[Unit]
Description=NEXUS local intelligence backend
After=default.target

[Service]
Type=simple
WorkingDirectory=$BACKEND_DIR
ExecStart="$UVICORN_BIN" main:app --host 127.0.0.1 --port 8000
Restart=on-failure
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=default.target
EOF

systemctl --user import-environment DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS XDG_RUNTIME_DIR 2>/dev/null || true\nsystemctl --user daemon-reload
systemctl --user enable --now nexus-backend.service

echo "NEXUS backend habilitado para iniciar automaticamente na sessão do usuário."
echo "Verifique com: systemctl --user status nexus-backend.service"
