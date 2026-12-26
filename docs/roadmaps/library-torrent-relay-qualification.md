# Native torrent relay qualification

Status: experimental, production disabled.

Physical diagnostics on libtorrent 2.1.3 expose encryption, TCP, uTP and proxy settings. They do not establish a download-only guarantee. Earlier negative control observed unauthorized payload upload.

## Admission criteria

- Isolated network namespace, no external interfaces or alternate engine network route.
- Plaintext v1 protocol only for this experimental profile; no uTP, DHT, LSD, trackers, web seeds or extensions.
- Independent mediation of every outgoing peer stream. Anonymous Unix fixture sockets alone do not establish this topology.
- Validate handshake and framing, reject payload messages, malformed frames and unsupported extensions.
- Bind job, source, peer, policy and Guardian epoch before production admission.
- Verify cancellation, deadlines, budgets, concurrent worker exclusion and teardown.
- Positive synthetic download and negative upload controls, including partially downloaded and complete content.
- Verify exact payload hash and original preservation.

Native handshake reserved bits and legitimate availability messages may be incompatible with the current strict filter. Do not relax it without independent review and tests. Encryption-disabled settings are not an isolation boundary.

## Fallback

If native compatibility cannot be qualified, retain the native engine as disabled for download-only acquisition. Continue the existing bounded R5a protocol implementation and evaluate interoperability separately. No automatic fallback to an unmediated native connection.

The current Guardian wrapper is a fixture gate, not a production job authorization. Its cancellation is cooperative and cannot recall kernel-buffered bytes. No new permission defaults, external connectivity, production installation or redistribution authorization are introduced by this checkpoint.

R11 adds a separate, bounded native-fixture profile and an operator acceptance
script; the default strict profile remains unchanged. See
[library-acquisition-r5e-r11-checkpoint.md](library-acquisition-r5e-r11-checkpoint.md)
for evidence, namespace invocation and outstanding native tests.

R12 adds a paired positive/negative native upload challenge for partially and
fully available synthetic content; see
[library-acquisition-r5e-r12-checkpoint.md](library-acquisition-r5e-r12-checkpoint.md).
The positive control is isolated and is not an available runtime fallback.

R13 adds a Guardian-revoked partial download and a fresh, disk-rechecked
native session with missing-piece-only requests. See
[library-acquisition-r5e-r13-checkpoint.md](library-acquisition-r5e-r13-checkpoint.md).
It deliberately does not trust or qualify crash recovery through fast-resume
metadata, and it does not establish production isolation.

R14 separates the native fixture in a rootless inner bubblewrap network
namespace from an outer Guardian relay, with live synthetic TCP/UDP/Unix
decoys to test bypass resistance. See
[library-acquisition-r5e-r14-checkpoint.md](library-acquisition-r5e-r14-checkpoint.md).
The trial remains offline and does not qualify a public broker, production job
binding or a general-purpose hostile-code sandbox.
