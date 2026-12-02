# Foundation backend

This is the backend for the official NEXUS Foundation desktop. From this
directory, with Python 3.12 or newer and uv installed:

```sh
uv sync --locked
uv run --locked python -m pytest -q
uv run --locked python -m uvicorn nexus.main:app --host 127.0.0.1 --port 8765
```

The API is for authenticated local native clients. The database and API token
live under `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation`. Chat uses the
local Ollama service on `127.0.0.1:11434`.

See the [repository README](../../README.md) for the desktop and legacy paths
and the [recovery guide](../../docs/guides/mvp-installation-recovery.md) for backup.
