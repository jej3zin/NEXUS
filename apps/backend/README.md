# NEXUS Foundation — backend

Serviço local FastAPI responsável pela API autenticada utilizada pelo aplicativo desktop Foundation.

## Executar e validar

Neste diretório, com Python 3.12 ou superior e uv instalados:

```sh
uv sync --locked
uv run --locked python -m pytest -q
uv run --locked python -m uvicorn nexus.main:app --host 127.0.0.1 --port 8765
```

A API destina-se a clientes nativos locais autenticados. O banco e o token ficam em `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation`. O chat utiliza o Ollama local em `127.0.0.1:11434`. Proteja o token e mantenha os serviços em loopback.

Consulte o [README principal](../../README.md) para desktop e legado e o [guia de recuperação](../../docs/guides/mvp-installation-recovery.md) para backup.
