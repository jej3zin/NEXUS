#!/usr/bin/env python3
"""Hash exact local embedding artifacts; never load or execute a model."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"apps/backend"))
from nexus import library_knowledge_semantic_artifacts as pinned


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models-dir", required=True, type=Path)
    args = parser.parse_args()
    with pinned.pinned_bundle(args.models_dir) as bundle:
        evidence = dict(model=pinned.MODEL, manifest_sha256=pinned.DIGEST,
                        engine_sha256=bundle.engine.sha256,
                        engine_bytes=bundle.engine.identity[2],
                        artifacts=[dict(sha256=x.sha256, bytes=x.identity[2])
                                   for x in bundle.artifacts],
                        inference_executed=False, runtime_qualified=False,
                        production_qualified=False)
    # No success evidence until the exit rehash and path checks complete.
    print(json.dumps(evidence | dict(artifacts_verified=True), indent=2))
    print("=== V1.2.8 R3c EXACT ARTIFACT PASS (NO INFERENCE) ===")


if __name__ == "__main__":
    main()
