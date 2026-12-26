# V1.2.6 R3 — Generated-only FFprobe/FFmpeg qualification

Parent 7d2a28eda313f6c115c7f9c3300f8aea90ad0ac0, PR #150 draft.
R2 Launcher: 801 tests, 746 subtests passed, 26.00s.
Physical storage acceptance of the R2 store remains pending.
No master merge, dependency installation, production activation, user
media input, external network or upload authorized.

R3 is a narrow executable capability test, not a general-purpose
untrusted media reader. Fixed Python-generated two seconds of mono
16 kHz signed 16-bit PCM silence (32000 samples), two original text
cues, canonical SRT; no music, downloaded or private asset. Create
new private empty scratch, mux WAV + SRT in Matroska losslessly,
FFprobe strict bounded JSON stream and container profile, extract
PCM and SRT via stdout. Exact PCM bytes, cue identity/timestamps/text,
source WAV/SRT and generated container SHA-256 and inode stamps
rechecked. Container SHA may vary between runs due to mux metadata;
no fixed container hash asserted. FFprobe versions may include empty
program/stream-group arrays; nonempty or unknown fields fail closed.
No auto-language detection, semantic translation, transcription or
sidecar publication. No path/URL/codec option from a user or model.

Absolute local FFmpeg/FFprobe executable paths, no shell, stdin closed,
minimal environment, protocol whitelist file/pipe, explicit formats
and mapped streams, one thread option, 16 MiB max single allocation,
bounded probe/analyze parameters, fixture max 2 MiB, independent
stdout/diagnostics budgets and 15-second operation deadline, process
group kill and wait on errors/cancel/timeout. Native diagnostics not
printed. Generated exact bytes only; silence is not transcription
quality evidence. Hard filesystem/CPU/memory/PID bounds and actual
namespace depend on the separate Launcher qualification. No
production grants; existing library_media_ boundary unchanged.

scripts/qualify_library_media_tools.py default: regular user transient
systemd service, no reuse/replacement, check exact invocation and
manager/kernel cgroup policy (768 MiB, swap 0, CPU 50%, tasks 64,
120s RuntimeMaxSec, NoNewPrivileges, group kill), launch rootless
bubblewrap in same cgroup. Explicit user/net/all unshare, further
userns disabled, cap drop, private /proc and /dev, 32 MiB tmpfs,
fixed read-only /usr and three library code files plus worker script.
No host home, /run/user or sys bind; host-only generated private
decoy inaccessible inside, unchanged afterward. Worker checks netns
identity, loopback-only interface inventory, no capabilities, NNP.
RLIMIT_FSIZE 4 MiB/core 0; check actual output, children reaped,
cgroup counters and collection. No physical target writes. Separate
--fixture-only does not claim isolation or cgroup acceptance and
never accepts external input.

Development: actual FFmpeg/FFprobe 7.1.6, generated mux/probe/extract
passed. PCM SHA256 4f7988030a00d082fe445e00a2ac5dab502300ff1b80e8592dd569867b60ef74,
subtitle SHA256 1cfc8d94ad1f5290e6e158270b11df6a78b5b2809de8e003d341bd5e8900e084.
Initial strict probe refused empty program/group arrays; corrected with
explicit empty-only allowance. Actual bwrap attempt after explicit
--unshare-user correction failed at loopback NETLINK_ROUTE socket
(Operation not permitted). No sandbox/manager attestation in cloud.
Six focused unittest methods passed, including real local native
test and synthetic process substitutes for stream overflow, timeout,
failure/reaping; changed Python files compiled. Launcher default
qualification and full pytest plus CI pending.

Partial development regression: 34 unittest modules, 362 collected,
361 passed, one skipped (full Foundation app unavailable), 18.400s.
Three pytest-only modules excluded as before. Six focused methods also
passed on Python 3.13. No real Launcher hardware resource claim yet.
