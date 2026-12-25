# R4.41 — Conservative analysis coverage (25/12/2026)

PR #147; parent 7f70e4107caa5403548b0dde292630803aa09ea8. Scope: internal qualification only.

## Physical evidence at parent
- R4.40a: all three pinned CVDs verified in bwrap, harmless input suspicious, ClamAV 1.5.5, verification 9.168s / peak 391.4M, scan 34.833s / peak 1G; no swap reported for either service.
- R4.40b: EICAR detected, same CVD manifest 5582e05cc1e8cd4380ffbb2425f6c3fe441def22297f39956a1aa249b3fefe82.
- R4.40c: interruption after cancellation, no residual scanner service listed and admission available. Exact phase not established.

## Implementation
- Isolated qualification command explicitly enables heuristic, encrypted and broken executable alerts, retaining existing limits and max-exceeded alert. The ClamAV manual (https://man.archlinux.org/man/extra/clamav/clamscan.1.en) documents alert-exceeds-max for file size, scan size and recursion; it does not establish that all configured limits (including file count) always generate alerts.
- New internal CoverageAssessment and bounded enum reasons: explicit encrypted/broken/limit/heuristic/PUA alerts, unsupported-format diagnostics, warnings of incomplete analysis, malformed report, scanner error, zero scans, signature detection, no detection with unproven coverage.
- Rejects missing/duplicate/malformed summary fields, ambiguous stdin statuses, contradictory counts, invalid encodings/control sequences and oversized reports. Requires a positive engine signature count and one matching summary. PUA/heuristic reports remain suspicious rather than detected. If scanner reports a warning alongside a detection, report is conservatively suspicious instead of treating the result as an unqualified signature match.
- No automatic CLEAN for any output, even valid exit zero and OK. ClamAV does not prove complete format or container coverage; only explicit unsupported-format diagnostics are recognized. Hidden skips remain possible, so lack of a diagnostic cannot promote evidence.
- CoverageReason is an internal diagnostic, not persisted in the current evidence schema. No schema migration, production route, release grant, or activation. Evidence still stores conservative verdict, engine and pinned signature identities.

## Development evidence
7 coverage + 8 signature/transport + 14 executor + 7 admission tests = 36 PASS. Compileall PASS. Coverage tests exercise synthetic results modeled on real output; physical encrypted and reduced-budget fixtures still required, plus parser regression on a recognized signature. Complete pytest suite and CI not claimed.

## Next gate
Verify physically the new command with ClamAV 1.5.5: password-protected archive, benign archive exceeding a deliberately reduced test-only limit, and EICAR regression; confirm no CLEAN, matching manifest, service cleanup. Alert coverage is not a guarantee for arbitrary formats. Afterwards R4.42 supervised admission recovery.
