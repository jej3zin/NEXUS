"""G6 fixed-mode admission and result contract; no execution or grant issuer.

A trusted supervisor must own the run, bind the release/model digests to its
one-use authorization, collect evidence itself, and confirm cleanup. A report
alone never authorizes execution, installation, merge or release promotion.
"""
from dataclasses import dataclass
import hashlib
import json
import math
import re
from types import MappingProxyType

ACTION = "developer.endurance.run"
MODEL_DIGESTS = (
    ("qwen2.5:3b", "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b"),
    ("nomic-embed-text:latest", "0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f"),
)
# Keep the existing Local CI two-hour limit unchanged. These budgets are
# exclusively for a future dedicated G6 service, not arbitrary commands.
MODES = MappingProxyType({
    "pilot": (0, 3, 900, "ENDURANCE_PILOT_PASS"),
    "8h": (28800, 120, 36000, "ENDURANCE_PRETEST_8H_PASS"),
    "72h": (259200, 1080, 324000, "ENDURANCE_SOAK_72H_PASS"),
})


def _hex(value, length):
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{" + str(length) + "}", value) is None:
        raise ValueError("Invalid G6 identity")
    return value


@dataclass(frozen=True, slots=True)
class EndurancePlan:
    release_sha: str
    release_digest: str
    model_store_digest: str
    mode: str

    def __post_init__(self):
        _hex(self.release_sha, 40)
        _hex(self.release_digest, 64)
        _hex(self.model_store_digest, 64)
        if type(self.mode) is not str or self.mode not in MODES:
            raise ValueError("Unknown G6 mode")

    @property
    def minimum_seconds(self):
        return MODES[self.mode][0]

    @property
    def minimum_rounds(self):
        return MODES[self.mode][1]

    @property
    def timeout_seconds(self):
        return MODES[self.mode][2]

    @property
    def pass_event(self):
        return MODES[self.mode][3]

    def scope(self):
        # Canonical scope binds exact release, model inventory, mode and
        # protocol. It is not a capability and cannot grant permission.
        raw = json.dumps({
            "protocol": "g6-v1",
            "release_sha": self.release_sha,
            "release_digest": self.release_digest,
            "model_store_digest": self.model_store_digest,
            "models": MODEL_DIGESTS,
            "mode": self.mode,
            "minimum_seconds": self.minimum_seconds,
            "minimum_rounds": self.minimum_rounds,
            "timeout_seconds": self.timeout_seconds,
        }, sort_keys=True, separators=(",", ":")).encode("ascii")
        return "g6-v1:" + hashlib.sha256(raw).hexdigest()

    def pilot_arguments(self):
        """Return only fixed mode switches; never accept caller argv."""
        return {"pilot": (), "8h": ("--pretest-8h",), "72h": ("--soak-72h",)}[self.mode]


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_completion(plan, *, run_id, observed_scope, elapsed_seconds,
                        rounds, samples, exact_matches, pass_event,
                        exit_code, continuous, cleanup_verified, integrity_verified):
    """Validate supervisor-owned observations, not user-supplied assertions.

    No file, service or database is touched here. The caller must obtain the
    observations from the exact supervised invocation, measure continuity
    independently, verify the report and prove cleanup before invoking this
    function. A valid record is evidence only, never authorization.
    """
    if type(plan) is not EndurancePlan:
        raise ValueError("Expected fixed G6 plan")
    _hex(run_id, 32)
    if observed_scope != plan.scope():
        raise PermissionError("G6 evidence scope mismatch")
    if (type(exit_code) is not int or exit_code != 0
            or pass_event != plan.pass_event
            or continuous is not True or cleanup_verified is not True
            or integrity_verified is not True):
        raise ValueError("G6 execution not completed safely")
    if (not _number(elapsed_seconds)
            or not plan.minimum_seconds <= elapsed_seconds <= plan.timeout_seconds
            or type(rounds) is not int or rounds < plan.minimum_rounds
            or (plan.mode == "pilot" and rounds != plan.minimum_rounds)
            or type(samples) is not int or samples < rounds
            or type(exact_matches) is not int or exact_matches != rounds * 3):
        raise ValueError("Insufficient or inconsistent G6 evidence")
    return {
        "protocol": "g6-v1", "run_id": run_id, "scope": plan.scope(),
        "release_sha": plan.release_sha, "mode": plan.mode,
        "elapsed_seconds": elapsed_seconds, "rounds": rounds,
        "samples": samples, "exact_matches": exact_matches,
        "state": "observations_validated", "integration_allowed": False,
    }
