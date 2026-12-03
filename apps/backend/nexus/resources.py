import os
import shutil
from pathlib import Path
import subprocess

def memory_snapshot(path=Path("/proc/meminfo")):
    """Read byte-valued memory fields; unavailable or invalid data stays unknown."""
    fields = {}
    try:
        for line in path.read_text().splitlines():
            key, separator, value = line.partition(":")
            parts = value.split()
            if separator and key in {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"}:
                if key in fields or len(parts) != 2 or parts[1] != "kB":
                    fields[key] = None
                else:
                    try:
                        fields[key] = int(parts[0]) * 1024
                    except ValueError:
                        fields[key] = None
    except OSError:
        return None, None

    def pair(total_key, free_key, free_label, *, allow_zero=False):
        total, free = fields.get(total_key), fields.get(free_key)
        if total is None or free is None or total < (0 if allow_zero else 1) or not 0 <= free <= total:
            return None
        return {"total": total, free_label: free}

    return (pair("MemTotal", "MemAvailable", "available"),
            pair("SwapTotal", "SwapFree", "free", allow_zero=True))


def filesystem_snapshot(root):
    """Report free bytes and user-available inodes without touching files."""
    try:
        stats = os.statvfs(root)
        disk = shutil.disk_usage(root)
    except OSError:
        return None
    return {"total": disk.total, "free": disk.free,
            "inodes_total": stats.f_files or None,
            "inodes_free": stats.f_favail if stats.f_files else None}


def snapshot(root):
    ram, swap = memory_snapshot()
    disk = shutil.disk_usage(root)
    try:
        load = list(os.getloadavg())
    except OSError:
        load = None
    # TMPDIR may be on a different filesystem from /tmp or the data directory.
    # Do not disclose the path, perform cleanup or infer an allocation guarantee.
    # tempfile.gettempdir() may probe/create files; inspect the configured path
    # instead, without writing to it.
    temp_root = next((os.environ[name] for name in ("TMPDIR", "TEMP", "TMP")
                      if os.environ.get(name)), "/tmp")
    return {"cpu": {"logical": os.cpu_count(), "load": load}, "ram": ram,
            "disk": {"total": disk.total, "free": disk.free},
            "swap": swap, "temporary_disk": filesystem_snapshot(temp_root),
            "system_tmp": filesystem_snapshot("/tmp")}

def npu_count(accel=Path("/sys/class/accel")):
    """Count recognized Linux compute-accelerator drivers; unknown stays unknown."""
    try:
        devices = [entry for entry in accel.iterdir() if entry.name.startswith("accel") and entry.name[5:].isdigit()]
        drivers = [(device / "device/driver").resolve(strict=True).name for device in devices]
        recognized = sum(driver in {"intel_vpu", "ivpu", "amdxdna"} for driver in drivers)
        return recognized if recognized or not devices else None
    except OSError:
        return None

def gpu_snapshot():
    executable = "/usr/bin/nvidia-smi"
    if not Path(executable).is_file():
        return []
    try:
        result = subprocess.run([executable,"--query-gpu=name,memory.total,memory.used,utilization.gpu","--format=csv,noheader,nounits"],capture_output=True,text=True,timeout=2,check=True,env={"PATH":"/usr/bin","LC_ALL":"C"})
        devices=[]
        for line in result.stdout.splitlines()[:16]:
            name,total,used,util = line.rsplit(",",3)
            total, used, utilization = int(total), int(used), int(util)
            if not name.strip() or total <= 0 or not 0 <= used <= total or not 0 <= utilization <= 100:
                raise ValueError("Invalid GPU telemetry")
            devices.append({"name":name.strip(),"total_mib":total,"used_mib":used,"utilization":utilization})
        return devices
    except (OSError,subprocess.SubprocessError,ValueError):
        return []

def admit(root):
    ram = snapshot(root)["ram"]
    if ram is None or ram["available"] < 512*1024*1024:
        raise RuntimeError("Insufficient or unknown available memory")
