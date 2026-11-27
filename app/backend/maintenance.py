"""Read-only maintenance diagnostics for Arch/EndeavourOS; no package changes."""
import shutil
import subprocess
import platform
from datetime import datetime, timezone


def _run_fixed(arguments, timeout=12):
    executable = shutil.which(arguments[0])
    if not executable:
        return {"available": False, "returncode": None, "stdout": "", "stderr": "Comando indisponível"}
    try:
        result = subprocess.run([executable, *arguments[1:]], capture_output=True, text=True,
                                timeout=timeout, check=False, env={"PATH": "/usr/bin:/bin", "LANG": "C"})
        return {"available": True, "returncode": result.returncode,
                "stdout": result.stdout[:12000], "stderr": result.stderr[:3000]}
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"available": True, "returncode": None, "stdout": "",
                "stderr": type(error).__name__}


def collect_maintenance_report():
    """Inspect package updates and local service health without changing the machine."""
    distro = platform.freedesktop_os_release() if hasattr(platform, "freedesktop_os_release") else {}
    is_arch_family = any(token in (distro.get("ID", "") + " " + distro.get("ID_LIKE", "")).lower()
                         for token in ("arch", "endeavour"))
    packages = _run_fixed(["pacman", "-Qu"], timeout=30) if is_arch_family else {
        "available": False, "returncode": None, "stdout": "", "stderr": "Distribuição fora do escopo Arch"
    }
    service = _run_fixed(["systemctl", "--user", "is-active", "nexus-backend.service"])
    version = _run_fixed(["git", "-C", str(__import__("pathlib").Path(__file__).resolve().parents[2]), "rev-parse", "--short", "HEAD"])
    updates = [line for line in packages["stdout"].splitlines() if line.strip()]
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "distribution": {"id": distro.get("ID", "unknown"), "name": distro.get("PRETTY_NAME", platform.platform())},
        "package_manager": "pacman" if is_arch_family else None,
        "nexus_version": version["stdout"].strip() or "unknown",
        "desktop_notifications": {"available": bool(shutil.which("notify-send")), "provider": "notify-send/libnotify"},
        "updates": {"check_available": packages["available"], "returncode": packages["returncode"],
                    "count": len(updates), "packages": updates[:200], "error": packages["stderr"]},
        "nexus_service": {"available": service["available"], "active": service["stdout"].strip() == "active",
                          "state": service["stdout"].strip() or "unknown"},
        "actions_performed": [],
        "policy": "Somente diagnóstico. Nenhum pacote foi instalado, removido ou atualizado."
    }
