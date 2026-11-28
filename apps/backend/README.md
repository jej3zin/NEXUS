# Foundation backend

Run from this directory with Python 3.12+ and uv:

```sh
uv sync
uv run pytest -v
uv run uvicorn nexus.main:app --host 127.0.0.1 --port 8765
```

The health endpoint is local only by deployment convention. Do not expose it to the network. No execution tools or external model calls are enabled. Guardian and event bus are initial in-process primitives, not a complete sandbox. Runtime data lives under XDG_DATA_HOME/nexus/foundation.

Only non-sensitive health metadata is exposed. Health requires a per-user bearer token; same-user processes remain trusted. See docs/architecture/foundation-transition.md before extending the API.
