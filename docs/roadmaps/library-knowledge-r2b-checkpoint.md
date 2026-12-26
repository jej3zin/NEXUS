# V1.2.7 R2b — Guardian-gated pinned source preview
Parent e53d4d530ac31379880dfa952f65bc9628e728e4. PR #151 remains draft, base master
6e0861ab6b5c24ee2c80722675d70c91ec4a6b7b. Independent Launcher R2a:
882 passed, 965 subtests in 29.70s, exact parent SHA. Parent CI observed
in progress; no claim of completed CI for R2b.

New internal Scope binds configured volume UUID, mountpoint and explicit
Library source root. SourceClaim is revalidated before any file access.
Independent one-use Guardian eligibility approval binds volume, root,
mountpoint, observation path, size, inode, mtime, ctime, format, source
and eligibility evidence digests, and parser profile. READ and PREVIEW
are separate explicit allowed actions; an always-allow eligibility policy
is refused. No new default permissions, routes or runtime hooks.
Reuse media store's generic-in-implementation descriptor traversal,
single-link regular inode check and bounded pread; no symlink/FIFO/block
device payload read. Reuse pin_volume and canonical preview from R2a.
Read exact approved bytes, parse bounded TXT/JSONL, read and hash again,
re-pin the visible UUID volume, rewalk ancestors under final Guardian
epoch observation gate, recheck identity and return digest-only preview.
Source original not modified by this flow (normal filesystem atime may
advance); audit records action and decision. Source can change after
return; digest alone is not authorization to stage or attest truth.
Cancellation before/between reads, after parser, and before return;
30s cooperative deadline, not hard interruption of blocking kernel I/O
or a parser already executing. No external/native parser launch,
persistent checkpoint, canonical DB write, factual classification or real
source eligibility/rights attestation. Actual physical volume not tested;
trusted controller must establish eligibility independently.

## Tests
Python 3.12.16 partial workspace. 18 focused unittest methods PASS
(7 R2a, 11 R2b), including actual descriptor reads on private temporary
files, wrong policy/token/scope, replay, symlink/FIFO/hardlink, stale
observation/digest, ancestor replacement, distinct volume, cancellation,
cooperative deadline and Guardian revocation. Physical UUID discovery,
mountpoint availability substituted; no real physical claim.
Boundary suite 8 methods, 7 passed, 1 skipped full application missing.
Syntax compiled. Broad unittest 46 modules, 448 collected, 447 passed,
1 skipped in 20.170s; 3 pytest-only scanner modules excluded because
pytest absent. Deliberate negative fixture printed R7e FAILED but suite
passed. Launcher full library pytest and CI on exact R2b pending.
Next R3 classification contract and review boundary; physical validation
at R7. No changes to previous homologations, master or active state.
