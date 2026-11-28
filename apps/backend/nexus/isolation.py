"""Fixed diagnostic only; no arbitrary commands, host writes or network."""
import shutil
import subprocess
from pathlib import Path

def isolated_probe() -> bool:
    bwrap = shutil.which("bwrap", path="/usr/bin:/bin")
    if not bwrap:
        return False
    args = [bwrap, "--unshare-all", "--die-with-parent", "--new-session",
            "--clearenv", "--ro-bind", "/usr", "/usr", "--proc", "/proc",
            "--dev", "/dev", "--tmpfs", "/tmp", "--chdir", "/tmp"]
    for path in ("/lib", "/lib64", "/bin"):
        p = Path(path)
        if p.is_symlink():
            args.extend(["--symlink", str(p.readlink()), path])
        elif p.is_dir():
            args.extend(["--ro-bind", path, path])
    try:
        result = subprocess.run(args + ["--", "/usr/bin/true"], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=3, check=False, env={})
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
