#!/usr/bin/env python3
"""Read-only sample verification; selects at most one small root file."""
import argparse
import time
import resource
from pathlib import Path
from nexus.library_directory_page import scan_page
from nexus.library_verified_hash import verified_hash

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--uuid",required=True)
    p.add_argument("--mountpoint",required=True)
    args=p.parse_args()
    mount=Path(args.mountpoint)
    if not mount.is_absolute() or mount==Path("/"):
        raise SystemExit("Unsafe mountpoint")
    budget=64*1024*1024
    start=time.monotonic()
    page=scan_page(args.uuid,str(mount),b"",None,cancelled=lambda:False,limit=256,timeout_seconds=60)
    entry=next((e for e in page.entries if 0<e.size<=budget),None)
    if entry is None:
        print("R7_PHYSICAL_HASH=SKIP_NO_ELIGIBLE_ROOT_FILE")
        return 2
    result=verified_hash(args.uuid,str(mount),entry,cancelled=lambda:False,max_bytes=budget,timeout_seconds=60)
    if result.status!="complete" or result.size!=entry.size or not result.sha256:
        raise SystemExit("R7_PHYSICAL_HASH=FAIL")
    print("bytes_verified="+str(result.size))
    print("elapsed_seconds="+str(round(time.monotonic()-start,3)))
    print("peak_rss_kib="+str(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
    print("R7_PHYSICAL_HASH=PASS")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
