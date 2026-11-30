# Local CI/CD

## Managed release launcher (supervised provisioning)

The launcher is deliberately not enabled by any timer. It starts an already
provisioned release; it does not download, build, approve, or install code.

The stable data root is `${XDG_DATA_HOME:-$HOME/.local/share}/nexus` before
launch. Under this root the reviewed release layout is:

```text
security/guardian.db
security/migration.lock
managed/
  current -> releases/<full-commit-sha>
  releases/<full-commit-sha>/
    approved-release
    apps/backend/.venv/bin/python
    apps/desktop/src-tauri/target/release/nexus-desktop
  state/<full-commit-sha>/nexus/foundation/
```

The trusted provisioning process must create private directories (0700),
security files and approval markers (0600), install reviewed artifacts, and
prepare compatible per-release data. The launcher does not create approval
markers. A marker is a trusted local provisioning assertion, not a signature
or proof of artifact integrity. The launcher refuses pending installations,
invalid pointers, missing approval markers, or absent security state.
The backend and desktop share release-specific XDG data while the backend
continues to use the same independent Guardian database.

Do not use this launcher with unreviewed builds or during an installation
transaction. It does not yet coordinate with an exclusive lifecycle lock,
start/stop desktop processes as a group, provide a health-gated publication
barrier, or verify signed build provenance. Do not enable unattended
installation until those requirements and native Linux validation are met.


## Discovery modes

Install update_settings.py alongside monitor.py in the trusted monitor directory
before replacing monitor.py. Stop both discovery timers while replacing the
files. The existing remote service still requires the explicit allow-network
marker; the monitor checks it again before fetching. No mode grants network
access or installation permission.

The trusted local command `python3 ~/.local/lib/nexus-local-ci/update_settings.py`
shows the requested mode. Pass disabled, manual, supervised or autonomous to
persist that preference. Default is supervised. Manual discovery requires
the monitor's explicit --manual flag; disabled blocks even manual discovery.
Autonomous is only a stored preference until installation safety gates are
implemented and validated. Changing modes or removing the network marker
affects subsequent checks, not a Git fetch already running. The current
remote timer must still be stopped to interrupt an in-flight fetch.


## Release integrity gate

Install release_integrity.py beside launch-managed.py. Trusted provisioning must
retain the SHA-256 returned by tree_digest(release) in
managed/approvals/<commit-sha>.sha256 (private directory 0700, file 0600).
The launcher refuses an absent or mismatched digest. The inventory includes
file content, permissions and directory entries, including approved-release.
Use a quiesced staged tree containing only ordinary files and directories:
symlinks, hard links, special files and group/world-writable entries are rejected.
Package Python environments with actual copies rather than cache hard links;
ordinary venv layouts may need conversion. Real packaging is not yet validated.

A digest is not a signature or independent build provenance. The staging and
approval directories must remain outside candidate write access, and the
trusted provisioning process must coordinate with a lifecycle lock. This check
does not protect against arbitrary same-user writers after verification.
Unattended installation remains disabled.


## Managed service lifecycle

The trusted managed_services.py controller coordinates the two new user units:
nexus-managed-backend.service and nexus-managed-desktop.service. It uses the
same install.lock as the transaction controller, checks the persistent Guardian
generation, starts the backend first, checks its authenticated loopback health
and expected release SHA, then starts the desktop if requested. Startup errors
stop both managed units. The stop command is available even during installation.

Neither unit has an Install section: do not enable these as independent startup
services. They require reviewed and provisioned releases, a shared stable
security root, and, for the desktop, a graphical user session. Install all
trusted launcher dependencies together and use the same XDG_DATA_HOME in the
controller and user systemd environment. Stop any existing unmanaged Foundation
instance before testing. The controller does not stop processes outside its
two known units.

Use the controller only for already published releases. During a pending
installation the launcher still refuses to start; a separate isolated candidate
health check and publication/recovery adapter are required before wiring the
transaction controller. Direct systemctl starts are not a supported substitute
for the lifecycle controller. The health identity is a deployment sanity check,
not signed provenance. Systemd and the graphical session must be tested on
the target Linux before enabling installation.


## Isolated validation preflight

Run `python3 scripts/local-ci/sandbox-check.py --toolchain` as the normal user
to diagnose the exact minimal sandbox before approving candidate validation.
It checks network namespace separation, host-home and session socket isolation,
then the system executables required by the current plan. Selenium is resolved
by the locked backend environment with an offline uv overlay at smoke time.
It does not execute candidate code, install dependencies, or authorize a merge.
`system_tools_present` does not certify dependency caches or builds.
The validator records a blocked preflight instead of launching candidate
commands when the probe fails.

Use a dedicated private report directory (0700) on persistent storage, not
a RAM-backed /tmp. The candidate archive and source are staged in an isolated
temporary subdirectory there and cleaned up; its source and a fresh disposable
HOME are mounted into the candidate sandbox, not the reports or host home.
The disposable HOME persists only between checks of that one validation. Do not point the report
directory at an untrusted or shared location.

The current sandbox does not mount the user's uv/npm/Rust caches, rustup,
credentials, or user-local toolchain. The reviewed offline dependency seed described below supplies copies instead of
mounting personal caches. Native verification of dependency completeness is
still required. Do not substitute host execution for sandbox
acceptance, and do not grant broad home access to solve missing dependencies.
Automatic installation and integration remain unavailable.

The first native preflight on EndeavourOS confirmed isolation and found the
system executables except tauri-driver. No system Selenium installation is
required by the corrected plan. Offline overlay resolution, toolchain versions,
and dependency-cache provisioning still need native verification.


## Explicit offline dependency seed

The trusted operator can provision a private `offline-bundle` directory alongside
the private reports directory. The helper `offline-bundle.py` is executed outside
candidate code and only with explicit, reviewed local sources. Its arguments
are `--destination`, `--driver`, `--uv-binary`, `--uv-cache`, `--npm-cache` (the _cacache
subdirectory only), `--cargo-registry`, `--uv-python` and
`--confirm-reviewed-cache`. Do not pass caches containing private packages,
credentials or other confidential content: candidates can read the copied
packages. Do not run during cache mutations. The helper does not download
anything or execute package code. It refuses broad paths, overlapping paths,
escaping links and special files; the persistent copy has independent inodes
and a SHA-256 inventory. It will not replace an existing seed.

For each candidate the trusted executor verifies the manifest and copies the
seed into that validation's disposable HOME before the toolchain probe. The
driver is located in the disposable HOME's .local/bin; UV uses Python 3.12
without downloads and copies packages rather than linking to the seed.
The persistent seed, host HOME and report directory are never mounted into
candidate commands. Only the disposable HOME and staged source are writable
by those commands. Missing tools or an invalid seed block execution.
The inventory is not signed provenance or protection against a concurrent
same-user attacker. A copied cache can be incomplete, incompatible with the
candidate's lockfiles, or contain stale package metadata. A seed inventory
and toolchain preflight are not proof that any build passed.
Automatic installation and integration remain unavailable.

UV cache snapshots omit cached virtual environments identified by an ordinary
pyvenv.cfg in archive-v0, the versioned environment/interpreter/build buckets,
and references to those omitted entries. Package archives and wheel references
remain available; any other escaping symlink still blocks provisioning. The
original cache is never modified or pruned. The seed report counts omitted
entries; offline dependency completeness must still be demonstrated by builds.

Managed UV Python minor-version aliases (for example cpython-3.12-linux-x86_64-gnu)
are recreated as relative links only when they resolve to a matching, owned,
versioned installation directory directly inside the reviewed Python source.
External, mismatched and other absolute links are rejected. The original
Python installation is not changed. The seed report counts relocated aliases.

The seed must include the explicitly reviewed UV executable used to prepare
its cache (`--uv-binary`). Seed-backed preflight reports UV path and version
and rejects fallback to /usr/bin/uv. The original EndeavourOS diagnostic
observed host UV 0.13.7 and system UV 0.13.10 with differing offline results;
matching the executable and cache location is required before retrying builds.
This does not by itself prove cache compatibility. Older seeds must be
reprovisioned to include the executable. No system binary is replaced.

The sandbox generates a minimal read-only guest /etc for localhost lookup and
synthetic user/group records. Name lookup uses files only; no host /etc,
resolver configuration or session sockets are mounted. The network namespace
remains isolated. The isolation probe verifies loopback-only localhost answers
and absence of resolv.conf before candidate checks. This addresses the native
Vitest EAI_AGAIN localhost failure without enabling external DNS.

The isolated compiler uses two Cargo jobs, two release codegen units (one for
release build dependencies), and a two-thread Rayon pool. This addresses the
observed rustc EAGAIN helper-thread/ctrl-C-handler failure under the supervisor
CPU quota and task cap without raising MemoryMax or TasksMax. Cargo check has
a 1800-second deadline and release build 2700 seconds; other checks retain
900 seconds and the overall supervisor deadline remains at most 7200 seconds.
These settings bound normal tool concurrency, not arbitrary candidate behavior;
the systemd service remains the enforcement boundary. Native retest required.

Before any candidate build, a standalone graphical preflight runs Xvfb and
checks a usable font and gtk_init_check inside a disposable isolated HOME.
Run sandbox-check.py --graphics to diagnose this without cloning the seed or
compiling. Guest Fontconfig references only /usr/share/fonts and a disposable
/tmp cache; /var/lib/xkb is an empty guest directory. Xvfb stderr is exposed
in the probe and native smoke. No host /etc, X11 session, or network is shared.
Graphical preflight success is not proof of WebKit or full desktop smoke.

On EndeavourOS with NVIDIA, the graphical probe exposed an Xvfb SIGSEGV in
libnvidia-egl-gbm/libEGL_nvidia and a missing /tmp/.X11-unix directory.
The sandbox now creates a private sticky X11 socket directory (1777), selects
only the Mesa EGL vendor via its standard GLVND manifest under /usr/share,
selects Mesa GLX and forces llvmpipe with two rendering threads. These settings
apply only to the isolated validation environment; no GPU device, host X socket,
real /etc or desktop session is shared. The probe checks the socket directory
mode and Mesa manifest in addition to fonts and GTK. It still fails closed if
Mesa or Xvfb cannot initialize. No host driver changes or WebKit sandbox bypass.

The 7c21a74 native run passed graphical preflight and all eight preceding
checks, but the smoke exited 1 immediately after the UV overlay installation
without a traceback. Reopening /dev/stderr from xvfb-run may fail when stderr
is an inherited systemd journal socket rather than the pipe used by preflight.
The native smoke now uses a private mktemp file in the guest /tmp for Xvfb
logs, prints its last 16 KiB to inherited stderr, cleans the file and preserves
the actual exit code. Python runs unbuffered; the executor logs check start
and exit status. This avoids reopening the journal descriptor. The exact
previous failure still needs a journal-backed diagnostic to confirm.


## Reviewed artifact staging (no activation)

stage_release.py accepts only an independent, quiesced, operator-reviewed
release tree with the existing backend/desktop executable layout, and an
exactly pinned private acceptance report. It verifies the complete trusted
validation-plan command list and successful exit codes, exact base/head,
executor and offline seed hashes, and the report hash. The report must have
integration_allowed=false. Provide --root, --source, --report, --base, --head,
--artifact-sha256, --report-sha256, --executor-sha256, --seed-sha256 and
--confirm-reviewed-artifact explicitly. No network, current pointer change,
state migration, service launch, or installation takes place.

The operator must independently review the artifact and establish provenance:
a successful report alone does not identify artifact bytes. Staging checks
the supplied artifact digest before and after an independent copy, rejects
candidate-supplied approval markers, holds install.lock, and creates a
trusted marker, receipt and external release digest. The digest is published
last. Existing releases/approvals are never overwritten; interrupted staging
can leave an orphan requiring manual inspection. The receipt is not an
installation approval. The acceptance validator still discards build output;
portable release packaging/export and a concrete health/publication adapter
are separate outstanding tasks.

Managed service startup now checks the persistent emergency-stop marker and
stop/resume generation as well as the SQLite state. Rollback clears its
durable pending marker before publishing the recovered version, and stops
the version if publication fails. This is transaction logic, not evidence
of real deployment or rollback. Autonomous installation remains disabled.


## Export from the successful validation run

The explicit acceptance flag --export-release requests a local package after
all nine checks pass. The trusted executor copies only the backend package,
installed backend dependencies, the matching managed CPython 3.12 distribution
from the unchanged reviewed seed, and the compiled desktop executable. Internal
Python-distribution links are materialized as independent ordinary files;
escaping links, special files, cycles and oversized trees fail closed. The
package uses runtime/python/bin/python3.12 rather than a venv whose pyvenv.cfg
points at the sandbox HOME. It is portable between paths on the compatible
Linux host, not across arbitrary Linux distributions or CPU architectures.

A separate sandbox mounts the assembled package read-only at /release with
a fresh HOME, no dependency cache, and disposable application data. It verifies
Python prefix, imports and authenticated backend health/release identity.
The trusted executor verifies the package digest before and after this probe.
A successful export is published under acceptance-reports/artifacts with a
unique name and its exact digest in the report. Export failure blocks an
export-requested acceptance. No approval marker or activation is produced.
stage_release.py now requires this report-bound digest and package format;
older acceptance reports cannot authorize staging. The graphical smoke still
runs on the compiled desktop before export, not on the final packaged tree.
Native relocation/health and export are not yet validated.


## Per-release state preparation

The trusted backend primitive local_update_state.prepare_state runs under
the installation lock, after all state writers are stopped. It inventories
private release-specific XDG data, refuses symlinks, hardlinks, special
files, security databases and unknown files, and requires the operator to
review every non-transient file (including vault notes and configuration).
An explicitly empty allowlist is supported for database-only installations.
The original database is snapshotted and verified; SQLite WAL/SHM are handled
by the backup operation, not copied as files. The API token is not carried
forward. The verified backup and its digest receipt remain independent of
both releases. Recovery publishes a NEW per-release data directory with
the recovered database, reviewed files and empty directories, never
overwriting existing state or changing current. Guardian state is not
copied or reverted. Failed preparation may leave a diagnostic backup,
but never a partially published state directory.

This primitive does not establish quiescence by itself, launch a candidate
or authorize deployment. A concrete lifecycle and publication adapter
must enforce the caller requirements; native tests remain pending.

### Python distribution dependencies

Native acceptance a7d1021 passed all nine build/test checks but export failed
because the reviewed CPython distribution includes preinstalled site-packages.
The exporter now skips that exact subtree before copying, rejects alternate
links into it, and populates site-packages solely from the locked backend
environment. No persistent seed is altered. The reduced diagnostic uses a
deliberately nonfunctional desktop placeholder, tests relocation and backend
health only, discards all output and never generates an acceptance report or
release approval. Full export acceptance remains mandatory.


## Supervised installation controller and native lifecycle acceptance

Run managed-install.py only from an independent, explicitly reviewed
controller checkout with the matching backend nexus modules. Never execute
controller code from a candidate package. Normal user only; automatic and
autonomous installation remain disabled. The controller requires exact
installed launcher/helper bytes, loaded matching user service fragments
without drop-ins, default systemd XDG_DATA_HOME and a pre-existing stable
Guardian database with its migration marker. It does not install service
files, enable units, reset security, or stop unmanaged processes.

Stage an artifact first using stage_release.py and the exact successful
export report. For an existing managed installation, use
managed-install.py inventory to list the files requiring review, then
managed-install.py install with --base, --head, --report, --report-sha256,
--executor-sha256, --seed-sha256, --artifact-sha256, one --config-file
per reviewed file, --confirm-code-security-review and --confirm-install.
The operator must independently review provenance, security and all
state writers; the controller can quiesce only the named managed services.
The configured mode must be manual or supervised. A fresh single-use
Guardian grant is bound to the exact base/head pair. The transaction
verifies the staged receipt and release digest, stops the managed services,
prepares a verified independent backup and recovered data, probes a copy
of the restored state in a bounded, rootless transient service with no
network or live security data, and starts the published managed services
only after the durable pointer transaction commits.

On prepublication failure, stop services, restore the previous pointer,
verify the previous release and state, and republish only if the Guardian
generation is unchanged. A persistent stop revokes further publication.
For an interrupted transaction, managed-install.py recover
--confirm-recovery restores the previous selection without restarting
after revocation. If publication fails AFTER the commit point, stop
services and preserve both states and the selected new version for
explicit review; automatic rollback at that point could lose accepted
writes. No automatic restart is configured. Use --backend-only if the
desktop graphical session is not available. Desktop launch status alone
is not a full graphical acceptance test.

Initial provisioning is separate from an update. Stage the first release
from its export report, initialize the stable Guardian using a reviewed
existing Foundation installation, and prepare a separately reviewed,
quiesced private XDG state tree (not the entire home directory or live
XDG tree). managed-install.py bootstrap takes the same report pins and
review confirmations plus --source-state and --confirm-quiesced-bootstrap.
It imports the reviewed files/database, verifies the restored state and
selects the initial release only if there is no existing current pointer.
It never starts services. The source tree remains unchanged. Legacy
application data and external configuration migration are explicit
operator tasks, not silently imported or overwritten. If bootstrap fails,
preserve any orphan state/backup for inspection.

native-lifecycle-test.py takes --base-report, --head-report, --base,
--head and --confirm-fixture-test. Both reports must describe the exact
chain of two real packages. It uses only synthetic memory/vault data,
a disposable Guardian and uniquely named rootless systemd services,
private Unix socket transport and isolated networking. It exercises the
real installer, staging, snapshot/recovery, restored-state probe, actual
backend publication, an intentionally incompatible candidate database
rollback, and interrupted recovery after emergency stop. The production
service/transport boundary is replaced only in the test fixture; the
production TCP port and desktop service are not used. This complements
the native graphical smoke, but does not establish real production
desktop service activation, compatibility with all host libraries, or
migration of a user's legacy installation. All new code requires native
acceptance before enabling production installation.

## Managed desktop graphics compatibility

Native operator trial on EndeavourOS, Wayland, Intel i915 and NVIDIA RTX 2050:
with NEXUS_WEBKIT_SOFTWARE=1, Wayland and XWayland both rendered normally
when WEBKIT_DISABLE_DMABUF_RENDERER=1; XWayland without the DMA-BUF workaround
showed a black window. The managed desktop service sets both environment
variables locally. It does not force GDK_BACKEND, change GPU drivers, change
session type, or change the backend service environment. This conservative
compatibility default may reduce graphics performance on other systems.
The existing exported 26ccfa4 executable already supports the WebKit flag;
no change to that executable is required for a graphics retest. A new release
still requires acceptance for its own exact commit. Permanent unit installation
and activation must be reviewed separately; no global environment changes.
