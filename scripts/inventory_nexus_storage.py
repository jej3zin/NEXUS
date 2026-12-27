#!/usr/bin/env python3
"""Explicit local metadata inventory; never launches a backend or model."""
import argparse
import json
from pathlib import Path
import signal
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/backend"))
from nexus.storage_inventory import inventory, InventoryDeadline, BUDGET_SECONDS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("foundation-root", "ollama-root", "gguf-root", "workspace-root",
                 "backups-root", "library-mount", "library-uuid"):
        parser.add_argument("--" + name)
    args = parser.parse_args()

    def expired(*_):
        raise InventoryDeadline("Inventory deadline exceeded")

    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, BUDGET_SECONDS)
    try:
        report = inventory(**vars(args))
        print(json.dumps(report, indent=2, ensure_ascii=True, sort_keys=True))
    except InventoryDeadline:
        print("Inventory deadline exceeded; no inventory accepted", file=sys.stderr)
        return 2
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
