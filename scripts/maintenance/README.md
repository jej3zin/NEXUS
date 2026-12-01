# Independent maintenance service — deployment contract

**Draft, source inspection only.** This is an administrator-reviewed deployment
template, not an installer. Do not enable from an unreviewed candidate checkout.
The app and its agents cannot install or change the trusted service.

## Provisioning prerequisites

- A distinct non-root account named `nexus-maintenance` and a dedicated client
  group named `nexus-maintenance-client`. The maintenance account uses that
  group for the socket; the authorized application account needs group access.
  Socket peer credentials still restrict requests to the configured application
  UID. Do not share maintenance credentials with the application.
- Independently reviewed runtime under root-owned, non-group/world-writable
  `/opt/nexus-maintenance`: install the supplied launch.py there and the reviewed
  backend's nexus package under backend/nexus. Never point Python at the live
  user-writable checkout. Python 3.12+ is required.
- Root-owned configuration at `/etc/nexus-maintenance/startup.json` under
  protected ancestors, readable by the maintenance identity and not writable by
  it. No secrets should be included. The required JSON keys are enabled (true),
  application_uid, maintenance_uid, storage (exactly
  /var/lib/nexus-maintenance), source (canonical absolute directory readable by
  the service), revision (full lowercase digest), manifest (nonempty mapping of
  Foundation-relative paths to expected SHA-256 hashes). The manifest and
  revision must be independently verified; do not generate expected hashes from
  untrusted modified sources and call that validation.
- The unit deliberately hides home directories. The reviewed source must be
  available outside home through an independently arranged read-only view.
  This is not evidence that a live installation matches that view.

## Activation and limits

An administrator must review the actual package, identities, config and local
systemd compatibility before installing the unit under /etc/systemd/system.
The unit creates private state and runtime directories. The daemon initializes
missing private database files as the service user, never truncates existing
ones, and refuses unsafe links, ownership and modes. review.db is initially an
empty placeholder, not a provisioned proposal ledger.

After separate explicit approval, the administrator may run
`systemctl daemon-reload` and `systemctl enable --now nexus-maintenance.service`.
Check `systemctl status nexus-maintenance.service` and
`journalctl -u nexus-maintenance.service`. Stop/disable with
`systemctl disable --now nexus-maintenance.service`; keep state for audit.
Never use a root launch of Python code copied from the agent's checkout.

This unit caps aggregate CPU to 50% of one CPU, memory to 256 MiB, and tasks to
16, and restricts network access to local Unix sockets. These limits are proposed
conservative defaults for inspection only. They are not suitable evidence of
safe full-stack candidate execution. The runtime has no namespace creation
privilege under this unit; a future separately reviewed worker must enforce its
own containment, resource limits and permissions. No automatic install, enable,
update, repair, rollback or deployment is authorized by this template.

Static systemd verification does not prove operational isolation. Validate
actual service activation, socket access from the intended UID, denial to other
UIDs, stop/restart, real memory/CPU restrictions, and application notifications
before production use. Inspection-only reports cannot claim full approval.


## One-shot full-stack worker (experimental, not automatically enabled)

The reviewed worker unit requires an independent nexus-validation-worker account,
root-owned runtime and configuration, dedicated cgroup, private one-use job
directories, and preprovisioned offline dependencies. Do not start it before the
native isolation review. No agent may create or modify the approved job.

The root-owned worker.json requires enabled, application_uid, maintenance_uid,
worker_uid, session, revision, manifest, and dependencies. The manifest must
include SHA-256 hashes for all three lockfiles. The dependencies object contains
backend, frontend, and desktop entries, each with lock_sha256 (matching the
corresponding source lockfile) and entries (a nonempty map of paths relative to
the relevant dependency root). Values are d for a directory, f:<sha256>:x for
an executable file, f:<sha256>:- for a nonexecutable file, and l:<target> for a
reviewed symlink. Parent directories must be listed. Absolute symlinks are
rejected except approved Python interpreter paths in the backend tree; no link
is followed on the host.

Dependency roots are apps/backend/.venv, apps/desktop/node_modules and
.cargo-cache. Each check verifies the complete listed dependency tree before
launch; missing, changed or extra entries prevent execution. Limits are 50,000
entries and 2 GiB of file contents per check, 256 MiB per file and depth 48.
Hardlinked files, special files and setuid/setgid files are rejected. Prepare
independent copies rather than shared hardlinks. Catalogs must originate from
an independently reviewed offline build, not from a candidate's self-reported
inventory. The verifier does not create or install dependency bundles, prove
that packages resolve correctly, attest the runtime image, or provide disk
quotas or native isolation. Source and workspace stability still matter.


### Offline job preparation helper

The trusted worker-side helper prepare_offline_job in selfdev_offline_prepare
takes a previously reviewed Job, canonical source and dependency bundle
directories, a separate private jobs directory, and an independent Guardian
grant for selfdev.startup.prepare_offline and selfdev.startup.snapshot.
It verifies all three dependency inventories, creates fresh source copies,
copies and re-verifies each check's dependency tree without following host
symlinks, and publishes the completed six-workspace layout by same-filesystem
rename into the reserved job UUID. It never installs packages or executes
commands. Source and bundle must remain stable and the trusted caller must
coordinate preparation exclusively with worker launch. No existing session
is reused; failed preparation can leave a private staging directory and empty
UUID reservation for explicit reviewed cleanup. No automatic cleanup or quota
is provided. Plan up to six times the per-check dependency budget plus source
copies (approximately 12 GiB plus 384 MiB of file contents at the existing
ceilings, excluding filesystem overhead and subsequent test output).
This is a callable preparation helper, not an installed service or automated
startup activation. The reviewed bundle still needs to be built and supplied
offline by an independent maintainer. Native validation and runtime image
attestation remain required.


### Worker summary exchange

For the separate worker to publish terminal summaries, independently provision
/var/lib/nexus-validation-results under root-owned protected ancestors. The
directory must be owned by the worker UID, group-owned by a dedicated results
reader group, mode 2750 (setgid), without extra ACL grants. Only the maintenance
daemon's identity needs read/traverse access through that group; do not add the
application or agents to it. The worker unit now requires this export directory.
The administrator may add the reader group to the inspection daemon via an
explicit systemd override after review. To opt into reading worker results,
include the distinct numeric worker_uid in the root-owned startup.json.

The worker publishes only validated terminal summaries from its private journal,
bounded to 20 records and 32 KiB, using atomic replacement and mode 0640. Guardian
read and export permissions are checked. A completed session can republish its
durable result without running tests again. The maintenance daemon verifies
ownership, modes, file type and summary schema before merging the latest 20
results; conflicting UUIDs fail closed. A missing export preserves inspection
history but does not yet expose a separate worker-availability indicator.
Malformed or inaccessible existing exports cause report retrieval to fail
closed. A worker UID is not cryptographic attestation, and this channel cannot
establish that a compromised worker reported truthful results. No raw logs,
database access, installation or privilege changes are transferred. The
administrator must still verify group membership and native containment.


### Optional startup-triggered worker

The administrator must separately opt in with automatic_worker: true and the
distinct worker_uid in startup.json, prepare the approved one-use workspaces
and worker.json, and provision /var/lib/nexus-validation-requests under
root-owned ancestors. The request directory is owned by the maintenance UID,
mode 2750, with a dedicated group that grants the worker only read/traverse
access; no application or agent membership, no extra ACL grants. The root-owned
worker.json must be readable by both service identities. Do not enable the
path unit until native isolation and provisioning have been reviewed.

After a completed non-failing inspection, the daemon checks the approved
job's three UIDs, revision, source manifest, and listed source bytes before
publishing an atomic 0640 request bound to the canonical parsed job digest.
The worker launcher now requires a matching request even for a manual systemd
start. A missing or altered request cannot authorize candidate execution.
Identical requests are not rewritten; the private worker journal also
prevents rerunning a recorded session. The daemon may signal only an existing
administrator-approved job, never mint a new job, change policy, or run
systemctl. The optional nexus-validation-worker.path watches the fixed
request file; enabling it requires a separate administrator decision.

This is one approved job per UUID, not unlimited validation on each desktop
opening. A preexisting marker, missed filesystem event, busy service, or
failed launch may require administrator recovery/manual start with the
matching request. No automatic retry, live cross-service revocation, job
queue, or guarantee of delivery is provided. Do not remove an existing
request or reuse a UUID as an automatic retry mechanism. The request is
not a cryptographic signature or proof of source completeness. The unit
and path have been statically checked, not activated on the target host.


### Supervised learning from validation failures

The Foundation lifecycle polls the independent local summary channel once
per minute when the programming area and developer are enabled. Terminal
failed reports from the previous seven days may create pending experience
proposals in the existing Foundation learning queue. Each proposal identifies
the reported revision, session, failed categories and unconfirmed checks,
without raw logs or inferred root causes. A conservative confidence of 0.5
is a review marker, not a measured probability. Deduplication is by revision
and set of failed categories, including already reviewed proposals. The
observer inserts at most three per poll and twenty pending startup
observations; rejected observations are not automatically regenerated.
The existing Guardian learning.write action and availability controls apply.
No new policy grants, schema changes, direct memory writes, auto-approval,
repairs, model training or promotion are provided.

The observer is not exposed through a public HTTP write route. Its reports
come from the same independent summary protocol as the Timeline. These are
observations of reported failures, not cryptographic attestation or verified
root-cause analysis. Lifecycle integration and the existing human review
experience still require full application validation.


### Live maintenance grant

A new worker request also arms a volatile grant in the maintenance daemon.
The worker needs read/traverse access to the maintenance socket through the
dedicated client group (the daemon still distinguishes the application UID
and worker UID). Before provisioning or running, and at cooperative
cancellation points during validation, the worker requires a live response
from the expected maintenance UID. The request contains a fixed 64-byte
digest of the approved job, not credentials, paths or commands. A grant
checks the original inspection's Guardian epoch and persistent stop
generation, the current request file and current maintenance authorization.
Missing service, timeout, denial or changed request latches cancellation
in the worker invocation; a subsequent response cannot resume it.
Existing identical requests do not arm new grants, including after daemon
restart. A new administrator-approved UUID is required for a new grant.
This changes the manual recovery contract: a valid request alone is no
longer sufficient; the original live grant is required too.

The worker polls at most once per second after each successful response
with socket operations bounded to 0.75 seconds each. This is cooperative,
not a hard real-time revocation deadline, and does not prove descendant
containment. A stop/resume is detected through durable Guardian generation.
Changes to root-owned configuration without a corresponding daemon
restart, stop or request change are not continuously tracked; the app's
agent availability is not propagated across service identities yet.
No grant permits automatic repair, merge or installation. Native socket
group provisioning and actual sandbox termination still require validation.


### Explicit cleanup of a completed workspace

The reviewed launch-cleanup.py entry is separate from normal validation and
is never triggered by the app or path watcher. An administrator must explicitly
select it in the dedicated worker service after stopping the path watcher and
ensuring preparation and all candidate processes have stopped. The selected
root-owned worker.json must identify the exact completed job. Keep the same
worker identity and cgroup limits; do not execute the cleanup as root or
from the agent's checkout. No default unit or automatic cleanup is enabled.

The helper requires independent Guardian read and cleanup permission, an
exclusive journal lock, no unresolved running session, a matching terminal
summary already exported, and a dedicated cgroup with only the cleanup
process and no nested cgroups. It refuses mounted workspaces, foreign
ownership, special files, incomplete job layouts and scan limits (500,000
entries, depth 64). It removes only the fixed UUID directory using Python's
symlink-resistant rmtree, preserving the journal, exports, source and bundles.
The reviewed worker and administrator must ensure a stable jobs tree and
exclusive access; mount and process checks are point-in-time, not a substitute
for native containment. A filesystem failure can leave partial removal and
requires manual recovery. Do not retry an abandoned or partial job through
this entry. Cleanup does not purge journal records or raw artifacts, provide
disk quotas, or automatically reclaim failed preparation staging.


### Conservative failure diagnostics

The worker export may include an optional diagnostics mapping for failed
categories only. Each key is a fixed check name and each value is one of
timeout, signal, nonzero_exit or failure_without_exit. Codes are derived
from existing digest-checked process evidence under a separate artifact
read permission, not from log text. Missing or invalid evidence does not
produce a diagnosis. The summary protocol validates the mapping; the
learning observer appends fixed review recommendations to new pending
observations. Existing proposal deduplication and human review remain
unchanged. No raw logs, automatic root-cause claims, repairs, model
training or promotion. Cleanup matches the original terminal summary
independently of this optional metadata. Diagnostic codes are not proof
of causal mechanisms or cryptographic attestation of a worker.


### Pending correction review

The independent MaintenanceController.propose_correction entry accepts a
previous failed report and two separately reviewed source snapshots with
their manifests and revision digests. The trusted maintainer must verify
their origin, completeness, stable source contents and relationship to the
actual revisions. It requires the explicit selfdev.correction.propose
permission, an explicit rationale and risk, distinct revisions and roots,
and 1–20 modified listed files inside the existing ledger path scope.
The helper rejects additions, deletions, changed lockfiles, generated or
private paths in the manifest, and any mismatch of listed source bytes.
The pending proposal binds the baseline session and normalized report
digest, both manifest digests, revisions and changed paths. No source is
modified or generated. The existing ledger independently enforces scope and
human review. The baseline report is supplied by a trusted caller; it is
not independently fetched or authenticated here. Extra files outside the
manifests, Git ancestry, executable artifacts, root cause, dependency
changes beyond the three fixed lockfiles, and operational improvement are
not attested. No agent route, auto-approval, execution, merge or promotion.


### Read-only correction comparison

MaintenanceController.compare_correction requires explicit comparison and
proposal-read permissions. The supplied baseline report and both manifests
must match the pending correction's immutable provenance. The candidate
report must identify the proposed revision and a distinct later session.
All six validation categories are compared. Failed-to-passed is observed
recovery, passed-to-failed is regression, and absent/unavailable checks
remain unconfirmed. Only a complete passing candidate report can yield
reported_recovery; incomplete, cancelled or blocked reports cannot.
No review state changes or promotion are authorized. This compares supplied
report metadata, not independently attested execution. It does not verify
environment equivalence, manifest completeness, causal improvement or
candidate report authenticity. The caller must independently obtain and
review the reports and establish equivalent environments.


### Materializing a candidate from bounded text edits

The independent MaintenanceController.materialize_correction helper requires
explicit selfdev.correction.materialize permission and a separately provisioned
private candidates directory under maintenance storage. It accepts a stable
source root, an independently reviewed manifest and a bounded list of text edits
with exactly path, before and after fields. Only existing listed files in the
ledger scope may be changed, with one edit per file and a unique exact original
fragment, including overlapping matches. Supported suffixes are .py, .rs, .ts,
.tsx, .js, .jsx and .css. At most 20 edits, 256 KiB per text fragment, 2 MiB
combined edit bytes and the existing 64 MiB source/output limits apply.
All listed files are copied into a new private source-only directory and
verified, including unchanged files. A failure can leave private incomplete
staging for explicit recovery, but returns no candidate. The source is never
modified. The result includes base and candidate manifest SHA-256 digests and
changed paths, but has no Git revision, execution result or approval. A trusted
maintainer must independently establish the actual candidate revision and
complete manifest before submitting or validating the correction.
This is a materializer, not model-driven generation, a syntax checker,
a code safety guarantee, or an automatic Git/installation workflow.


### Local model correction suggestion (explicit trusted invocation)

MaintenanceController.suggest_correction accepts a reviewed failed summary,
an independently supplied source manifest, a selected existing scoped file,
a maintainer objective and an explicitly approved installed model name and
digest. The adapter uses only fixed loopback Ollama API paths, with no proxy,
redirects, downloads, tools or raw logs. It verifies the catalog digest and
local completion metadata before and after inference, checks response model
name and requires one completed JSON replacement with a unique original
fragment. One UTF-8 source file of at most 4096 bytes, 512 output tokens,
4096 requested context tokens, two requested CPU threads, 60-second client
deadline and bounded responses are conservative initial limits. The
controller checks the existing local memory admission floor and Guardian
epoch/persistent stop generation. Cancellation closes pending client I/O;
it does not prove server-side generation has stopped. Model output has no
authority and materialization is a separate explicitly permitted operation.

This is not automatically invoked by the maintenance daemon, which retains
PrivateNetwork. A trusted independent operator must provision a reviewed
offline Ollama service reachable in the invocation's namespace, enforce
server-side network and resource limits, and coordinate concurrent model use.
A loopback endpoint and reported digest/capabilities are not server or model
attestation; no live provider or Model Router integration is demonstrated.
The source may contain sensitive information: the maintainer must review
the selected file before inference. No automatic correction, Git change,
execution, learning promotion or approval occurs.


### Model Router for correction suggestions

MaintenanceController.suggest_routed_correction reuses the Foundation's
Model Router with an explicitly supplied, independently reviewed profile
list. It requires selfdev.correction.route and selfdev.correction.generate,
reads the bounded installed catalog on loopback, and selects only an exact
installed digest with the coding capability, 4096-token context and a
CPU memory estimate fitting the observed budget (including the existing
512 MiB reserve). Only explicitly tagged local CPU models are eligible.
There is no fallback to unreviewed, planning-only, changed-digest or GPU
models. Generation requests now explicitly request num_gpu=0 in both
the routed and explicit paths. RAM admission is checked again before
entering the generation workflow, and model identity is rechecked by
that workflow. The result records the selected model and routing estimate,
not a resource guarantee or approval. Balanced is the default preference.

Profiles must originate from independent maintenance review, not an agent
or the application's writable catalog. They are not synchronized from the
application's ModelCatalog database, and the existing explicit suggestion
entry remains separate. Observed hardware and profile estimates do not
guarantee server admission or enforcement; the operator must constrain the
Ollama server and coordinate concurrent use. The initial catalog lookup has
a bounded ten-second deadline, with authorization checked before and after.
No live Ollama or native service validation is established by this module.


### Composed preparation and pending review

The explicit maintenance entry prepare_routed_correction composes the
existing reviewed local routing, bounded suggestion and private candidate
materialization. It checks all four permissions before inference and
retains a persistent stop-generation/epoch check during the workflow.
The returned receipt binds baseline session and normalized summary,
source and candidate manifests, selected model digest, edit digest,
changed paths and private candidate directory. No Git revision is minted.

After independently identifying and reviewing the actual candidate revision,
a trusted maintainer can call submit_prepared_correction with the receipt,
both source evidence sets, rationale and risk. The helper verifies receipt
and manifest consistency, rechecks listed bytes and current ledger scope,
and records a pending proposal whose provenance includes the receipt digest.
It never changes the review state or authorizes execution. A preparation
receipt is not a signature, authorization token or proof of Git ancestry;
the caller must retain it and establish revision identity and manifest
completeness. These explicit entries do not activate the daemon, invoke
the worker or automatically persist the receipt. No candidate execution,
independent comparison evidence or verified improvement is inferred.


### Exact prelaunch workspace scope

Before each fixed worker check the workspace must contain only manifest-listed
regular source files, their parent directories and the corresponding dependency
subtree. The dependency subtree is separately checked against the approved
dependency catalog. The scope inventory runs before and after dependency
verification; the source bytes are checked again before launch. Unlisted files,
directories, symlinks, hardlinks to source files, unexpected devices and special
modes fail closed. Inventory errors stop the remaining checks as unavailable.
This closes an extra-file avenue (for example, an unlisted test hook) but
does not attest Git manifest completeness, executable source permissions,
the runtime image, same-device mounts, or the absence of concurrent mutation
after inspection. The independently provisioned workspace must remain stable
until launch; native containment and comparable runtime evidence are still
required. No improvement or promotion is inferred.


### Optional approved runtime fingerprint

An administrator can add runtime_sha256 (a lowercase 64-hex digest) to the
root-owned worker.json to require a matching fingerprint of the fixed runtime
tree before validation. The worker uses the existing live lease and Guardian
stop generation during the scan. The v1 fingerprint hashes deterministic
relative paths, entry types, owner/group, permission bits, file content
digests and symlink text without following links. It rejects non-root-owned
entries, writable group/other or special modes on directories/files,
regular hardlinks, special file types, other devices and observed mutations.
Limits are 150,000 entries, 4 GiB file bytes and depth 64; runtime trees must
be provisioned to meet these restrictions. The helper is read-only.
Existing job configurations without the optional digest remain accepted but
do not receive this preflight. Because the job serialization includes the
new field (even when absent), old request digests will no longer match;
provision a new approved session rather than reusing an old marker.

The measurement does not authenticate the administrator-approved digest,
prove absence of same-device mounts, measure kernel, ACLs or xattrs,
attest executable code outside the measured tree, prove immutable state
after measurement, or establish equivalence of actual execution conditions.
The current preflight measures once before the session, not after each
check; an independently stable runtime is required. The result is not yet
recorded in a durable environment receipt or compared between sessions.
No improvement or promotion may be inferred from this preflight.


### Durable environment inventory receipt

A worker job with a matching approved runtime_sha256 now attaches four
SHA-256 values to its startup session: measured runtime, source manifest,
approved dependency catalogs and fixed validation plan. The journal writes
the receipt atomically with the initial session record, before checks run,
and does not allow the receipt to change on session reuse. The bounded
summary protocol exports only these digests; existing sessions and jobs
without runtime measurement continue to work without a receipt. A worker
preflight also preserves its stop-generation/epoch check during execution.

Correction comparison binds each receipt's source manifest digest to the
corresponding proposed manifest and compares the other three digests.
A mismatch makes a reported recovery inconclusive. Missing receipts are
reported as unknown, not matching. Equal digests establish inventory
consistency only: the dependency digests describe approved catalogs, not a
measurement proving all dependency checks completed; the plan digest does
not attest the sandbox wrapper, host tools or kernel. Runtime measurement
is preflight, and the source and dependency checks retain their own
validation requirements. Receipts are not signatures, proof of execution
or equivalent operating environments. No verified improvement, promotion
or deployment authorization follows from them.


### Compare worker-exported correction reports

The explicit MaintenanceController.compare_exported_correction method
requires proposal-read, correction-compare and correction-compare-exported
permissions, and a trusted independently provisioned worker UID distinct
from maintenance and application. It reads both session summaries from one
atomic worker-owned export through the existing ownership, file mode and
bounded protocol checks, rather than accepting report objects from callers.
Both sessions must be retained in the current export (last 20). The existing
comparison binds revision, chronology, baseline summary and source manifest
digests to the pending proposal; the controller rechecks its state and
persistent stop generation before returning.

The additional worker_scope_recovery_reported field requires matching
environment inventories, all three worker categories confirmed on baseline,
at least one failing worker category, and all three categories passing on a
candidate whose terminal state is incomplete or passed. It is a scoped
observation, not a passing fullstack result. Integrity, integration and
security may remain unconfirmed. No improvement_verified, runtime
equivalence or promotion_authorized claim is elevated. The export file is
owned by the trusted worker, not cryptographically attested, and comparison
does not execute a candidate, prove causal improvement or alter the ledger.


### Draft a reviewable experience from worker recovery evidence

The explicit MaintenanceController.draft_recovery_learning method requires
selfdev.correction.learn, proposal-read and both comparison permissions.
It reads the current pending proposal and redoes the comparison from the
independent worker export; no caller-supplied comparison result is accepted.
Only worker-scope reported recovery with matching environment inventories
and all three worker categories confirmed can produce a draft. The result
contains the existing LearningStore proposal fields (kind, content, source,
confidence), deterministic draft/comparison digests and an explicit review
requirement. It uses fixed vocabulary and validated identifiers, not raw
logs, source, model output or rationale. Confidence 0.5 is an uncalibrated
review placeholder. Unconfirmed categories and absence of verified causal
improvement or operational equivalence remain explicit.

The maintainer can submit the returned proposal through the existing
application learning flow after independent review. No automatic transfer,
persistence, deduplication of imports, memory write, approval, training
or promotion occurs here. Digests bind the draft bytes, not authenticity
of the worker or proof of improvement. The maintenance controller retains
its independent identity and never opens the application's learning database.


### Private durable recovery-learning drafts

The explicit MaintenanceController.archive_recovery_learning entry requires
selfdev.correction.learn.archive and the existing proposal-read, learning
and comparison permissions. Provision a canonical maintenance-owned 0700
recovery-learning directory below maintenance storage. The controller
recomputes the draft from the independent worker export and pending ledger
proposal; caller-supplied draft text is not accepted. It checks the proposal
again before publication and checks the persistent stop generation. A
deterministic filename binds proposal and candidate session. Private 0600
files contain the draft and record digest, at most 16 KiB each, up to 128
records. Writers take a nonblocking directory flock and publish using an
exclusive staging file, fsync and no-overwrite link, then fsync the
directory. Exact retries are idempotent; conflicting or corrupted records
are not replaced. Unsafe file metadata is rejected.

The read_recovery_learning entry retrieves a historical digest-checked
draft even after worker exports expire. Its archive_persisted flag means
maintenance persistence only; the nested persisted flag remains false
for application import. This is not an authenticated or currently
approved lesson. The caller must recheck the proposal and evidence before
manual submission through the existing learning flow. It never writes the
application database, memory, review state, or training data. A stop or
cross-process review after the last check may leave a historical record;
the directory lock is cooperative, and a failure after publication may
require inspection. Abandoned staging or capacity exhaustion requires
administrator recovery; no automatic deletion or import is provided.


### Explicit application-side recovery-learning import

After independently reviewing a maintenance recovery-learning archive and
its evidence, the operator may transfer its JSON record (the two fields
draft and record_sha256) to the application through the existing
authenticated local API, POST /api/v1/learning/proposals/import-recovery.
The request contains record (the archive's JSON text, not a filesystem
path), expected_record_sha256 (the digest obtained independently from
maintenance), proposal_id, candidate_session and confirmed: true. The
learning.write permission, explicit boolean confirmation, archive
contract, digest and session identifiers are checked. Archive text is
bounded to 16 KiB and duplicate JSON keys are rejected. The application
adds the reviewed digest and an explicit origin-not-attested warning to
the lesson content.

The application inserts a pending learning_proposals row transactionally,
using the existing Guardian, persistent stop state/marker and coding area
and developer availability checks. The deterministic identifier and source
deduplicate retries even after approval or rejection. Conflicting imports
are refused, and the generic proposal entry rejects the reserved
selfdev:recovery: source prefix. At most 20 recovery imports may remain
pending. The import does not grant access to maintenance storage and never
writes memory; the existing learning review flow remains a separate
operation requiring learning.review and memory.write for approval.
No desktop import UI, automatic cross-UID transfer or agent tool has
been added. The local bearer token and confirmation flag do not authenticate
a human reviewer, and a digest supplied by the caller is not origin
attestation; the operator must independently obtain and compare the digest
and inspect the underlying evidence. A compromised application account
can still fabricate data. No causal improvement, training or deployment
is inferred. A stop after the final transactional authorization check
is not a hard cross-process cancellation guarantee.


### Desktop recovery-learning import

The Learning panel includes an expandable manual recovery import. Paste
the two-field archive JSON and its independently obtained record digest,
preview the declared experience, then confirm import to the pending queue.
Editing either input invalidates the preview. The desktop preserves the
original JSON text (including duplicate keys, which the backend rejects),
bounds UTF-8 bytes and validates the declared archive structure, IDs and
non-promotion flags. Preview does not recompute the canonical digest or
authenticate origin. The existing backend_learning Tauri command adds a
fixed loopback import-recovery action with explicit confirmation and a
bounded record size and request timeout. The backend remains authoritative
for all permissions, digest checking, deduplication and persistence.
Existing learning review remains separate; import never invokes approval
or memoryChanged. No new file access, agent tool or automatic transfer.


### Startup admission generation binding

The daemon captures the availability ticket, persistent Guardian stop
generation and Guardian epoch when preparing an accepted socket request,
before scheduling its validation thread. That specific admission is
checked before starting source inspection, during cancellation polling
and before worker-trigger authorization. Disable/re-enable, token change,
heartbeat expiry or maintenance stop/resume invalidates the old admission;
a new independently authorized request is needed. The socket protocol
and one-active-request behavior are unchanged. A legacy direct invocation
captures a fresh admission at invocation time. This closes the queued
request rebinding race, not every cross-process race or an ability to
interrupt an individual synchronous filesystem read. Application
availability remains an advisory veto with heartbeat latency, not
human authentication or an execution grant.


### Bounded startup request recovery

The application heartbeat continues every two seconds. A startup request
is attempted only after an acknowledged enabled heartbeat. Explicit busy
responses and failures before attempting to send the request may be retried,
at most five attempts per application lifetime, with 2/4/8/16 second
backoff. A missing heartbeat does not spend an attempt. Disabled
availability suspends attempts. An explicit denial or acceptance ends
automatic requests for that lifetime. A send or response failure after
submission starts (including timeout, EOF or unknown reply) is reported
as unknown rather than retried, because the server may already have
accepted it. The fixed S/A/B/D wire protocol is unchanged.

If an accepted startup later loses heartbeat continuity or its token
changes, the application reports idle after connectivity/availability
returns rather than presenting a stale accepted status or replaying the
request. Retry exhaustion is explicit. Malformed/unresolvable database
paths fail closed. This policy is deliberately conservative: it does
not guarantee a job was run, automatically repeat cancelled validation
or deduplicate across application restarts. A fresh application lifetime
may make a new request under the independent daemon's policy; no automatic
Guardian resume, service restart, permission expansion or job approval
is introduced.


### Bounded live worker grant

The maintenance grant serializes the immutable approved job once when
arming, retains its bounded marker and token instead of the full source
and dependency inventories, and checks authorization before and after
that serialization. Every live lease check still reads the current
protected request marker and checks authorization before and after the
read. No cache of the marker file or permission decision is introduced.
A failed replacement clears the previous grant, and a marker change or
authorization error still latches revocation. The wire token format
and worker-side polling policy are unchanged. This reduces repeated
serialization and retained job data, not the memory budget of the
initial serialization or the need for independent sandbox enforcement.


### Explicit retirement of old artifact payloads

The private StartupService.retire_artifacts method requires both artifact
read and selfdev.startup.artifact.retire permission. No existing service
policy grants the new retirement action automatically. Default invocation
is a read-only plan. It refuses a running session, preserves the 20 most
recent terminal sessions, selects at most 64 old terminal artifacts,
and verifies their original metadata/content digests before returning
a plan without raw logs. The operator must back up any needed logs,
review the plan, and supply its exact plan_sha256 to apply it. In one
SQLite write transaction it recomputes the plan, checks permissions and
stop generation, preserves session/revision/name/outcome/return code,
truncation, original digest, size, retirement timestamp and plan digest
in selfdev_startup_artifact_retired, and removes only those raw artifact
rows. Revocation or any mismatch rolls back the transaction. This frees
artifact slots but does not shrink the SQLite file or guarantee secure
erasure. Retired metadata is historical, not a verifiable copy of the
original logs; read_artifact cannot retrieve retired output. Journal
results and environment receipts are untouched. No automatic deletion,
VACUUM, retention CLI or application API is introduced. A separately
authorized trusted caller must invoke the service in its own protected
journal, and a failure after the last authorization check may race with
a cross-process stop. The historical metadata table can grow; long-term
archival policy and disk quotas remain separate.


### Worker disk admission and cooperative cancellation

Before provisioning or running a validation, the worker checks the existing
private state directory and all six workspace directories with fstatvfs
on opened canonical directories. Each filesystem must be writable and
report at least 1 GiB available to the process and 4096 available inodes.
Unresolvable paths, unknown capacity and failed measurements deny admission.
The worker polls this condition at most once per second via its cancellation
callback and forces fresh checks immediately before and after dependency
verification. The optional runtime scan uses the same cancellation gate.
A denial latches for the invocation; recovery needs a new authorized run.

These conservative fixed thresholds are observations, not reserved capacity,
per-job quotas or guarantees against rapid disk growth, other writers,
filesystem replacement, delayed polling or failure to persist final evidence.
Offline preparation and the separate export directory are not covered by this
gate. Administrator-provisioned quotas, capacity planning and cleanup remain
necessary. No logs, workspaces or application data are deleted automatically.


### Journal admission and final authorization

The startup coordinator checks cancellation and the current Guardian
authorization under its exclusive session lock before recovering an abandoned
session and again before creating a new one. A cancellation before admission
now returns None without creating a terminal session, and an explicit denial
raises PermissionError. Previously admitted sessions still preserve observed
outcomes and record their interruption. A final check after the last storage
boundary check prevents a passing result when revocation is observed at that
point. Failed checks retain precedence. These checks do not make separate
journal and Guardian transactions atomic; revocation after the final check
can still race with a write. A completed recovery is not undone if revocation
is observed before new session creation.


### Mandatory approved runtime for candidate execution

As a security-audit hardening step, worker execution and publication of
new worker requests require a valid independently approved runtime_sha256
in the root-controlled worker.json. Legacy configurations still parse for
diagnostic purposes, but cannot signal or execute a validation job.
The existing runtime tree measurement must match the approved digest
before candidate checks start. Provision a newly approved UUID with a
reviewed runtime digest; do not rewrite an existing session marker.
This is a compatibility change for previously optional runtime identity.
The fingerprint remains a bounded observation of a stable root-controlled
tree, not cryptographic runtime attestation, a quota, or proof of native
isolation. Existing historical reports without environment receipts remain
readable. No automatic approval, runtime installation, or permission
expansion is introduced.


### Opt-in Linux ownership and export boundary tests

Only in an isolated, disposable privileged Linux environment, run the
reviewed tests with NEXUS_TEST_LINUX_UIDS=1. Do not run unreviewed branch
code as root on the actual host. The new test_selfdev_linux_export.py
exercises publication as a distinct non-root worker UID, reading as the
maintenance UID with the dedicated supplementary reader group, denial
of write/publication to maintenance, denial of all three operations to
the application UID, and refusal of an unsafe summary mode. It uses
temporary synthetic data and numeric UIDs/GIDs, not real service
accounts, and removes its fixture. Ordinary unprivileged CI skips this
opt-in test. This exercises kernel discretionary access control and the
actual summary codec; it does not activate systemd, validate the
configured host groups or establish Bubblewrap containment.


### Read-only native host preflight

Before provisioning any service, run from a reviewed checkout as the ordinary
Linux application user (without sudo):

```sh
python3 scripts/maintenance/native-preflight.py
```

The standard-library diagnostic emits a versioned JSON report. Exit 0 means
only the sampled host prerequisites were met; exit 1 means at least one was
blocked or unavailable. It checks Python 3.12+, non-root identity, fixed
/usr/bin utilities, systemd PID 1 and running state, cgroup v2 controllers and
mount read-only flag, a short real unprivileged user-namespace probe, and the
minimum 1 GiB/4096 free inodes on /var/lib. A degraded systemd state is
conservatively not considered ready. Subprocesses have fixed arguments and
five-second timeouts. No install, account creation, network call, service
activation, policy change or candidate execution. The cgroup mount check
does not imply the user can write controller files. The disk threshold is
a minimum observation, not enough capacity for every offline bundle.
Namespace success for the application user does not prove the service
worker can create namespaces under its actual systemd restrictions.

Service activation, sandbox verification and job provisioning are always
reported false by this diagnostic; they require independent operational
evidence. Unit tests can be run without root:

```sh
python3 -m unittest discover -s scripts/maintenance -p test_native_preflight.py -v
```



### Explicit offline preparation entry

The reviewed launch-prepare.py is an administrator-selected alternative entry
for the existing dedicated worker service, not a new agent action or service
enabled at startup. It requires the exact root-controlled worker.json,
including the independently approved runtime digest, and a separate
root-controlled /etc/nexus-maintenance/prepare.json containing the exact
canonical job marker bytes produced by _payload(load_job()) (no trailing
newline). Review the manifest, revision, catalogs, UID tuple, session and
runtime independently before approving those bytes; do not derive trust
from an unreviewed candidate. Removing or replacing the preparation marker
revokes the next cooperative authorization check.

Provision stable administrator-controlled input roots
/opt/nexus-validation-worker/source and /opt/nexus-validation-worker/bundle
with protected root-owned ancestors, the existing private worker state and
jobs directories, and the reviewed launcher under /opt/nexus-maintenance.
The source and bundle must match the approved manifest and catalogs and
remain stable during preparation. Capacity planning must cover all six
copies, not just the minimum disk gate.

On a disposable reviewed system, stop the worker path watcher and ensure
that no worker or candidate process remains. The administrator can select
the preparation launcher using a temporary override of the existing worker
unit's ExecStart (reset the previous directive, then use
/usr/bin/python3 -I -B /opt/nexus-maintenance/launch-prepare.py). Preserve
the worker UID, all resource limits and isolation; do not run the launcher
as root or through a separate unrestricted shell. Run the unit manually
under the existing cgroup. After successful preparation and inspection,
remove the temporary override, reload the reviewed normal worker unit
and withdraw the preparation marker. Re-enable the normal path watcher
only following separate authorization for execution.

Preparation checks the exact UID, approved digest, protected marker,
quiescent cgroup, disk admission and shared exclusive journal lock. Existing
recorded sessions and unresolved running sessions are rejected. The helper
copies only independently catalogued source and dependency bytes; its
Guardian policy grants only snapshot and offline preparation. Preparation
never arms a live grant, publishes an execution request, invokes a candidate,
installs packages, or approves a repair. A later validation still needs the
normal live maintenance authorization and runtime digest measurement.
Revocation and disk checks are cooperative; a partial staging tree can
remain after failure, and no quota, installer, or native operational
attestation is introduced.


### Declarative account and directory provisioning

The optional nexus-maintenance.sysusers.conf and
nexus-maintenance.tmpfiles.conf are administrator-reviewed templates for
a **fresh disposable deployment**. They do not install or activate units.
The former declares two non-login service identities and separate client,
configuration, request-reader and result-reader groups. The latter sets
root-owned configuration/runtime parent directories to 0750, the private
worker jobs directory to 0700, and the directional request/result exchange
directories to 2750 with their respective reader groups. The state and socket
directories remain managed by the existing systemd units.

Before applying anything, independently inspect existing users, groups,
membership, ACLs, links, directories and ownership. These templates are not
an account collision detector or migration tool. Sysusers can reuse existing
accounts; tmpfiles can adjust an existing directory's metadata. Do not use
them to repair an untrusted or previously provisioned live installation.
They must come from the reviewed trusted package, not the agent checkout.

On a disposable deployment, the administrator may install the reviewed
templates as /etc/sysusers.d/nexus-maintenance.conf and
/etc/tmpfiles.d/nexus-maintenance.conf and explicitly apply those named
configurations using systemd-sysusers and systemd-tmpfiles --create,
respectively. Inspect the resulting account database, supplementary groups
and directory metadata before proceeding. No application user is enrolled
by the templates; separately approve membership in nexus-maintenance-client
only, never in the config, worker, request or result groups. The service
accounts must have the declared minimal supplementary memberships; check
the effective identities and groups under the actual units.

The reviewed root-owned runtime and approved input trees, configuration
files (root-owned mode 0640, nexus-maintenance-config group), independently
approved job digest/marker, offline dependency catalogs and live approval
still require separate provisioning. No automatic installation, policy
expansion, approval, worker start, or recurring job creation is introduced.

The opt-in test_provision_templates.py invokes the real systemd-sysusers
and systemd-tmpfiles tools with an isolated temporary --root, verifies
identities, groups and directory metadata, reapplies the configuration and
checks preservation of a synthetic existing file. It probes permissions
with real non-root numeric UIDs/GIDs, including application membership in
the client group. Run only in a disposable privileged Linux environment
with NEXUS_TEST_LINUX_UIDS=1. No host accounts or services are changed by
the test. This is evidence of declarative provisioning and Linux DAC,
not of native service activation, ACL safety or sandbox containment.


### Stage the reviewed maintenance release

The staging utility collects only the fixed maintenance package, launchers,
systemd units and account/directory templates from the exact locally present
Git commit selected by the administrator. Run the reviewed utility as an
ordinary user, using a trusted local repository and a new absolute destination
under a protected directory owned by that user. For example (replace the
placeholder with the independently reviewed full commit ID):

```sh
python3 scripts/maintenance/stage-maintenance.py \
  --repository "$HOME/NEXUS" \
  --reviewed-commit REVIEWED_FULL_COMMIT_ID \
  --destination "$HOME/nexus-maintenance-stage"
```

The 45-file allowlist excludes the application, development tools, user
data, configuration secrets, approved job markers and candidate runtime
image. The staging helper verifies Git blob identity, regular-file type,
size and completeness, refuses symbolic refs and existing destinations,
and writes a private install-layout tree plus release-manifest.json with
SHA-256 hashes. It reads Git objects, not the worktree, and invokes only
local Git plumbing with transports disabled. A failed staging operation
can leave private partial output; inspect it and select a new destination
instead of overwriting it.

The manifest is evidence of staged bytes, NOT independent approval or a
signed release. Before privileged installation, the administrator must
independently verify the commit and manifest, inspect the actual protected
installation paths and copy only reviewed bytes with the required root
ownership and group-readable runtime modes. Do not run the staging helper
as root. This does not copy anything into live /opt or /etc, create users,
install Python or other dependencies, enable services, generate approvals
or provision the worker's offline rootfs, source or dependency catalogs.
The fixed module allowlist must be updated and verified when service imports
change. Integration of installed launchers still requires native validation.

Test with an ordinary Linux user and local Git:
```sh
python3 -m unittest discover -s scripts/maintenance -p test_stage_maintenance.py -v
```


### Fresh installation of reviewed maintenance files

The optional install-maintenance.py is a **fresh installation only** tool,
not an updater or automatic escalation path. Use a separately reviewed,
administrator-owned copy of this installer, run with isolated Python
(`python3 -I -S -B`). Never run an agent-controlled checkout as root.
The administrator must independently approve the exact revision and
SHA-256 of the complete staging manifest; the manifest digest generated
by staging is not approval on its own.

Before installation, independently provision the two service identities,
configuration group and the empty root-owned /opt/nexus-maintenance
directory (mode 0750, nexus-maintenance-config group). The standard
/etc/systemd/system, /etc/sysusers.d and /etc/tmpfiles.d directories
must already exist under protected root-owned ancestors. The account
and directory templates may be applied directly by the administrator
for initial provisioning without first installing their persistent
copies at the destination. The installer refuses existing target files,
including already-installed templates, and a nonempty runtime directory.
Verify there are no running services, existing alternative units,
drop-ins, unsafe mounts or unexpected identities before proceeding.

The administrator supplies --stage, --reviewed-commit and
--expected-manifest-sha256. No arbitrary destination is exposed by the
CLI. The installer uses an independent 45-file allowlist and checks
the complete manifest, source mapping, file types, sizes and every
SHA-256 before any installation output. The bounded verified bytes
are held in memory for copying. Destination ancestors must be
root-controlled; writes use exclusive creation and do not follow
symlinks. Runtime files are root-owned mode 0640 and runtime directories
mode 0750 with the configuration group; unit and template files are
root-owned mode 0644. Existing directories are not modified.

No source code is imported, no package manager or network is invoked,
and no accounts, approvals, jobs or service activation are performed.
This is not an atomic multi-file transaction: a failure can leave a
partial installation. Do not activate it, blindly retry, or delete
existing host data. Inspect and resolve it independently. Verify the
installed bytes and effective service permissions before activation.
The installer does not build the worker rootfs, catalogs, approved
configs or jobs; it is not a native sandbox attestation.

The alternate installation root is available only to the Python test
entry, not the CLI. The opt-in test_install_maintenance.py exercises
a disposable alternate root, verifies file contents and ownership,
real non-root read/write access, exact inventory agreement with
staging, and rejection of invalid inputs. Privileged cases are
skipped in ordinary unprivileged CI. Do not run unreviewed tests as
root on a live system.
