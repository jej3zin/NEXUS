# Developer R2b — production retry path regression and freeze

2026-12-27 BRT. PR #153, parent bfb44913f7994ae9c6feab42da23329c8a34997d.
Base 283a0d68f0e496e9eee64c21baf9efa3f3e2db1d. No merge or release
activation authorized by this record.

## Launcher R2a passed (owner log)

106 passed, one Starlette deprecation warning, 50.81s. Actual local
qwen2.5-coder:3b pinned to full digest
f72c60cabf6237b07f6e632b2c48d533cef25eda2efbd34bed21c5e9c01e6225.
Estimated admission RAM 2865 MiB (not measured peak). First response
was an empty edit, 3200.47 ms, digest
d4455a0831bada2fd4f8c650736d210e98ce297b08225a642ac000e3dfa4b649;
correctly refused and classified no_edits. Owner separately confirmed
one retry, which produced a valid exact replacement in 3773.76 ms,
response digest 1e3daa2e6f40580a43dafcaae16f59db61bfe57a591ac24e6f380b4e44018dc6.
Proposal fc5df1444fe3ea1f857d502802fbf842080c4b0c0f393f353002fa2cfb5d9705;
patch 3fc0c363b17c2ab8feaf1dfe600413d4f51f52e11cb870ab6fcd7f70beccf4f7.

Native baseline 1/5 passed, commit 65a21bc0ec915be622ce4b67d719da3327312d0c,
run 72b4e519-34cb-4979-8232-6d2db93ce2d7, log SHA-256
d060da4062f11dcc289d7e7a970ef16afa5f021a79a0d30aa25bd578bf9655b5.
Native candidate 5/5 passed, commit 9f3d09be72ba2bde064d3b47873732fe57576b0f,
run a9c3f274-f56b-4404-aa12-fccb1bdfe27c, log SHA-256
6273232de4d3ef7acd4ecafa5c86beeeb974f56586b21089a2990b3f72facbe6.
Trusted test digest d6d56ad0b4772ad625b2cab8cc0d8b423a6fe2584219e7b89c392b92080ea98e.
Actual execution in disposable profile, review required, integration
forbidden. Existing offline sandbox control separately passed in R2.
No general autonomy or unattended production execution claim.

## R2b scope and next gate

The existing Local CI cognitive bridge already supports supervised
single retry with an approved experience, pending rejection observation,
fresh consent, exact scope recheck, and durable retry receipts. Reuse it:
the new no_edits reason can flow through this existing retry path. Add
five regression cases to the existing controller test, using synthetic
model responses: recovery, two empty responses, refusal, model profile
change, disabled retry. Check pending observations and output hashes,
two distinct observations on repeated failure, and zero candidate
publication on all negative cases. No policy relaxation, no controller
implementation copied from test helpers, no new runtime change.

Development: exact existing test blob verified; syntax compilation passed.
No pytest or complete backend in this partial workspace; five new cases
and full backend regression pending on Launcher. Existing R2a live
acceptance stays valid because R2b touches only test/docs. No repetition
of live model or native sandbox needed before broader regression.
After independent acceptance and owner-authorized merge, next useful
preflight is existing full-stack cognitive diagnostic/functional memory
controller (requires adequate disk and all offline build caches).
No automatic memory approval, upload, downloads, or installation.
