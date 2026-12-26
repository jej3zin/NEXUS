#!/usr/bin/env python3
"""Read-only engine capability probe. Never constructs a session or downloads."""
import importlib
import json
import sys

def main():
    report = {"python": sys.version.split()[0], "qualified": False,
              "network_tested": False}
    try:
        lt = importlib.import_module("libtorrent")
    except (ImportError, OSError) as exc:
        report["error"] = str(exc)
        print(json.dumps(report, indent=2))
        return 2
    report["version"] = str(getattr(lt, "version", "unknown"))
    flags = getattr(lt, "torrent_flags", None)
    required = ("disable_dht", "disable_lsd", "disable_pex", "paused",
                "auto_managed", "upload_mode")
    report["flags"] = {name: hasattr(flags, name) for name in required}
    report["api"] = {name: callable(getattr(lt, name, None))
                     for name in ("session", "torrent_info", "add_torrent_params")}
    report["capabilities_present"] = all(report["flags"].values()) and all(report["api"].values())
    print(json.dumps(report, indent=2))
    return 0 if report["capabilities_present"] else 3

if __name__ == "__main__":
    raise SystemExit(main())
