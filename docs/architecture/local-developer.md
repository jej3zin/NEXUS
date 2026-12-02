# Local Developer (issue #47)

The desktop records and read-only sandbox operations work without a remote or token. The trusted terminal controller is intentionally not registered as an agent tool or HTTP approval endpoint. Run it from the installed backend environment as the local operator:

```sh
python -m nexus.developer_controller demo init
# Place files in ~/.local/share/nexus/foundation/workspaces/demo (or XDG_DATA_HOME).
# Stage the specific files with local Git, then:
python -m nexus.developer_controller demo commit "Initial commit"
python -m nexus.developer_controller demo branch feature
# Edit and stage the intended files, then commit.
python -m nexus.developer_controller demo commit "Feature"
python -m nexus.developer_controller demo review main
# Switch to main using local Git; merge requires the exact recorded base and head.
python -m nexus.developer_controller demo merge REVIEW_ID
python -m nexus.developer_controller demo release v1.0.0
python -m nexus.developer_controller demo backup > developer-backup.json
# Restore only into an initialized, empty, disposable Foundation profile:
python -m nexus.developer_controller demo restore developer-backup.json
```

Review and write commands require terminal confirmation and Guardian authorization; no non-fast-forward merge is provided. Restored approval records are reopened. Source archives and SHA256SUMS are exported into the private Foundation developer-exports directory. A source archive is not a compiled package.

Execution uses fixed tasks, Bubblewrap namespaces, no host credentials or network, read-only workspace for tests, and process resource limits. No fallback to unsandboxed execution. Git write operations and artifact output use specifically scoped writable mounts. Bubblewrap/prlimit availability was tested by the operator on EndeavourOS, not this implementation.

Known outstanding requirements: versioned build manifests and persisted SHA-linked execution logs, fully interactive desktop Git approval, repository import and patch staging, conflict resolution, compiled packages, optional GitHub adapter, #48 integration, aggregate resource isolation and end-to-end native validation. Separate-process Guardian stop/resume races and review/merge concurrency need further hardening before production. This is not full acceptance of #47.


## Local test evidence (manifest v1)

The fixed Python unittest task, when invoked by the authenticated Developer API,
requires clean Git status (including ignored files) and a valid HEAD before and
after execution. The local SQLite history records the observed SHA, fixed
command manifest, duration, exit code, state and SHA-256 of the stored UTF-8
log (up to 1 MiB). A changed source or interruption is never marked passed.
A crash may leave a running entry; it is not a successful run. A zero exit
code is only the subprocess result, not evidence of test count or coverage.
The host can still edit the checkout outside the controller lock; clean checks
are not an immutable snapshot. Logs may contain sensitive project output;
they remain local and are shown only via authenticated read endpoints, not
included in record exports. The full database backup includes run history.
The history is capped at 100 entries and refuses further recorded tests at
capacity pending an explicit retention/export workflow. No automatic deletion.
Compiled builds and artifact attestation are not provided by this test runner.


## Fixed offline Python bytecode build

`python -m nexus.developer_controller demo build-python COMMIT_SHA` requires
the exact current HEAD, terminal confirmation and scoped Guardian approval.
It archives that revision using sandboxed Git and compiles regular Python
archive members without extracting or importing project code. The fixed
compiler runs in the existing sandbox, produces a bounded ZIP of PEP 552
bytecode, and records the compiler version, bytecode magic, commit and
SHA-256/size of both files in manifest v1. The completed directory is
published under private developer-exports; an existing build is not overwritten.
`verify-build COMMIT_SHA` checks the local manifest and artifact bytes.
This is integrity checking, not a signature or independent attestation.
The archive follows Git archive semantics (including export attributes),
the bytecode is interpreter-specific, and no dependency resolution,
wheel creation, native compilation or installation is claimed.


## Local source import

`python -m nexus.developer_controller demo import-tar /absolute/source.tar`
imports an explicitly chosen uncompressed TAR into a **new** private
workspace. Approval is scoped to the SHA-256 of the bounded bytes and the
destination name. The importer rejects absolute/traversal paths, Git metadata,
links, sparse/special files and duplicates; it limits source size, file count
and path depth. Only regular file contents and directory structure are copied,
not ownership, permissions, hooks, remotes or repository history. Guardian
checks continue during copying and before publishing. Git init runs in the
existing sandbox with an empty template. No commit, execution, dependency
install or network access is performed automatically. Failure discards staging.
The supplied archive should contain only intended project files, including no
credentials. This is source import, not a full Git history migration.


## Restricted local patch staging

`python -m nexus.developer_controller demo stage-patch /absolute/change.diff`
accepts bounded UTF-8 Git textual diffs for regular non-executable files
(additions, deletions and modifications). Binary patches, renames, mode changes,
submodules, unsafe paths and terminal control characters are rejected.
A clean index and worktree, exact HEAD and successful sandboxed Git apply
check are required. The exact patch is shown as escaped text, and approval is
bound to its SHA-256, HEAD and workspace. Rechecks precede index-only staging
with Git apply --cached. The patch bytes enter the sandbox via stdin, not
through a host file mount. No commit, worktree update or merge is automatic.
The working tree can differ from the staged index afterward; inspect both
before committing. Concurrent external Git processes and interrupted writes
remain a limitation; do not retry blindly after a failed operation.


## Availability integration (#48)

The coding area and developer switch independently gate fixed Developer tasks
and the trusted terminal controller. The shared SQLite availability revision
is checked together with Guardian state at admission and during subprocess
polling. Disabling and re-enabling cannot revive an existing operation ticket.
The terminal controller retains its initial ticket across multi-step commands
and confirmation. Record/history API reads remain available under Guardian
permissions; disabling an agent is not a grant of authority. Developer tasks
are not submitted to the general advisory queue, and that queue does not
count local Developer subprocesses. Cancellation is cooperative at checkpoints;
already completed writes are not rolled back.


## Local Git history import

`python -m nexus.developer_controller demo import-bundle /absolute/history.bundle --branch main`
imports a bounded standalone SHA-1 Git bundle v2 into a new workspace. The
operator explicitly selects a branch; approval binds the bundle SHA-256,
branch, commit and target. A fresh repository with an empty template receives
objects using isolated Git bundle verify/unbundle; no original configuration,
hooks, remotes or credentials are copied. Git fsck verifies objects and the
selected tree is checked for safe regular paths, file modes and size limits
before checkout. Only the selected branch is recreated (not all refs or tags).
The selected branch's reachable history is preserved. Other objects may be
present in the pack. Source history can contain secrets or hostile content:
review it before running any code. No project code is automatically executed.
Only the selected checkout is bounded by aggregate logical file size; aggregate
pack expansion and disk use still require stronger resource isolation.


## Conflict preview and reviewed resolution

`conflict-preview OTHER_COMMIT_SHA` runs Git merge-tree after scoped terminal
approval. It may write Git objects but does not switch branches, update the
index, or apply a merge. Conflicts are returned as paths; no automatic choice
of ours/theirs is made. Unsupported or oversized output is rejected.

A human may resolve conflicts in a separate branch using local Git.
`review-resolution '{"base":"BASE_SHA","other":"OTHER_SHA","candidate":"MERGE_SHA"}'`
requires an existing candidate with exactly those two parents in that order.
Both parent diffs are displayed as escaped text before confirmation, and the
candidate checkout is checked against regular-file and size restrictions.
The resulting review binds base and candidate; the existing merge command
requires a clean checkout and fast-forward to that exact approved candidate.
No automatic merge or conflict resolution is performed. Object writes and
external Git activity remain subject to the documented resource and concurrency
limitations.


## Native review approval (Linux)

The Developer panel may request a native review for exact base and candidate
commits. The authenticated endpoint does not accept a confirmation flag or
an approval token. The backend obtains a bounded textual diff through the
read-only sandbox and opens the fixed system `/usr/bin/zenity` text dialog
with an explicit checkbox and cancel option. Only successful human confirmation
within 60 seconds, an unchanged Guardian/availability ticket and a scoped
Guardian grant permit an atomic approved review record with SHA-256 of the diff.
Cancellation, unavailable GUI, timeout, unsupported diff or stopped agent
do not approve. No code or merge is executed. Other write operations remain
in the terminal controller. Requires Zenity installed by the operator and a
backend process with access to the trusted graphical session; there is no
silent fallback. This is not isolation from a compromised same-UID OS process.
Native display, actual cancellation, sandbox and end-to-end testing are required
before production acceptance. 


## Desktop conflict editor

For an existing local merge, the editor inspects one regular text file with
all three Git index stages. It shows base/ours/theirs and an editable draft.
A snapshot identity binds the workspace, path, HEAD, MERGE_HEAD and all
three blob SHAs. The backend rechecks that identity, requires a native
Zenity confirmation showing all versions and exact proposed text, then
writes a blob and stages only the selected resolution. It does not modify
the worktree or create a commit. Binary, missing-stage, executable and
oversized conflicts are unsupported. Review the index and worktree before
finishing the merge manually. External Git writers and interrupted writes
remain a limitation. Native E2E and cancellation tests are required.


## Portable native Linux build

`build-native COMMIT_SHA` builds a committed root `main.c` using the fixed
system C compiler, with the exact source blob verified before approval.
Only those source bytes are passed into an empty read-only sandbox workspace;
no project build scripts, custom flags, mutable local headers, dependency
downloads or generated program execution. The output is a 64-bit native ELF
(x86_64 or aarch64), a portable TAR with bin/program, a build log and a
versioned manifest binding the source and commit, compiler, architecture and
artifact SHA-256 hashes. `verify-native COMMIT_SHA` checks those files and
the archived executable. The binary may require compatible system libraries.
No package-manager installation, Tauri bundle or native multi-file project
build is provided by this profile. The system compiler must already exist.
Compilation in the actual Bubblewrap environment still requires validation.


### Multi-file C profile (manifest v2)

The native build now snapshots exact committed regular UTF-8 C/H blobs in
the repository root, src/ and include/, with a required root main.c.
At most 32 source/header files, 256 KiB each and 2 MiB total are accepted.
Each Git blob is verified before compilation; the private snapshot is
read-only inside the sandbox. A fixed C17 compiler command compiles all
selected C translation units, with root/include search paths. No Makefiles,
custom flags, project scripts or dependency fetching are used. The manifest
records the source set and command; verification remains compatible with
v1 packages. This is a portable profile, not a Pacman or Tauri installer.


### Private per-user installation

`install-native COMMIT_SHA` verifies an existing native build and binds a
separate terminal/Guardian approval to the workspace, exact commit, binary
SHA-256 and manifest digest. It copies the verified binary into private
Foundation storage (`developer-installed/WORKSPACE-COMMIT/program`) with
a versioned receipt and owner-only execution permissions. No sudo, system
directory, PATH modification, dependency resolution or program execution.
The staged installation is published after verification, without replacing
another cooperating installation. `verify-installed COMMIT_SHA` verifies
the local receipt and binary. `uninstall-native COMMIT_SHA` requires separate
approval and removes only the verified installed binary and receipt; the
original build and workspace are retained. Unexpected files prevent removal;
an interruption after moving the installation leaves a private quarantine
for inspection. These operations use the existing shared workspace lock.
Receipts are local integrity records, not signatures or independent
attestation. External same-UID writers remain outside the lock guarantee.
This is a user-local installation on Linux, not a Pacman-managed package.


### Local Arch package profile

`package-arch COMMIT_SHA` generates a restricted x86_64 `.pkg.tar.gz` from
a verified native build after terminal/Guardian approval of the binary and
manifest digests. It uses a workspace-specific package name, commit-based
version, glibc dependency declaration and exactly one binary under usr/bin.
There are no installation scripts, hooks, automatic dependency downloads,
sudo or package-manager calls. `verify-arch COMMIT_SHA` regenerates the
expected uncompressed TAR from the original verified build, compares all
bytes with the bounded decompressed package, and checks the package receipt.
The original build is needed for verification. The package is unsigned and
not independently attested; commit-based versions do not imply chronological
upgrade ordering. This restricted profile is not a complete makepkg pipeline;
Pacman/libalpm compatibility, runtime dependencies and install/uninstall
must be validated on Arch/EndeavourOS before claiming support. Do not relax
system signature policy or install an unreviewed binary to validate it.


## Optional GitHub draft import

Disabled by default. From the human-operated terminal, set
`NEXUS_DEVELOPER_GITHUB=1` for a single invocation of
`python -m nexus.developer_controller demo github-import owner/repo:issue:123`.
Use `review` for pull request numbers and `release` for numeric release IDs.
The operator confirms the exact anonymous HTTPS GET before networking, and
confirms the normalized record digest separately before local persistence.
The existing bounded HTTPS transport disallows redirects and proxy settings.
The Developer/Guardian ticket is checked before and during networking and
before persistence. Imported material is untrusted text in a local draft,
never an approved review, closed issue or executable task. The deterministic
source identity prevents duplicate imports and preserves existing local
edits. No token, private repository access, remote mutation, background sync,
or HTTP/agent approval endpoint is added. The workspace argument is required
by the existing controller but imported records remain profile-wide.
Network access and the import workflow require integration validation.


## Security review: commit and review identities

Ordinary commits now snapshot the staged tree and named local branch, display
the staged diff and bind approval to the tree and parent. Git commit-tree
creates the exact approved tree, then update-ref uses the expected old parent
as compare-and-swap. Initial commits are supported; merge/rebase/cherry-pick
operations must be completed separately. This path intentionally does not
run hooks or normal git commit cleanup. An interrupted operation may leave
unreferenced Git objects. External writers can still change the index or
checkout outside the cooperative lock; inspect repository state after an error.
Terminal review approval compares the exact bound refs in the same SQLite
transaction. Review diff options explicitly include submodules and disable
relative filtering. Fast-forward merges recheck clean status, ancestry and
the approved review immediately before Git merge; the external-writer race
between the checks and checkout still requires native validation.


## Security review: sandbox admission and resource polling

Python test requests now require a native confirmation displaying the exact
observed clean commit. A client-supplied confirmed flag alone is insufficient.
The scoped Guardian grant is consumed before project execution, and source
identity is checked again after confirmation. Test execution without the
record store is denied. A zero exit code without a single positive unittest
count is recorded as interrupted rather than passed; stdout remains untrusted.
Read-only revocation polling no longer adds a SQLite audit row every 100 ms;
operation admission and completion still use audited checks. The per-process
limits additionally disable core dumps and constrain process count (RLIMIT_NPROC
is UID-dependent, not an aggregate sandbox quota). Native Bubblewrap tests
remain necessary, including PID namespace cleanup and disk/memory exhaustion.
