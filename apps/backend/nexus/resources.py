import os
import shutil
from pathlib import Path
import subprocess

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
