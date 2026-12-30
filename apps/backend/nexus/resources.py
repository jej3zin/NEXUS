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


def cgroup_memory(membership=Path("/proc/self/cgroup"), root=Path("/sys/fs/cgroup")):
    """Read visible cgroup v2 hard limits and high watermarks, including ancestors."""
    unknown = {"status": "unavailable", "limit": None, "available": None}
    try:
        lines = membership.read_text().splitlines()
        # In a hybrid hierarchy the memory controller can belong to v1 even
        # when a unified v2 membership is present. Its limits are not visible
        # through memory.max; do not mistake them for unlimited host memory.
        for line in lines:
            parts = line.split(":", 2)
            if len(parts) == 3 and parts[0] != "0" and "memory" in parts[1].split(","):
                return {"status": "unsupported", "limit": None, "available": None}
        entries = [line[3:] for line in lines if line.startswith("0::")]
        if not entries:
            return {"status": "unsupported", "limit": None, "available": None}
        if len(entries) != 1:
            return unknown
        relative = Path(entries[0])
        if not relative.is_absolute() or ".." in relative.parts:
            return unknown
        group = root.joinpath(*relative.parts[1:])
        if not group.is_dir():
            return unknown
        limits, available = [], []
        high_limits, high_available = [], []
        while True:
            try:
                maximum = (group / "memory.max").read_text().strip()
            except FileNotFoundError:
                # A level with no memory controller may inherit an ancestor limit.
                # At the hierarchy root, memory.max can legitimately be absent.
                if not group.is_dir() or (group != root and (group / "memory.current").exists()):
                    return unknown
                maximum = "max"
            try:
                high = (group / "memory.high").read_text().strip()
            except FileNotFoundError:
                # An absent controller (including the hierarchy root) has no
                # visible high watermark at this level; ancestors still count.
                if not group.is_dir():
                    return unknown
                high = "max"
            finite = [value for value in (maximum, high) if value != "max"]
            if finite:
                current = (group / "memory.current").read_text().strip()
                if (any(not value.isascii() or not value.isdecimal() for value in finite)
                        or not current.isascii() or not current.isdecimal()):
                    return unknown
                used = int(current)
                if maximum != "max":
                    cap = int(maximum)
                    limits.append(cap)
                    available.append(max(0, cap - used))
                if high != "max":
                    watermark = int(high)
                    high_limits.append(watermark)
                    high_available.append(max(0, watermark - used))
            if group == root:
                break
            group = group.parent
        result = ({"status": "limited", "limit": min(limits), "available": min(available)}
                  if limits else {"status": "unlimited", "limit": None, "available": None})
        # memory.high is a throttling threshold, not an enforced hard cap.
        # Keep hard-limit telemetry unchanged and expose its own headroom.
        if high_limits:
            result.update(high_limit=min(high_limits), high_available=min(high_available))
        return result
    except (OSError, ValueError):
        return unknown


def effective_memory(ram, cgroup):
    """Conservative headroom, not an allocation or model-fit guarantee."""
    if ram is None or cgroup["status"] not in {"limited", "unlimited"}:
        return None
    if cgroup["status"] == "unlimited":
        total, available = ram["total"], ram["available"]
    else:
        total = min(ram["total"], cgroup["limit"])
        available = min(ram["available"], cgroup["available"], total)
    if "high_available" in cgroup:
        # Admit against pressure headroom without mislabeling memory.high as
        # physical capacity or attempting to modify the kernel's limits.
        available = min(available, cgroup["high_available"])
    return {"total": total, "available": available}


def admission_ram(sample):
    # Preserve compatibility with callers providing the original host-only sample.
    # A present but unknown effective_ram must never fall back to host memory.
    return sample.get("effective_ram", sample.get("ram"))


def cgroup_cpu(membership=Path("/proc/self/cgroup"), root=Path("/sys/fs/cgroup")):
    """Read the tightest visible v2 CPU quota as fractional CPU equivalents."""
    unknown = {"status": "unavailable", "quota_cores": None}
    try:
        lines = membership.read_text().splitlines()
        if any(len(parts) == 3 and parts[0] != "0" and "cpu" in parts[1].split(",")
               for parts in (line.split(":", 2) for line in lines)):
            return {"status": "unsupported", "quota_cores": None}
        entries = [line[3:] for line in lines if line.startswith("0::")]
        if not entries:
            return {"status": "unsupported", "quota_cores": None}
        if len(entries) != 1:
            return unknown
        relative = Path(entries[0])
        if not relative.is_absolute() or ".." in relative.parts:
            return unknown
        group = root.joinpath(*relative.parts[1:])
        quotas = []
        while True:
            if not group.is_dir():
                return unknown
            try:
                parts = (group / "cpu.max").read_text().split()
            except FileNotFoundError:
                # The root or an inactive controller can lack cpu.max;
                # an ancestor can still impose a visible CPU quota.
                if not group.is_dir():
                    return unknown
                parts = None
            if parts is not None:
                if len(parts) != 2:
                    return unknown
                quota, period = parts
                if not period.isascii() or not period.isdecimal() or int(period) <= 0:
                    return unknown
                if quota != "max":
                    if not quota.isascii() or not quota.isdecimal() or int(quota) <= 0:
                        return unknown
                    cores = int(quota) / int(period)
                    if not 0 < cores < float("inf"):
                        return unknown
                    quotas.append(cores)
            if group == root:
                break
            group = group.parent
        return ({"status": "limited", "quota_cores": min(quotas)}
                if quotas else {"status": "unlimited", "quota_cores": None})
    except (OSError, ValueError, OverflowError):
        return unknown


def cpu_snapshot():
    """Distinguish system-wide load from the backend's visible CPU capacity."""
    logical = os.cpu_count()
    try:
        load = list(os.getloadavg())
    except (OSError, AttributeError):
        load = None
    try:
        affinity = len(os.sched_getaffinity(0)) or None
    except (OSError, AttributeError):
        affinity = None
    quota = cgroup_cpu()
    effective = None
    if affinity is not None:
        if quota["status"] == "limited":
            effective = min(affinity, quota["quota_cores"])
        elif quota["status"] == "unlimited":
            effective = affinity
    return {"logical": logical, "load": load, "affinity_logical": affinity,
            "quota_status": quota["status"], "quota_cores": quota["quota_cores"],
            "effective_logical": effective}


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
    cgroup = cgroup_memory()
    disk = shutil.disk_usage(root)
    # TMPDIR may be on a different filesystem from /tmp or the data directory.
    # Do not disclose the path, perform cleanup or infer an allocation guarantee.
    # tempfile.gettempdir() may probe/create files; inspect the configured path
    # instead, without writing to it.
    temp_root = next((os.environ[name] for name in ("TMPDIR", "TEMP", "TMP")
                      if os.environ.get(name)), "/tmp")
    return {"cpu": cpu_snapshot(), "ram": ram,
            "disk": {"total": disk.total, "free": disk.free},
            "cgroup_memory": cgroup, "effective_ram": effective_memory(ram, cgroup),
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
    ram = admission_ram(snapshot(root))
    if ram is None or ram["available"] < 512*1024*1024:
        raise RuntimeError("Insufficient or unknown available memory")
