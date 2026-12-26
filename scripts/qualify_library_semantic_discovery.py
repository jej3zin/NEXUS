#!/usr/bin/env python3
"""Read-only embedding inventory and V2 manifest metadata; no native model load."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"apps/backend"))
from qualify_library_media_translation import PORTS, read_metadata
from nexus import library_knowledge_semantic_ollama as wire
from nexus import library_media_translation_artifacts as artifacts


def selected_models(tags):
    if type(tags) is not dict or type(tags.get("models")) is not list:
        raise ValueError("Invalid embedding model inventory")
    records=[]
    for name,prefix in wire.CANDIDATES.items():
        rows=[row for row in tags["models"] if type(row) is dict and row.get("name")==name]
        if not rows:
            continue
        if len(rows)!=1:
            raise ValueError("Ambiguous embedding model tag")
        digest,size=rows[0].get("digest"),rows[0].get("size")
        if (type(digest) is not str or not re.fullmatch(r"[0-9a-f]{64}",digest)
                or not digest.startswith(prefix) or type(size) is not int
                or not 0<size<=wire.MAX_BUNDLE_BYTES):
            raise ValueError("Embedding tag identity or budget differs from observed candidate")
        records.append(dict(model=name,manifest_digest_claim=digest,size_bytes_claim=size))
    return records


def inspect_manifest(root, record):
    """Check only exact V2 tag and manifest bytes, never follow tag or open weights."""
    name,digest=record["model"],record["manifest_digest_claim"]
    if (type(name) is not str or name not in wire.CANDIDATES or type(digest) is not str
            or not digest.startswith(wire.CANDIDATES[name])):
        raise ValueError("Unrecognized embedding candidate")
    artifacts.manifest_relative(digest)
    model,tag=name.split(":")
    relative=f"manifests-v2/ollama.com/library/{model}/{tag}"
    root=Path(root)
    if not root.is_absolute() or root==Path("/") or root.resolve(strict=True)!=root:
        raise ValueError("Expected explicit canonical model directory")
    with ExitStack() as stack:
        root_fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        stack.callback(os.close,root_fd)
        parent,name=artifacts._parent(root_fd,relative,stack)
        identity=artifacts._tag_identity(parent,name,digest)
        fd=artifacts._open(root_fd,artifacts.manifest_relative(digest),stack)
        stamp=artifacts.stamp(fd)
        if not 0<stamp[2]<=artifacts.MAX_METADATA:
            raise ValueError("Manifest size exceeds budget")
        raw=os.pread(fd,stamp[2],0)
        layers=artifacts.descriptors(raw,expected_digest=digest)
        total=sum(size for _,_,size in layers)
        if (total>wire.MAX_BUNDLE_BYTES or artifacts.stamp(fd)!=stamp
                or artifacts._tag_identity(parent,name,digest)!=identity):
            raise ValueError("Manifest identity changed or declared bundle exceeds budget")
        # Rewalk the fixed tag path, not just the old pinned parent.
        current,tail=artifacts._parent(root_fd,relative,stack)
        if artifacts._tag_identity(current,tail,digest)!=identity:
            raise ValueError("Embedding manifest tag changed")
        latest_fd=artifacts._open(root_fd,artifacts.manifest_relative(digest),stack)
        if artifacts.stamp(latest_fd)!=stamp:
            raise ValueError("Embedding manifest blob changed")
        return dict(manifest_verified=True,manifest_sha256=sha256(raw).hexdigest(),
                    declared_bundle_bytes=total, manifest_bytes=len(raw),
                    layers=[dict(media_type=kind,sha256=h,size_bytes_claim=size) for kind,h,size in layers],
                    blobs_verified=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,choices=PORTS)
    p.add_argument("--models-dir",type=Path)
    args=p.parse_args()
    found=[]
    for port in (args.port,) if args.port else PORTS:
        try:
            version=read_metadata(port,"/api/version").get("version")
            if type(version) is not str or not re.fullmatch(r"[0-9A-Za-z.+-]{1,64}",version):
                raise ValueError("Unexpected version")
            rows=selected_models(read_metadata(port,"/api/tags"))
        except (OSError,ValueError,AttributeError,http.client.HTTPException,RecursionError):
            print(f"Loopback port {port}: candidates not confirmed",flush=True)
            continue
        for row in rows:
            row.update(port=port,version=version,manifest_verified=False,blobs_verified=False)
            if args.models_dir:
                try:
                    row.update(inspect_manifest(args.models_dir,row))
                except (OSError,ValueError,RecursionError) as exc:
                    # No path, payload, private model inventory or exception text.
                    row["manifest_error_type"]=type(exc).__name__
            found.append(row)
    print(json.dumps(dict(candidates=found,ollama=shutil.which("ollama"),bwrap=shutil.which("bwrap"),
                          inference_executed=False,artifacts_verified=False,production_qualified=False),indent=2))
    if not found or (args.models_dir and not any(x["manifest_verified"] for x in found)):
        raise SystemExit(1)
    print("=== V1.2.8 R3b EMBEDDING DISCOVERY COMPLETE (NOT QUALIFIED) ===")


if __name__=="__main__":
    main()
