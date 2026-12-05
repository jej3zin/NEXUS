"""Select the security store of an explicitly provisioned managed release.

The trusted Local CI launcher verifies the complete release digest. This
module independently checks the expected storage layout and selected identity;
environment variables alone are not a build attestation or a grant.
"""
from dataclasses import dataclass
import os
from pathlib import Path
import re

from nexus.guardian_storage import _canonical


@dataclass(frozen=True)
class ManagedIdentity:
    release_sha: str
    security_root: Path


def managed_identity(root, *, env=None):
    env = os.environ if env is None else env
    release = env.get("NEXUS_MANAGED_RELEASE")
    override = env.get("NEXUS_GUARDIAN_ROOT")
    # Even if both variables are accidentally lost, the managed state layout
    # cannot silently fall back to its embedded legacy Guardian.
    layout = (len(root.parents) >= 4 and root.name == "foundation"
              and root.parent.name == "nexus" and root.parents[2].name == "state"
              and root.parents[3].name == "managed")
    if release is None and override is None and not layout:
        return None
    if not layout or not release or not override or not re.fullmatch(r"[0-9a-f]{40}", release):
        raise PermissionError("Complete managed release identity required")
    if env.get("NEXUS_SESSION_MODE") == "private":
        raise PermissionError("Private profiles cannot adopt managed security")
    managed = root.parents[3]
    security = Path(override)
    if root.parents[1].name != release or security != managed.parent / "security":
        raise PermissionError("Managed state and security identity mismatch")
    for directory in (managed, managed/"state", root.parents[1], root.parent, root, security,
                      managed/"releases", managed/"releases"/release):
        _canonical(directory, True)
    _canonical(root/"nexus.db")
    _canonical(security/"guardian.db")
    marker = security/"migration.lock"
    _canonical(marker)
    with marker.open("rb") as stream:
        if stream.read(2) != b"1":
            raise PermissionError("Guardian migration incomplete")
    if os.path.lexists(managed/"pending-install.json"):
        raise PermissionError("Managed installation recovery required")
    current = managed/"current"
    if not current.is_symlink() or os.readlink(current) != "releases/"+release:
        raise PermissionError("Managed release selection changed")
    approval = managed/"releases"/release/"approved-release"
    _canonical(approval)
    with approval.open("rb") as stream:
        if stream.read(42) != (release+"\n").encode("ascii"):
            raise PermissionError("Managed release approval mismatch")
    return ManagedIdentity(release, security)
