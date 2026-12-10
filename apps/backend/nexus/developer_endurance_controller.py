"""Pilot-only, interactive entry inside the independently launched G6 unit.

This module is packaged but is not an HTTP endpoint or model tool. The
trusted host launcher must verify the selected package before importing it.
No unattended or long-duration execution is enabled by this entry point.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import sys
from threading import Event

from nexus.developer_endurance import ACTION, EndurancePlan
from nexus.developer_endurance_driver import confirm_reserved
from nexus.developer_endurance_systemd import ServiceSpec
from nexus.developer_task_controller import open_managed_controller
from nexus.managed_guardian import managed_identity


def pilot_spec(root, run_id, release_sha, release_digest, model_store_digest):
    root = Path(root)
    identity = managed_identity(root)
    if identity is None or identity.release_sha != release_sha:
        raise PermissionError("Selected managed release required")
    plan = EndurancePlan(release_sha, release_digest, model_store_digest, "pilot")
    return ServiceSpec(plan, run_id,
                       "nexus-endurance-supervisor-" + run_id + ".service",
                       str(root.parents[3] / "endurance/runs" / run_id))


def confirm_pilot(review):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Interactive human terminal required")
    print(json.dumps(review, ensure_ascii=True, sort_keys=True), flush=True)
    print("Piloto G6 isolado: três rodadas. O chat local poderá ficar indisponível.")
    print("Não autoriza atualização, merge ou ensaios de 8h/72h.")
    return input("Digite PILOTO para autorizar somente esta execução: ") == "PILOTO"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--release", required=True)
    parser.add_argument("--release-digest", required=True)
    parser.add_argument("--model-store-digest", required=True)
    args = parser.parse_args(argv)
    if (os.getuid() == 0 or not sys.flags.isolated
            or not sys.stdin.isatty() or not sys.stdout.isatty()):
        raise PermissionError("Normal-user isolated interactive Python required")
    root, guardian = open_managed_controller({ACTION})
    spec = pilot_spec(root, args.run_id, args.release, args.release_digest,
                      args.model_store_digest)
    cancelled = Event()
    previous = {}

    def cancel(signum, frame):
        cancelled.set()
        # The supervisor observes cancellation and performs bounded cleanup.

    try:
        for name in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            previous[name] = signal.signal(name, cancel)
        def review(document):
            if cancelled.is_set():
                return False
            return confirm_pilot(document) and not cancelled.is_set()
        result = confirm_reserved(root, guardian, spec, confirm=review,
                                  cancelled=cancelled.is_set)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True), flush=True)
        return 0 if result.get("state") == "observations_validated" else 1
    finally:
        for name, handler in previous.items():
            signal.signal(name, handler)


if __name__ == "__main__":
    raise SystemExit(main())
