# NEXUS V1.2.8 R3b — Dormant Ollama embedding wire and metadata discovery

2026-12-26. Draft PR #152, branch `feature/v1.2.8-library-semantic`,
master base `2268e8b91a0df29f9a06680280243dcbc246fdf1`.
Parent `6dac2557bb0b96884e3d0571de50b887126cb949`.
Launcher R3a: 952 passed, 1160 subtests passed, 38.00 s, PASS.

## Scope and security

- Pure, unregistered `library_knowledge_semantic_ollama.py` adapts the
  existing guarded fixture input to one exact Ollama /api/embed wire body.
  It binds existing plan/request identity and wire SHA-256, accepts only a
  bounded single-vector response with exact model tag and dimension,
  finite vector, positive bounded prompt token claim and no duplicate JSON
  keys. No I/O, retry, remote access, production import, persistent vector
  index or permission change.
- Explicit truncate=false, context at most 4096, no dimension override,
  CPU-only intent (num_gpu=0, num_thread=2), keep_alive=0s; 32 KiB wire
  and 128 KiB response limits. Reference: https://docs.ollama.com/api/embed.
  These are request constraints, not proof of actual CPU, tokenizer or
  resource enforcement. Server token counts are claims, not independent
  tokenization evidence; exact profile and model dimension remain pending.
- Metadata-only discovery script reuses bounded loopback GET /api/version
  and /api/tags on ports 11434 and 11435. It selects only the previously
  observed Launcher tags nomic-embed-text:latest (0a109f422b47, 274 MB)
  and qwen3-embedding:0.6b (ac6da0dfba84, 639 MB). Both require a complete
  digest matching the observed prefix and a declared bundle <=1 GiB.
  These prefixes are historical inventory observations, not trusted pins.
- With explicit canonical models directory, read fixed V2 tag symlink
  metadata and exact content-addressed manifest only. Revalidate tags and
  manifest inode; reject unknown or malformed descriptor formats, changed
  identity, oversized manifest/bundle, nonregular artifact or unsafe
  symlink. Report declared blob digests/sizes, not blob verification.
  No weights opened, no model process started, no external API, no download.
  Manifest status is an exact observed metadata snapshot, not a durable
  artifact attestation or proof of an authorized model.
- Discovery is unsuccessful if no candidate is confirmed or, when a model
  directory is supplied, no manifest is confirmed. Unexpected installed
  manifest formats must remain denied until separately reviewed.
  No full-artifact qualification or inference authority from discovery.

## Development evidence

Python 3.12.16 partial checkout. Five dependency/checkpoint Git blob hashes
matched the exact R3a parent. Five focused unittest cases passed, including
rejection cases for wire identity, response shape, tokens, model tag,
metadata mismatch, symlinks, FIFO and proof that weight files need not exist
for manifest-only discovery. Regression: 53 modules, 512 cases, 511 passed,
one skip (full app checkout unavailable), no errors/failures, 21.923 s.
Three pytest-only scanner modules excluded because pytest is unavailable;
no dependencies installed. After manifest inode rewalk tightening, all five
focused tests reran successfully. Full Launcher pytest and real metadata
discovery remain pending; no real inference or native test was executed.

## Next gate

R3b Launcher full library pytest and metadata-only discovery using
`--models-dir /var/lib/ollama`. Then R3c pin exact reviewed model and engine
identities (all blob bytes), build isolated native resource admission,
establish actual dimension/token handling and verify cleanup/STOP before
native synthetic inference qualification. Do not relax R3a Guardian,
provenance, budget, lease, cancellation, class separation or default-deny
gates. No master merge, production activation or private knowledge access.
Rollback: discard draft changes; no migrations or live side effects.
