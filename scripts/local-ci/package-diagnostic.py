#!/usr/bin/env python3
"""Reduced package diagnostic; never creates a release or acceptance report."""
import argparse
from pathlib import Path
import os
import re
import runpy
import shutil
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--confirm-diagnostic", action="store_true")
    args = parser.parse_args()
    if os.getuid() == 0 or not args.confirm_diagnostic or not re.fullmatch(r"[0-9a-f]{40}", args.head):
        parser.error("Explicit normal-user diagnostic and exact commit required")
    os.umask(0o077)
    v = runpy.run_path(str(HERE / "validate-candidate.py"))
    sandbox, seed = v["sandbox"], v["seed"]
    state = args.state.absolute()
    seed.private_directory(state)
    bundle = state / "offline-bundle"
    repo = args.repo.resolve(strict=True)
    # Require exact trusted helper bytes; candidate source runs only in sandbox.
    for name in ("package-diagnostic.py", "validate-candidate.py", "validation-plan.py",
                 "sandbox-check.py", "offline-bundle.py", "export_release.py",
                 "package-health.py", "release_integrity.py"):
        expected = subprocess.check_output(["git", "-C", str(repo), "show",
            args.head + ":scripts/local-ci/" + name], timeout=30)
        if (HERE / name).read_bytes() != expected:
            raise PermissionError("Trusted diagnostic helper mismatch: " + name)
    exporter = v["trusted_module"]("export_release")
    integrity = v["trusted_module"]("release_integrity")
    with tempfile.TemporaryDirectory(prefix=".package-diagnostic-", dir=state) as temp:
        root = Path(temp)
        source, home = root / "source", root / "home"
        source.mkdir(mode=0o700)
        home.mkdir(mode=0o700)
        config = sandbox.write_guest_config(root / "etc")
        info = seed.clone_seed(bundle, home)
        archive = root / "source.tar"
        with archive.open("wb") as output:
            subprocess.run(["git", "-C", str(repo), "archive", "--format=tar",
                            args.head, "apps/backend", "scripts/local-ci"],
                           stdout=output, check=True, timeout=120, preexec_fn=v["limits"])
        with tarfile.open(archive) as tar:
            members = tar.getmembers()
            if (len(members) > 50000 or sum(m.size for m in members) > 512 * 1024**2
                    or any(not (m.isfile() or m.isdir()) for m in members)):
                raise ValueError("Unsafe diagnostic archive")
            tar.extractall(source, members=members, filter="data")
        prefix = sandbox.sandbox_prefix(shutil.which("bwrap"), run_home=home, config_dir=config)
        def run(*argv):
            subprocess.run(prefix + ["--bind", str(source), "/work", "--chdir",
                "/work/apps/backend", "--", *argv], check=True, timeout=180,
                stdin=subprocess.DEVNULL, preexec_fn=v["limits"])
        run("uv", "sync", "--locked", "--offline")
        run("uv", "run", "--locked", "--offline", "pytest", "-q",
            "../../scripts/local-ci/test_export_release.py")
        if info != {"version": 1, **seed.inventory(bundle / "home", independent=True)}:
            raise PermissionError("Reviewed seed changed")
        # Intentionally not a real desktop artifact; never run or publish it.
        placeholder = source / exporter.DESKTOP
        placeholder.parent.mkdir(mode=0o700, parents=True)
        placeholder.write_bytes(b"DIAGNOSTIC ONLY - NOT AN EXECUTABLE RELEASE\n")
        placeholder.chmod(0o700)
        package = root / "package"
        exporter.assemble(source, bundle / "home", package)
        expected = integrity.tree_digest(package)
        v["package_probe"](package, args.head, config, root)
        integrity.verify_release(package, expected)
        print("PACKAGE DIAGNOSTIC: PASS (backend only; no release exported)", flush=True)


if __name__ == "__main__":
    main()
