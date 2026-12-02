import math
import os
import shutil
from pathlib import Path
import subprocess
import stat
from tempfile import NamedTemporaryFile

def snapshot(root):
    ram = None
    try:
        fields = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, value = line.split(":",1)
            fields[key] = int(value.split()[0])*1024
        ram = {"total":fields["MemTotal"],"available":fields["MemAvailable"]}
    except (OSError,ValueError,KeyError,IndexError):
        pass
    disk = shutil.disk_usage(root)
    try:
        load = list(os.getloadavg())
    except OSError:
        load = None
    return {"cpu":{"logical":os.cpu_count(),"load":load},"ram":ram,"disk":{"total":disk.total,"free":disk.free}}

def _sensor(value):
    try:
        measurement = float(value)
    except ValueError:
        return None
    return measurement if math.isfinite(measurement) and measurement >= 0 else None


def gpu_snapshot():
    executable = "/usr/bin/nvidia-smi"
    if not Path(executable).is_file():
        return []
    try:
        result = subprocess.run([executable,"--query-gpu=name,memory.total,memory.used,utilization.gpu,temperature.gpu,power.draw","--format=csv,noheader,nounits"],capture_output=True,text=True,timeout=2,check=True,env={"PATH":"/usr/bin","LC_ALL":"C"})
        devices=[]
        for line in result.stdout.splitlines()[:16]:
            name, total, used, util, temperature, power = line.rsplit(",", 5)
            devices.append({
                "name": name.strip(), "total_mib": int(total), "used_mib": int(used), "utilization": int(util),
                "temperature_c": _sensor(temperature), "power_w": _sensor(power),
            })
        return devices
    except (OSError,subprocess.SubprocessError,ValueError):
        return []

MIN_RESERVE_MIB = 512
MAX_RESERVE_MIB = 32768


def reserve_mib(root):
    path = root / "resource-reserve"
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return MIN_RESERVE_MIB
    with os.fdopen(descriptor, "rb") as handle:
        metadata = os.fstat(handle.fileno())
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
            raise OSError("Unsafe resource reservation settings")
        raw = handle.read(8)
    if len(raw) > 5 or not raw.isdigit():
        raise OSError("Invalid resource reservation settings")
    result = int(raw)
    if not MIN_RESERVE_MIB <= result <= MAX_RESERVE_MIB:
        raise OSError("Invalid resource reservation")
    return result


def set_reserve_mib(root, value):
    if type(value) is not int or not MIN_RESERVE_MIB <= value <= MAX_RESERVE_MIB:
        raise ValueError("Invalid resource reservation")
    with NamedTemporaryFile(dir=root, delete=False) as staged:
        temporary = Path(staged.name)
        try:
            staged.write(str(value).encode("ascii"))
            staged.flush()
            os.fsync(staged.fileno())
            temporary.replace(root / "resource-reserve")
        finally:
            temporary.unlink(missing_ok=True)


def admit(root):
    ram = snapshot(root)["ram"]
    if ram is None or ram["available"] < reserve_mib(root)*1024*1024:
        raise RuntimeError("Insufficient or unknown available memory")
