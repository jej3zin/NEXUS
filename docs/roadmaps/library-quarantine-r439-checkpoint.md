# R4.39 — Transport for pinned signatures (25/12/2026)

PR #147, parent 4763bdb7e241fe81b55e1fd5803caafd0afe5114. No activation, merge or production policy change.

## Physical evidence
- R4.38a: six unit tests passed; real candidate returned error/unverified.
- R4.38b: six sealed signature inputs captured successfully, versions 63/28221/339, manifest 5582e05cc1e8cd4380ffbb2425f6c3fe441def22297f39956a1aa249b3fefe82.
- R4.38c: systemd service exited 1; bwrap reported permission denied for controller /proc/PID/fd/FD. Capture was not the failing step. Do not weaken kernel restrictions.

## Correction
- No cross-process /proc descriptor paths. Capture stores local descriptor numbers only. Controller builds a sealed bounded stream containing the six exact files and (scan only) the candidate, and sends it via existing systemd-run --pipe stdin.
- Fixed service-side Python receiver (-I -S) bounds lengths, copies bytes to new sealed memfds, checks ordered manifest SHA-256, checks candidate size/hash and rejects trailing bytes before exec. It does not parse CVDs or execute candidate content. Verify phase has zero candidate bytes.
- Bubblewrap receives service-owned inherited descriptors via --ro-bind-data and remounts the signature tmpfs read-only before invoking sigtool/clamscan. No live database bind, no additional host path, no sudo or ptrace change. Documentation for option semantics: local bwrap --help (checked in development environment).
- Both stages use the same source signature snapshot and digest. Verification gates scan; existing unit admission, cgroup limits and cleanup stay in force. No CLEAN or release authorization.
- Transport bundle bound: 256 MiB signatures + 64 MiB candidate; one bundle per phase, sealed capture remains alive during both. There is temporary additional memory usage; receiver and sandbox are covered by the existing 2 GiB service cap, controller copies are not under that cgroup. Transport creation has a 30 s deadline per phase. Independent service runtime limits remain 120 s each; not a whole-pipeline 120 s limit.

## Development tests
8 signature/transport + 14 executor + 7 admission tests = 29 PASS. Real separate Python receiver and sealed descriptors used in regression test, with a harmless substitute for final bwrap to inspect transferred inputs. Corruption of either payload, truncation, trailing bytes and cancellation rejected. Compileall PASS. Local bwrap namespace test failed with NETLINK_ROUTE permission denied in the development environment; real Linux bwrap/systemd/ClamAV qualification still pending. Complete pytest suite not run here.

## Next gate
Run qualification on the user's Linux using the actual systemd, bwrap and ClamAV. Require real verification, benign suspicious, EICAR detected, same manifest across unchanged bases; verify cleanup, cancel and resource peak before considering next gate. Keep production disabled.
