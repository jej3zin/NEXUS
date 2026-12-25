# R7c — Linux seal ABI compatibility (25/12/2026)

Parent: 5e3c31e236ef1f6fbf13c4d947517fbb24f482dc. PR #147; internal qualification only.

## Acceptance evidence
- R6a: 63 targeted tests passed on Launcher.
- R7a: real pinned ClamAV signatures and Guardian workflow on Launcher passed (benign suspicious, EICAR detected, review/release blocked, actual revocation during scan, no evidence publication, interrupted-state recovery, preserved source and object bytes, clean advisory audit, idle scanner).
- R7b: full library pytest on the Python 3.12.16 virtual environment reported 24 failed, 484 passed, 29 subtests passed. All failures arose from optional fcntl seal constants missing in this Python build (including an unavailable verdict instead of error for unsealed input).

## Correction
Use the Linux UAPI values for F_ADD_SEALS/F_GET_SEALS and all four required seals when Python does not expose the constants. Reject conflicting exported values and non-Linux platforms; kernel failures and insufficient readback fail closed. Apply consistently to candidate, CVD snapshot, transport, executor and standalone isolated receiver. No monkeypatching of fcntl, no disk fallback, no relaxation of any seal. The receiver receives only fixed trusted ABI constants as part of its existing fixed source, not from candidate input.
Reference: Linux include/uapi/linux/fcntl.h and include/uapi/asm-generic/fcntl.h.

## Development validation
69 targeted unittest tests passed on Python 3.12.16 (actually missing F_SEAL_WRITE); the same 69 passed on Python 3.13.5 (exports the constants). Six added tests cover actual kernel readback, all four seals, denied write/shrink/grow/writable mmap, regular-file refusal, partial readback, syscall failure, conflicting ABI and non-Linux. Existing real subprocess receiver test now asserts all seals on each CVD and candidate descriptor. Full pytest and real systemd/ClamAV workflow at the new revision remain pending on Launcher; pytest unavailable in development environment.

No positive CLEAN, actual release, production route or change to Guardian permissions. Master unchanged. Before integration, rerun full library regression and real pinned scanner workflow using the Python 3.12.16 virtual environment, followed by CI review.
