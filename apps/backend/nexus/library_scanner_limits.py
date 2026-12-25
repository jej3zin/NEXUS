"""Policy validation only. Enforcement requires an isolated runner."""
from dataclasses import dataclass

@dataclass(frozen=True)
class ScannerLimits:
    memory_bytes: int = 2 * 1024**3
    cpu_percent: int = 50
    timeout_seconds: int = 120
    max_file_bytes: int = 64 * 1024**2
    max_expanded_bytes: int = 256 * 1024**2
    max_archive_depth: int = 8
    max_archive_files: int = 1000
    network: bool = False

    def __post_init__(self):
        bounds={
            "memory_bytes":(256*1024**2,4*1024**3),
            "cpu_percent":(1,100),
            "timeout_seconds":(1,600),
            "max_file_bytes":(1,1024**3),
            "max_expanded_bytes":(1,2*1024**3),
            "max_archive_depth":(1,16),
            "max_archive_files":(1,10000),
        }
        for name,(minimum,maximum) in bounds.items():
            value=getattr(self,name)
            if type(value) is not int or not minimum<=value<=maximum:
                raise ValueError("Invalid scanner limit: "+name)
        if self.max_expanded_bytes<self.max_file_bytes:
            raise ValueError("Expanded budget smaller than file budget")
        if self.network is not False:
            raise ValueError("Scanner network access prohibited")
