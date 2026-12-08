#!/usr/bin/env bash
set -euo pipefail

# This is the source-checkout backend only, not the managed release controller.
if [[ $# -eq 0 || ( $# -eq 1 && "$1" == --help ) ]]; then
  printf '%s\n' 'Uso: bash scripts/install-autostart.sh --enable-standalone' \
    'Configura o backend Foundation independente para a próxima sessão.' \
    'Não inicia/reinicia serviços, não altera o legado e não serve para instalações gerenciadas.'
  exit 0
fi
if [[ $# -ne 1 || "$1" != --enable-standalone ]]; then
  echo 'Opção inválida.' >&2
  exit 2
fi
if [[ $EUID -eq 0 ]]; then
  echo 'Execute como usuário normal, sem sudo.' >&2
  exit 1
fi

PROJECT_ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
BACKEND_DIR="$PROJECT_ROOT/apps/backend"
PYTHON_BIN="$BACKEND_DIR/.venv/bin/python"
SERVICE_NAME=nexus-foundation.service
SERVICE_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"

for root in "$DATA_HOME" "$HOME/.local/share"; do
  if [[ -e "$root/nexus/managed" || -L "$root/nexus/managed" ]]; then
    echo 'Instalação gerenciada detectada; utilize seu controlador oficial.' >&2
    exit 1
  fi
done

# Consult the actual user manager as well as the installation paths.
unit_files="$(systemctl --user list-unit-files --no-legend --no-pager)"
loaded_units="$(systemctl --user list-units --all --no-legend --no-pager --plain)"
if printf '%s\n%s\n' "$unit_files" "$loaded_units" | grep -E '^[[:space:]]*nexus-managed-(backend|desktop)\.service([[:space:]]|$)' >/dev/null; then
  echo 'Unidades gerenciadas detectadas; não misture os modos.' >&2
  exit 1
fi
for root in "$SERVICE_DIR" "$HOME/.config/systemd/user"; do
  for unit in nexus-managed-backend.service nexus-managed-desktop.service; do
    if [[ -e "$root/$unit" || -L "$root/$unit" ]]; then
      echo 'Unidade gerenciada encontrada; operação recusada.' >&2
      exit 1
    fi
  done
done

if [[ ! -x "$PYTHON_BIN" ]] || ! "$PYTHON_BIN" -c 'import uvicorn, nexus.main' >/dev/null 2>&1; then
  echo 'Ambiente Foundation indisponível. Prepare apps/backend com uv sync --locked.' >&2
  exit 1
fi

# Reject control characters; escape systemd specifiers and quoted arguments.
systemd_path() {
  local value="$1"
  if [[ "$value" =~ [[:cntrl:]] ]]; then
    echo 'Caminho contém caracteres de controle.' >&2
    return 1
  fi
  value="${value//%/%%}"
  value="${value//\\/\\\\}"
  value="${value//\"/\\\"}"
  printf '%s' "$value"
}
UNIT_BACKEND_DIR="$(systemd_path "$BACKEND_DIR")"
UNIT_PYTHON_BIN="$(systemd_path "$PYTHON_BIN")"
UNIT_PATH="$SERVICE_DIR/$SERVICE_NAME"

# Do not mask a unit installed by another mechanism.
fragment="$(systemctl --user show "$SERVICE_NAME" --property=FragmentPath --value)"
dropins="$(systemctl --user show "$SERVICE_NAME" --property=DropInPaths --value)"
if [[ -n "$dropins" || ( -n "$fragment" && "$fragment" != "$UNIT_PATH" ) ]]; then
  echo 'Unidade existente fora do contrato; revise manualmente.' >&2
  exit 1
fi

umask 077
mkdir -p -- "$SERVICE_DIR"
temp="$(mktemp "$SERVICE_DIR/.nexus-foundation.XXXXXXXX")"
trap 'rm -f -- "$temp"' EXIT
cat > "$temp" <<EOF
[Unit]
Description=NEXUS Foundation backend (source checkout)

[Service]
Type=simple
ExecStart=:"$UNIT_PYTHON_BIN" -m uvicorn nexus.main:app --app-dir "$UNIT_BACKEND_DIR" --host 127.0.0.1 --port 8765
Restart=on-failure
RestartSec=5
Environment=PYTHONUNBUFFERED=1
Environment=NEXUS_SESSION_MODE=offline

[Install]
WantedBy=default.target
EOF

if [[ -L "$UNIT_PATH" || ( -e "$UNIT_PATH" && ! -f "$UNIT_PATH" ) ]]; then
  echo 'Destino de unidade inseguro.' >&2
  exit 1
fi
if [[ -e "$UNIT_PATH" ]]; then
  if ! cmp -s -- "$temp" "$UNIT_PATH"; then
    echo 'Unidade existente diferente; não será sobrescrita.' >&2
    exit 1
  fi
else
  # Atomic, no replacement if another installer created the destination.
  ln -- "$temp" "$UNIT_PATH"
fi
systemctl --user daemon-reload
systemctl --user enable "$SERVICE_NAME"
echo 'Foundation independente habilitado para a próxima sessão; nenhum serviço foi iniciado.'
echo 'Antes de iniciar manualmente, confirme que 8765 está livre e não há instalação gerenciada.'
echo 'systemctl --user start nexus-foundation.service'
echo 'systemctl --user status nexus-foundation.service'
