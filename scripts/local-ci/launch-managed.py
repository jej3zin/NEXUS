#!/usr/bin/env python3
"""Launch an explicitly provisioned, reviewed local release; never install one."""
import argparse
import os
from pathlib import Path
import re
import stat


def private_dir(path):
    meta = path.lstat()
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
        raise PermissionError(f"Unsafe managed directory: {path.name}")
    return path


def private_file(path):
    meta = path.lstat()
    if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
            or meta.st_mode & 0o077 or meta.st_nlink != 1):
        raise PermissionError(f"Unsafe managed file: {path.name}")
    return path


def launch_plan(root, security, component):
    root = private_dir(root.absolute())
    security = private_dir(security.absolute())
    if (root.resolve() != root or security.resolve() != security
            or root.name != "managed" or security != root.parent / "security"):
        raise ValueError("Canonical independent managed and security roots required")
    private_file(security / "guardian.db")
    with private_file(security / "migration.lock").open("rb") as stream:
        if stream.read(2) != b"1":
            raise ValueError("Guardian migration incomplete")
    from managed_services import security_generation
    generation = security_generation(security)
    if os.path.lexists(root / "pending-install.json"):
        raise RuntimeError("Installation recovery required")
    releases = private_dir(root / "releases")
    pointer = root / "current"
    if not pointer.is_symlink():
        raise ValueError("No managed release selected")
    link = os.readlink(pointer)
    match = re.fullmatch(r"releases/([0-9a-f]{40})", link)
    if not match:
        raise ValueError("Invalid release pointer")
    sha = match.group(1)
    release = private_dir(releases / sha)
    # This marker is provisioned by a trusted installer, never candidate code.
    with private_file(release / "approved-release").open("rb") as stream:
        if stream.read(42) != (sha + "\n").encode("ascii"):
            raise PermissionError("Release approval missing or mismatched")
    # The digest is held outside the release tree by trusted provisioning.
    from release_integrity import verify_release
    approval = private_file(private_dir(root / "approvals") / (sha + ".sha256"))
    with approval.open("rb") as stream:
        expected = stream.read(66).decode("ascii").strip()
    verify_release(release, expected)
    state = private_dir(private_dir(root / "state") / sha)
    foundation = private_dir(private_dir(state / "nexus") / "foundation")
    private_file(foundation / "nexus.db")
    if component == "backend":
        cwd = release / "apps/backend"
        marker = release / "release-format"
        if os.path.lexists(marker):
            if private_file(marker).read_bytes() != b"nexus-local-release-v1\n":
                raise ValueError("Unsupported release format")
            executable = release / "runtime/python/bin/python3.12"
        else:
            # Compatibility for previously reviewed manually provisioned releases.
            executable = cwd / ".venv/bin/python"
        argv = [str(executable), "-I", "-B", "-m", "uvicorn", "nexus.main:app", "--app-dir", str(cwd), "--host", "127.0.0.1", "--port", "8765"]
    elif component == "desktop":
        cwd = release / "apps/desktop"
        executable = cwd / "src-tauri/target/release/nexus-desktop"
        argv = [str(executable)]
    else:
        raise ValueError("Invalid managed component")
    if not cwd.is_dir() or not executable.is_file() or not os.access(executable, os.X_OK):
        raise FileNotFoundError("Provisioned component unavailable")
    env = dict(os.environ)
    for name in ("PYTHONPATH", "PYTHONHOME", "LD_PRELOAD", "LD_LIBRARY_PATH",
                 "NEXUS_PROFILE_LAUNCHER", "NEXUS_PROFILE_DESKTOP",
                 "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env.pop(name, None)
    env.update(XDG_DATA_HOME=str(state), NEXUS_GUARDIAN_ROOT=str(security),
               NEXUS_MANAGED_RELEASE=sha, NEXUS_SESSION_MODE="offline",
               NEXUS_GITHUB_AUTH="0", OLLAMA_NO_CLOUD="1")
    if security_generation(security) != generation or os.path.lexists(root / "pending-install.json"):
        raise PermissionError("Launch authorization revoked")
    return cwd, argv, env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=("backend", "desktop"))
    args = parser.parse_args()
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nexus"
    cwd, argv, env = launch_plan(data / "managed", data / "security", args.component)
    os.chdir(cwd)
    os.execve(argv[0], argv, env)


if __name__ == "__main__":
    main()
