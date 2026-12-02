"""Read-only evidence used to prepare a local maintenance review."""
from pathlib import Path
import re
import subprocess

from nexus.local_update_status import monitor_status, state_dir

REPOSITORY = Path(__file__).resolve().parents[3]
OFFICIAL = {"https://github.com/jej3zin/NEXUS", "https://github.com/jej3zin/NEXUS.git",
            "git@github.com:jej3zin/NEXUS.git", "ssh://git@github.com/jej3zin/NEXUS.git"}


def update_plan(checkout=REPOSITORY):
    report = monitor_status(state_dir())
    if report.get("stale"):
        return {"state": "stale"}
    state = report["state"]
    if state not in {"up_to_date", "review_required"}:
        return {"state": state}
    if report["dirty"]:
        return {"state": "dirty"}
    # Read only fixed refs. No fetch, hooks, checkout, script or network operation.
    def git(*args):
        return subprocess.run(["/usr/bin/git", "--no-replace-objects", *args], cwd=checkout,
                              env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM":"1",
                                   "GIT_CONFIG_GLOBAL":"/dev/null","GIT_NO_LAZY_FETCH":"1",
                                   "GIT_ALLOW_PROTOCOL":""},
                              capture_output=True, text=True, check=True, timeout=1).stdout.strip()
    try:
        if git("remote", "get-url", "origin") not in OFFICIAL:
            return {"state": "unexpected_origin"}
        base = git("rev-parse", "--verify", "HEAD^{commit}")
        head = git("rev-parse", "--verify", "refs/remotes/origin/master^{commit}")
        if base != report["base_sha"] or head != report["head_sha"]:
            return {"state": "changed"}
        git("merge-base", "--is-ancestor", base, head)
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return {"state": "unverified"}
    return {"state": state, "base": base, "candidate": head}


def arch_updates():
    # The existing pacman sync databases can be stale; never refresh them here.
    if not Path("/usr/bin/pacman").is_file():
        return {"state":"unavailable"}
    try:
        result = subprocess.run(["/usr/bin/pacman", "-Qu"], capture_output=True, text=True, timeout=2,
                                env={"PATH":"/usr/bin:/bin", "LC_ALL":"C"})
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return {"state":"unavailable"}
    lines = result.stdout.splitlines()
    if result.stderr or result.returncode not in (0,1) or (result.returncode == 1 and lines):
        return {"state":"unavailable"}
    packages = []
    for row in lines:
        match = re.fullmatch(r"([a-zA-Z0-9@._+-]{1,200}) (\S{1,200}) -> (\S{1,200})(?: \[ignored\])?", row)
        if not match:
            return {"state":"unavailable"}
        if len(packages) < 25:
            packages.append(dict(zip(("name","installed","candidate"), match.groups())))
    return {"state":"cached", "count":len(lines), "packages":packages}
