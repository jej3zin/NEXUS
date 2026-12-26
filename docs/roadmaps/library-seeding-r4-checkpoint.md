# NEXUS v1.2.5 — R4 isolated generated-fixture upload

Parent a3d622e260adf0fb1d335537e690b7e07c0836c2; draft PR #149,
feature/v1.2.5-library-seeding. R3 Launcher operator evidence:
750 tests, 606 subtests passed in 21.55 s. NEXUS validation and
NEXUS Foundation CI succeeded for that exact parent.

## Qualification only

R4 is an isolated positive upload adapter, not a production seeder.
It generates exactly 32,788 harmless bytes inside the module, with
canonical info-only v1 metainfo, two full 16 KiB pieces and a tail.
There is no payload path, file input, arbitrary data argument,
quarantine access, released-object assumption, native engine or
network broker. Expected fixture-only rights/policy references,
content and metainfo SHA-256, size, and peer identity bind an existing
PROPOSED intent. Reverify whole SHA-256 and every piece before any
response. No real rights or scanner approval is inferred. R3 Match
cannot be converted into permission. Existing download-only relay
and scanner/release logic unchanged.

Separate READ and QUALIFY allow permissions plus independent UPLOAD
approval-required action (none are default grants). A one-use
Guardian token commits to the entire immutable plan digest, exact
revision, peer ID, socket identity and a fresh random attempt nonce.
Missing, expired, reused, unrelated, wrong-attempt or unconditional
allow cannot substitute. Planning approval does not permit upload.
Require private durable DB/directory identity and the existing
exclusive cooperative directory worker lease, held through closing
the owned serving socket. No second cooperating worker in that
directory; this is not a global scheduler or cross-directory quota.

Only connected noninheritable anonymous AF_UNIX stream with peer
credentials of the same PID/UID is accepted. Trusted controller
owns the opposite endpoint and must relinquish the serving socket
without duplicating or passing descriptors. PID/UID, inode and wire
peer ID qualify this topology only: not cryptographic remote peer
authentication or proof against malicious same-UID/root code or
descriptor passing. No listener, TCP, UDP, tracker, DHT, PEX or LSD.
Force serving socket nonblocking; reject wrong peer/info hash,
reserved bits and interest before replying. Strict next full-piece
request only, reject duplicate, out-of-range, unsupported or oversized
frames before its payload. Close on completion/failure; no later
request can cause another write.

Preflight exact byte/rate/runtime bounds and fail if impossible.
Count only payload bytes toward upload limit, no retransmissions;
protocol overhead is separately bounded by the fixed protocol.
Rate enforced at actual write boundary: each <=4 KiB payload chunk
waits its proportional interval with no accumulated idle credit,
including partial writes. This bounds cumulative send rate, not
instantaneous burst, receiver/network rate or kernel-buffer delivery.
Check elapsed monotonic deadline (includes setup), absolute plan
expiration, cancellation and Guardian epoch throughout nonblocking
waits. Each control or payload socket send occurs as a short
Guardian-authorized metadata transaction rechecking current plan,
DB/directory identity, endpoint, nonblocking mode and upload policy.
No wait on socket readiness or rate sleep under publication lease.
STOP or plan revision change blocks subsequent writes; prior bytes
already accepted by kernel cannot be undone. Deadline is cooperative
around OS/SQLite/Guardian calls; not native worker or cgroup attestation.

Successful Result reports bytes accepted by kernel and SHA-256 of
sent bytes, not remote delivery proof. The independent synthetic
reader verifies exact framing, piece hashes and whole artifact.
On failure no successful Result; already published bytes may remain
in the receiving socket. No durable progress or state promotion,
no plan auto-restart; each retry needs fresh exact approval. R4 limits
are per approved attempt, not a persisted cumulative quota. No real
upload, public network grant, production deployment or quarantine
release. R5 must address durable checkpoint and crash reconciliation
before general seeding, including aggregate budgets and fresh
rights/security/volume verification. Physical ext4 still deferred;
do not remount the owner's read-only recovery volume.

## Tests

17 focused unittest methods on Python 3.12.16 and 3.13.5. Real
anonymous stream pairs, real private file-backed SQLite and Guardian,
fixed generated payload. Exact positive receiver proof and paced
elapsed bound, no plan mutation, audit and lease release. Negative
cases: missing/foreign/replayed/expired/wrong-attempt/revision tokens,
independent permissions, bad rights reference, malformed peer/header/
request (paired positive control), duplicate request, impossible
byte/rate bounds, stale plan, contention, wrong socket/DB directory,
cancel, silent peer, blocked reader, expiration before/during transfer,
and actual Guardian STOP or plan pause after a first chunk. Mid-run
control timing made deterministic by injection at the rate sleep;
actual Guardian and sockets are not mocked. One early blocked-reader
test assumed a small kernel send buffer would accept a payload chunk;
actual result was only control bytes before timeout. Enlarged fixture
buffer and retested; no adapter bypass. No external connection
(the AF_INET rejection test creates only an unconnected socket).

Broader partial-workspace unittest regression: 322 collected in 30
modules; Python 3.12.16 321 passed, 1 skipped in 15.095 s;
Python 3.13.5 318 passed, 4 skipped in 14.629 s. Skips concern
unavailable full application or FastAPI fixtures; three pytest-only
modules were excluded. Changed modules compiled. Full Launcher
pytest regression and R4 GitHub checks remain acceptance gates.
