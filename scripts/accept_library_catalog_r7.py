#!/usr/bin/env python3
"""Run from an isolated checkout with PYTHONPATH=apps/backend."""
import argparse
import resource
import time
from pathlib import Path
from nexus.library_volumes import inspect_volume
from nexus.library_directory_page import scan_page

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--uuid",required=True)
    parser.add_argument("--mountpoint",required=True)
    args=parser.parse_args()
    mount=Path(args.mountpoint)
    if not mount.is_absolute() or mount==Path("/"):
        raise SystemExit("Unsafe mountpoint")
    start=time.monotonic()
    observation=inspect_volume(args.uuid,str(mount))
    print("volume_status="+observation["status"])
    if observation["status"]!="available":
        raise SystemExit("Volume unavailable")
    page=scan_page(args.uuid,str(mount),b"",None,cancelled=lambda:False,limit=256,timeout_seconds=60)
    print("regular_files="+str(len(page.entries)))
    print("directories="+str(len(page.children)))
    print("more_pages="+str(page.cursor is not None))
    print("elapsed_seconds="+str(round(time.monotonic()-start,3)))
    print("peak_rss_kib="+str(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
    print("R7_PHYSICAL_PAGE=PASS")

if __name__=="__main__":
    main()
