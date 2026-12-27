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
    parser.add_argument("--plan-root", help="Existing private candidate organization root; never created")
    parser.add_argument("--reserve-mib", type=int, help="Explicit positive storage reserve for preview")
    parser.add_argument("--requested-mib", type=int, help="Optional operator estimate, not measured data size")
    args = parser.parse_args()
    options = vars(args).copy()
    plan_root = options.pop("plan_root")
    reserve = options.pop("reserve_mib")
    requested = options.pop("requested_mib")
    if plan_root is None and (reserve is not None or requested is not None):
        parser.error("Capacity arguments require --plan-root")
    if plan_root is not None and (reserve is None or reserve <= 0 or
                                  reserve >= 2**43 or
                                  (requested is not None and not 0 <= requested < 2**43)):
        parser.error("Preview requires positive bounded --reserve-mib and optional --requested-mib")

    def expired(*_):
        raise InventoryDeadline("Inventory deadline exceeded")

    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, BUDGET_SECONDS)
    try:
        if plan_root is None:
            report = inventory(**options)
        else:
            from nexus.storage_plan import preview
            report = preview(plan_root=plan_root, reserve_bytes=reserve * 1024**2,
                             requested_bytes=None if requested is None else requested * 1024**2,
                             **options)
        print(json.dumps(report, indent=2, ensure_ascii=True, sort_keys=True))
    except ValueError as exc:
        parser.error(str(exc))
    except InventoryDeadline:
        print("Inventory deadline exceeded; no inventory accepted", file=sys.stderr)
        return 2
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
