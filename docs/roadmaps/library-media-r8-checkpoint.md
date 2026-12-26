# V1.2.6 R8 — Frozen experimental candidate, final regression and audit

## Independent R7b Launcher evidence (physical ext4)
Owner explicitly consented to the physical fixture and reported PASS
for dfebc3aef9c55ea933c77f1eb55b3e0b4e4de9a5 on 2026-12-26.
875 passed, 923 subtests in 30.89s. Real dedicated user service,
exact 5 GiB RAM / 100% one CPU / zero swap / 96 tasks, exact model
manifest and all referenced digests, separate loopback sandbox,
no GPU or capabilities; first batch committed, STOP after second
request send, no partial receipt, DB reopened, only missing batch
resumed. Physical ext4 original bytes/inode/timestamps preserved.
Missing independent review approval denied; exact synthetic reference
decisions, separate approvals, immutable schema-2 sidecar inspected
and Guardian audit present. Synthetic evidence retained in new
private directories; no automatic removal, no production data.
Engine/model unchanged, no ceiling/OOM event or descendants;
systemd unit and cgroup collected.

- Model manifest SHA-256:
  0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0
- Engine SHA-256:
  92e85c8012ef899c95982303044976c131c238a85374e587c1b75dd4008b5af3
- Source SHA-256:
  f49ad2cd99ff4fe40b22b21c68d27e9d70ae06c45a39ff6dddbeb3aa3f2828c7
- Plan SHA-256:
  4c12f62185fe28cf4d08047212727d5aa6dbf2756ce9a885bcfa41070410c548
- Ordered wire digests:
  60368a03d31d430a206f1e6eaa9b912d8c3edb390dc6e5713592ce31312e0478
  240644060e0e5e2e514c993b8f1e369228fdbe4fc08c59f888302b57e78ad5da
- Ordered envelope digests:
  634ee57cdea2bcf0e887230a975e57ec8f7638e294830436d92708683ebbc8d0
  97ed28234c329927610c06fddde7891a7fb8bf230499107d0ff640a54c23bfe2
- Machine candidate identity:
  2b528f68e014644de82901478b9dadc5d5360f46357ad1ae68821160717b5dce
- Machine output SHA-256:
  349972adf1c895774f6121b050911b315ff099f121de533e3aeb15eb6d1839eb
- Reviewed evidence SHA-256:
  740ba99354a13a900ea1154f92abf801ba176e6681a3c7b7d91cfae78a430422
- Reviewed output SHA-256:
  efe960b9fd8ec97bbd2b599e9b7e94ed9748b45bb6e192c17c843b1bb2139c44
- Version/manifest SHA-256:
  5f0bfc70da249d486e35fa6503cf2582d681fc79c63f47c6622666c1f94e51f5
- Physical service wall 213.393s (systemd 213.769s), job CPU
  182816679us, peak 4437086208 bytes (~4.13 GiB), 30 tasks,
  zero swap, 1659 throttled periods, throttled_usec 162020279.

The original third cue "Alice reads the book." again came back
"Alice leu o livro." (past instead of present) with zero advisory
flags. Explicit reference corrected only index 3 to
"Alice lê o livro." The other four fixed outputs matched reference.
This is evidence of exact reviewed synthetic SRT handoff, NOT general
semantic qualification or an actual human-review UI. Output remains
review_required=true, production_qualified=false.

## Scope and audit before final full regression
- R1 bounded SRT subset: PASS, no arbitrary subtitle formats.
- R2 guarded immutable sidecars: PASS.
- R3 native FFmpeg/FFprobe synthetic extraction: PASS; not real
  media ingestion or arbitrary container/dubbing support.
- R4 automatic multilingual ASR: **NOT QUALIFIED**. Tiny and Base Q8_0
  failed Portuguese detection/word error gates. Explicit known-PT Base
  passed first fixture (4/20 errors), failed distinct fixture (9/20).
  Preserve failure evidence, no automatic transcription/default ASR.
- R5 native offline translation: synthetic structure/resources PASS;
  semantic review mandatory, no general model quality claim.
- R6 persistent checkpoints, exclusive worker and real sandbox
  STOP/resume: PASS; cooperative trust and bounded fixture profile.
- R7 reviewed native translation to physical ext4: PASS for authored
  synthetic SRT and exact reference decisions, no real user content.
- All prior V1.2.5 acquisition/quarantine/seeding gates preserved.
  No new default grants, public runtime endpoint, active service,
  automatic real download/upload, speech synthesis or playback.

GitHub PR #150 compared at R7b head against master
34b2cfd4b620e77319e909ac821961e8421cc6ef: 18 commits ahead,
0 behind, 48 changed files. 47 added files in media modules,
tests, scripts and checkpoint docs; only preexisting file modified
is test_library_acquisition_boundary.py (strengthened dormant
media boundary). No production routes, default policy, frontend,
dependency/lockfiles or existing acquisition implementation modified.
At this observation NEXUS validation workflow succeeded; Foundation
workflow in progress. No claim of green final CI until exact
frozen head checked. This R8 checkpoint is documentation only.
No production migration or release, PR stays draft; no master merge
without explicit owner authorization after final regression and CI.

## Next required acceptance
Read-only recheck retained physical source, reviewed sidecar,
manifest and exact ordered checkpoint SHA identities. Full backend
pytest under fresh temporary HOME/XDG dirs, no production DB/settings
or native opt-in gates enabled; report passes, skips, warnings,
subtests and exact SHA. Existing opt-in native tests intentionally
separate. Full Foundation CI/checks verify final exact head; then
return explicit integration decision to owner. No model inference
rerun needed for this stage. If any gate fails, retain draft and
diagnose without broadening authority. A release may be described
only as experimental reviewed SRT translation/derivatives, not
complete speech/transcription support.
