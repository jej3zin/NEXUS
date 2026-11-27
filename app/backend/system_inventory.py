"""Read-only, bounded inventory of the local Linux machine.

This module deliberately avoids shell execution, user documents, browser data,
credentials, command-line arguments and network traffic.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import os
import platform
import shutil

PROC = Path("/proc")
SYS = Path("/sys")


def _read(path: Path) -> str:
    try:
        return path.read_text(errors="replace").strip()
    except (OSError, PermissionError):
        return ""


def _os_release() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in _read(Path("/etc/os-release")).splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value.strip().strip('"')
    return {
        "name": values.get("PRETTY_NAME") or values.get("NAME", platform.system()),
        "id": values.get("ID", ""),
        "version": values.get("VERSION_ID", ""),
    }


def _cpu() -> dict[str, object]:
    info: dict[str, str] = {}
    for line in _read(PROC / "cpuinfo").splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            info.setdefault(key.strip(), value.strip())
    logical = os.cpu_count() or 0
    return {
        "model": info.get("model name") or info.get("Hardware") or platform.processor() or "Não identificado",
        "logical_cores": logical,
        "architecture": platform.machine(),
    }


def _memory() -> dict[str, int]:
    values: dict[str, int] = {}
    for line in _read(PROC / "meminfo").splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        parts = value.strip().split()
        if parts and parts[0].isdigit():
            values[key] = int(parts[0]) * (1024 if len(parts) > 1 and parts[1] == "kB" else 1)
    total = values.get("MemTotal", 0)
    available = values.get("MemAvailable", values.get("MemFree", 0))
    return {
        "total_bytes": total,
        "available_bytes": available,
        "used_bytes": max(0, total - available),
    }


def _gpus() -> list[dict[str, str]]:
    devices: list[dict[str, str]] = []
    seen: set[str] = set()
    for device in sorted((SYS / "class" / "drm").glob("card[0-9]*/device")):
        vendor = _read(device / "vendor")
        product = _read(device / "device")
        key = f"{vendor}:{product}"
        if not vendor or key in seen:
            continue
        seen.add(key)
        name = ""
        for info_file in sorted((Path("/proc/driver/nvidia/gpus")).glob("*/information")):
            for line in _read(info_file).splitlines():
                if line.lower().startswith("model:"):
                    name = line.split(":", 1)[1].strip()
                    break
            if name:
                break
        devices.append({
            "name": name or "GPU PCI detectada",
            "vendor_id": vendor,
            "device_id": product,
        })
    return devices


def _storage() -> list[dict[str, object]]:
    devices: list[dict[str, object]] = []
    for disk in sorted((SYS / "block").iterdir()) if (SYS / "block").exists() else []:
        if disk.name.startswith(("loop", "ram", "zram")):
            continue
        sectors = _read(disk / "size")
        model = _read(disk / "device" / "model") or _read(disk / "device" / "name")
        rotational = _read(disk / "queue" / "rotational")
        devices.append({
            "name": disk.name,
            "model": model or "Modelo não informado",
            "size_bytes": int(sectors) * 512 if sectors.isdigit() else 0,
            "rotational": rotational == "1" if rotational else None,
        })
    return devices


def _installed_packages() -> dict[str, object]:
    packages: set[str] = set()
    managers: list[str] = []

    pacman_db = Path("/var/lib/pacman/local")
    if pacman_db.is_dir():
        managers.append("pacman")
        for entry in pacman_db.iterdir():
            if entry.is_dir() and "-" in entry.name:
                packages.add(entry.name.rsplit("-", 2)[0])

    flatpak_apps = [Path("/var/lib/flatpak/app"), Path.home() / ".local/share/flatpak/app"]
    if any(path.is_dir() for path in flatpak_apps):
        managers.append("flatpak")
        for root in flatpak_apps:
            if root.is_dir():
                packages.update(p.name for p in root.iterdir() if p.is_dir())

    dpkg_status = Path("/var/lib/dpkg/status")
    if dpkg_status.is_file():
        managers.append("dpkg")
        current_package = ""
        current_status = ""
        try:
            with dpkg_status.open(errors="replace") as handle:
                for line in handle:
                    if line.startswith("Package: "):
                        current_package = line.split(":", 1)[1].strip()
                    elif line.startswith("Status: "):
                        current_status = line.split(":", 1)[1].strip()
                    elif not line.strip():
                        if current_package and current_status.endswith(" installed"):
                            packages.add(current_package)
                        current_package = ""
                        current_status = ""
        except OSError:
            pass

    ordered = sorted(packages)
    limit = 500
    return {
        "managers_detected": managers,
        "installed_count": len(ordered),
        "packages": ordered[:limit],
        "truncated": len(ordered) > limit,
    }


def _process_summary() -> dict[str, object]:
    names: Counter[str] = Counter()
    process_root = PROC
    try:
        entries = list(process_root.iterdir())
    except OSError:
        entries = []
    for entry in entries:
        if not entry.name.isdigit():
            continue
        name = _read(entry / "comm")
        if name:
            names[name] += 1
    return {
        "running_count": sum(names.values()),
        "top_processes": [
            {"name": name, "instances": count}
            for name, count in names.most_common(40)
        ],
    }


def collect_system_inventory() -> dict[str, object]:
    """Collect a fresh local snapshot without modifying the operating system."""
    disk_usage: dict[str, object] = {}
    for label, path in (("root", Path("/")), ("home", Path.home())):
        try:
            usage = shutil.disk_usage(path)
            disk_usage[label] = {
                "path": str(path),
                "total_bytes": usage.total,
                "used_bytes": usage.used,
                "free_bytes": usage.free,
            }
        except OSError:
            continue

    return {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "scope": "Somente metadados do sistema; nenhum arquivo pessoal foi aberto.",
        "operating_system": {
            **_os_release(),
            "kernel": platform.release(),
            "platform": platform.platform(),
        },
        "cpu": _cpu(),
        "memory": _memory(),
        "gpus": _gpus(),
        "storage_devices": _storage(),
        "filesystem_usage": disk_usage,
        "software": _installed_packages(),
        "processes": _process_summary(),
    }
