# NEXUS V1.2.8 R3c — Exact local embedding artifact preflight

2026-12-26. PR #152 (draft), branch `feature/v1.2.8-library-semantic`,
base `2268e8b91a0df29f9a06680280243dcbc246fdf1`,
parent `8a9b630a4c449b5d1ea7a26e532c623920d0b8ce`.
Launcher R3b: 957 passed, 1178 subtests passed in 32.06s; metadata
discovery PASS, no inference, no blob verification or production authority.

## Decisions and acceptance

- Select Nomic first: the exact V2 named tag and 708-byte manifest
  `0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f`
  matched Launcher metadata, with four descriptors totaling 274302450 bytes.
  Qwen3-embedding:0.6b reported manifest ValueError; the cause is unknown.
  Do not alter or relax its parser gate or activate it as fallback.
  No quality comparison has been established between these models.
- Pin every descriptor (type, digest, size) from the supplied Nomic discovery
  and the Ollama engine SHA-256 previously independently observed in V1.2.6
  R7b. Engine identity changes require review; no automatic repinning.
  The 512 MiB executable ceiling is a proposed preflight limit, not a memory
  budget or measured executable size. Full artifact bytes are checked twice
  with bounded chunk reads, GGUF and ELF magic, executable mode, regular file
  and non-following descendant opens. Hold read-only descriptors until the
  context exits; compare exact inode/size/time and rewalk paths and V2 tag
  on entry/exit. No raw blob content or private inventory is reported.
- These are sequential observed file identities, not immutable copies,
  signed provenance, a simultaneous snapshot or a proof of runtime safety.
  A successfully hashed executable does not independently pin shared libraries.
  Future native supervisor must hold these exact descriptors across read-only
  sandbox mounts, enforce cgroup caps, independently validate runtime/version,
  establish no external connectivity, and enforce Guardian STOP/cleanup.
  No native launcher or inference invocation is added in this step.
- New standalone preflight script requires an explicit canonical model directory
  and prints success only after the final rehash. No HTTP, daemon start,
  model download, generation, GPU use, production registration, database
  changes, or authorization grants. Existing R3a/R3b gates unchanged.

## Development evidence

Python 3.12.16 partial checkout. Compared four exact R3b dependency/checkpoint
Git blob hashes. Eight focused unittest cases passed, covering exact read-only
descriptors, close on success/failure, same-size tampering, absent blobs,
symlinks, FIFO, engine identity/mode, post-handoff replacement and rehash,
tag change, descriptor order, root policy and observed Nomic pins.
Regression: 54 modules, 520 cases, 519 passed, one skipped (full application
checkout unavailable), zero errors/failures, 21.884s. After final recheck
ordering refinement, eight focused cases passed again. Three pytest-only
scanner modules were excluded due to unavailable pytest; no dependencies
installed. Synthetic files only; actual model/engine hashing, full pytest,
native isolation, embeddings, tokenization, dimensions, ranking quality
and physical ext4 remain unexecuted here.

Next: Launcher full library pytest and
`timeout 120s /usr/bin/python scripts/qualify_library_semantic_artifacts.py --models-dir /var/lib/ollama`.
R3d prepare real bounded sandbox/resource preflight; R4 native synthetic
embedding and ranking quality only after those gates pass. No merge,
deployment, private data access or native inference authorized by this
checkpoint. Rollback: discard draft changes; no live state changes.
