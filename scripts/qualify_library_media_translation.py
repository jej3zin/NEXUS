#!/usr/bin/env python3
"""Read-only local Ollama discovery; no model load, pull or qualification."""
import argparse
from contextlib import closing
import http.client
import json
from pathlib import Path
import re
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/backend"))
from nexus.library_media_translation_ollama import MODEL, MODEL_ID_PREFIX
from nexus.library_media_translation import _unique

PORTS = (11434, 11435)
MAX_METADATA = 1024 * 1024


def read_metadata(port, path):
    if port not in PORTS or path not in ("/api/version", "/api/tags"):
        raise ValueError("Unsupported discovery endpoint")
    # Direct numeric loopback, no environment proxy, redirects or credentials.
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=3)) as conn:
        conn.request("GET", path, headers={"Accept": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Unexpected discovery HTTP status")
        raw = response.read(MAX_METADATA + 1)
        if len(raw) > MAX_METADATA:
            raise ValueError("Discovery metadata exceeds budget")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)


def selected_model(tags):
    if type(tags) is not dict or type(tags.get("models")) is not list:
        raise ValueError("Unexpected model inventory")
    entries = [row for row in tags["models"] if type(row) is dict
               and row.get("name") == MODEL]
    if len(entries) != 1:
        raise ValueError("Expected one exact local candidate")
    entry = entries[0]
    digest = entry.get("digest")
    size = entry.get("size")
    if (type(digest) is not str or not re.fullmatch(r"[a-f0-9]{64}", digest)
            or not digest.startswith(MODEL_ID_PREFIX)
            or type(size) is not int or not 0 < size <= 8*1024**3):
        raise ValueError("Candidate identity differs from Launcher observation")
    return {"model": MODEL, "manifest_digest_claim": digest, "size_bytes_claim": size}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, choices=PORTS)
    args = parser.parse_args()
    found = []
    for port in (args.port,) if args.port else PORTS:
        try:
            version = read_metadata(port, "/api/version").get("version")
            if type(version) is not str or not re.fullmatch(r"[0-9A-Za-z.+-]{1,64}", version):
                raise ValueError("Unexpected version")
            record = selected_model(read_metadata(port, "/api/tags"))
            record.update(port=port, version=version)
            found.append(record)
        except (OSError, ValueError, AttributeError, http.client.HTTPException, RecursionError):
            print(f"Loopback port {port}: candidate not confirmed", flush=True)
    print(json.dumps({"candidates": found, "ollama": shutil.which("ollama"),
                      "llama_cli": shutil.which("llama-cli"),
                      "bwrap": shutil.which("bwrap"),
                      "inference_executed": False, "artifacts_verified": False,
                      "production_qualified": False}, indent=2))
    if not found:
        raise SystemExit(1)
    print("=== R5b LOCAL MODEL DISCOVERY COMPLETE (NOT QUALIFIED) ===")


if __name__ == "__main__":
    main()
