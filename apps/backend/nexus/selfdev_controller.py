"""Composition for a separately provisioned, trusted maintenance process.

No agent registration, HTTP route, policy expansion, candidate execution or deploy.
"""
from contextlib import closing
from pathlib import Path
import sqlite3

from nexus.selfdev_archive import ACTION as ARCHIVE_ACTION, read_snapshot, store_snapshot
from nexus.selfdev_backup import ACTION as BACKUP_ACTION, inspect_snapshot, snapshot_ledger
from nexus.selfdev_boundary import check_maintenance_boundary
from nexus.selfdev_evidence import REVIEW_ACTION, inspect_evidence
from nexus.selfdev_identity import maintenance_account
from nexus.selfdev_inventory import ACTION as INVENTORY_ACTION, inspect_sources
from nexus.selfdev_manual import ACTION as MANUAL_ACTION, review_interactively
from nexus.selfdev_recovery import inspect_history
from nexus.selfdev_retention import ACTION as CATALOG_ACTION, retention_report
from nexus.selfdev_startup_service import StartupService
from nexus.selfdev_correction import ACTION as CORRECTION_ACTION, submit_correction
from nexus.selfdev_comparison import ACTION as COMPARISON_ACTION, compare_correction
from nexus.selfdev_candidate import ACTION as MATERIALIZE_ACTION, materialize_candidate
from nexus.selfdev_model_correction import ACTION as GENERATE_ACTION, suggest_correction
from nexus.selfdev_model_route import ACTION as ROUTE_ACTION, suggest_routed
from nexus.resources import admit, snapshot
from nexus.selfdev_correction_workflow import ACTION as PREPARE_ACTION, prepare_correction, submit_prepared
from nexus.selfdev_exported_comparison import ACTION as EXPORTED_ACTION, compare_exported
from nexus.selfdev_recovery_learning import ACTION as LEARN_ACTION, draft_recovery_learning
from nexus.selfdev_recovery_records import ACTION as LEARN_ARCHIVE_ACTION, archive_recovery, read_recovery_record

READ_ACTION = "selfdev.proposal.read"
ACTIONS = frozenset({READ_ACTION, REVIEW_ACTION, INVENTORY_ACTION, MANUAL_ACTION, BACKUP_ACTION, ARCHIVE_ACTION, CATALOG_ACTION, CORRECTION_ACTION, COMPARISON_ACTION, MATERIALIZE_ACTION, GENERATE_ACTION, ROUTE_ACTION, PREPARE_ACTION, EXPORTED_ACTION, LEARN_ACTION, LEARN_ARCHIVE_ACTION})


class MaintenanceController:
    """Trusted caller supplies existing Guardian and ledger, not agent inputs.

    Boundary checks are point-in-time, not a sandbox or human authentication.
    """

    def __init__(self, guardian, ledger, *, maintenance_uid, agent_uid, storage):
        self._guardian = guardian
        self._ledger = ledger
        self._storage = Path(storage)
        self._maintenance_uid = maintenance_uid
        self._agent_uid = agent_uid
        self._check_boundary()

    def _check_boundary(self):
        check_maintenance_boundary(maintenance_uid=self._maintenance_uid,
                                   agent_uid=self._agent_uid, storage=self._storage)
        if (Path(self._guardian.path) != self._storage / "guardian.db"
                or Path(self._ledger.database) != self._storage / "review.db"):
            raise PermissionError("Maintenance database paths do not match policy")

    @property
    def lock(self):
        return self._guardian.lock

    def require(self, action):
        # Called by the existing supervised modules on each Guardian check.
        if action not in ACTIONS:
            raise PermissionError("Not a maintenance inspection or review action")
        self._check_boundary()
        if action == MANUAL_ACTION:
            maintenance_account(self._maintenance_uid)
        self._guardian.require(action)

    def read_proposal(self, proposal_id):
        self.require(READ_ACTION)
        proposal = self._ledger.get(proposal_id)
        self.require(READ_ACTION)
        return proposal

    def inventory(self, snapshots):
        return inspect_sources(self, allowed_paths=self._ledger.allowed_paths,
                               snapshots=snapshots)

    def inspect_evidence(self, proposal_id, manifest, artifacts):
        self.require(REVIEW_ACTION)
        return inspect_evidence(self, self.read_proposal(proposal_id), manifest, artifacts)

    def review(self, proposal_id, *, reviewer, manifest=None, artifacts=None):
        account = maintenance_account(self._maintenance_uid)
        if reviewer != account:
            raise PermissionError("Reviewer does not match maintenance account")
        return review_interactively(self, self._ledger, proposal_id, reviewer=account,
                                    manifest=manifest, artifacts=artifacts)

    def snapshot(self):
        self.require(BACKUP_ACTION)
        uri = (self._storage / "review.db").as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=5)) as source:
            return snapshot_ledger(self, source)

    def inspect_snapshot(self, data, expected_digest):
        return inspect_snapshot(self, data, expected_digest)

    def archive_snapshot(self):
        """Persist a fresh, validated ledger snapshot under a fixed private directory."""
        self.require(ARCHIVE_ACTION)
        backup = self.snapshot()
        inspect_history(self, backup["data"], backup["sha256"])
        # Only this controller instance is serialized with its Guardian.
        with self.lock:
            self.require(ARCHIVE_ACTION)
            return store_snapshot(self, self._storage / "backups",
                                  backup["data"], backup["sha256"])

    def inspect_archive(self, archive_id):
        """Rehearse recovery in memory; no live restore or deletion."""
        self.require(BACKUP_ACTION)
        data = read_snapshot(self, self._storage / "backups", archive_id)
        result = inspect_history(self, data, archive_id)
        self.require(ARCHIVE_ACTION)
        return result

    def backup_retention_report(self, *, keep_latest=5):
        """Inspect archive metadata in the fixed maintenance directory."""
        return retention_report(self, self._storage / "backups", keep_latest=keep_latest)

    def prepare_recovery_copy(self, archive_id):
        """Export a verified copy to a private recovery directory, not the live DB."""
        self.require(ARCHIVE_ACTION)
        data = read_snapshot(self, self._storage / "backups", archive_id)
        result = inspect_history(self, data, archive_id)
        with self.lock:
            self.require(ARCHIVE_ACTION)
            stored = store_snapshot(self, self._storage / "recovery", data, archive_id)
        return {**result, **stored, "recovery_copy_prepared": True}


    def _startup_service(self):
        self._check_boundary()
        return StartupService(self._guardian, storage=self._storage,
                              check_boundary=self._check_boundary)

    def validate_startup_sources(self, session, revision, *, root, manifest, cancelled=lambda: False):
        """Run bounded source inspection under the trusted maintenance policy."""
        return self._startup_service().validate_sources(session, revision, root=root,
                                                        manifest=manifest, cancelled=cancelled)

    def startup_results(self, limit=20):
        return self._startup_service().recent_results(limit)


    def propose_correction(self, **inputs):
        """Trusted maintenance submission only, never an execution grant."""
        self.require(CORRECTION_ACTION)
        return submit_correction(self, self._ledger, **inputs)


    def compare_correction(self, proposal_id, **inputs):
        """Read-only comparison, never a review or execution grant."""
        self.require(COMPARISON_ACTION)
        proposal = self.read_proposal(proposal_id)
        result = compare_correction(self, proposal, **inputs)
        if self.read_proposal(proposal_id) != proposal:
            raise ValueError("Proposal changed during comparison")
        self.require(COMPARISON_ACTION)
        return result


    def materialize_correction(self, *, source, manifest, edits):
        """Prepare a private candidate, not a Git revision or execution grant."""
        self.require(MATERIALIZE_ACTION)
        return materialize_candidate(self, source=source, manifest=manifest,
                                     edits=edits, allowed_paths=self._ledger.allowed_paths,
                                     destination=self._storage / "candidates")


    async def suggest_correction(self, *, source, manifest, path, baseline, model, digest, objective):
        """Explicit local inference only; materialization needs separate permission."""
        self.require(GENERATE_ACTION)
        service = self._startup_service()
        generation = service._stop_generation()
        epoch = self._guardian.epoch

        def check():
            self._check_boundary()
            if (self._guardian.epoch != epoch or self._guardian.status()["stopped"]
                    or service._stop_generation() != generation):
                raise PermissionError("Correction generation revoked")

        admit(self._storage)
        return await suggest_correction(self, source=source, manifest=manifest,
                                        allowed_paths=self._ledger.allowed_paths, path=path,
                                        baseline=baseline, model=model, digest=digest,
                                        objective=objective, check=check)


    async def suggest_routed_correction(self, *, source, manifest, path, baseline, profiles,
                                        objective, preference="balanced"):
        """Route using maintenance-reviewed profiles, never the agent database."""
        self.require(ROUTE_ACTION)
        self.require(GENERATE_ACTION)
        service = self._startup_service()
        generation = service._stop_generation()
        epoch = self._guardian.epoch

        def check():
            self._check_boundary()
            if (self._guardian.epoch != epoch or self._guardian.status()["stopped"]
                    or service._stop_generation() != generation):
                raise PermissionError("Correction routing revoked")

        return await suggest_routed(self, source=source, manifest=manifest,
                                    allowed_paths=self._ledger.allowed_paths, path=path,
                                    baseline=baseline, profiles=profiles, objective=objective,
                                    preference=preference, resources=lambda: snapshot(self._storage),
                                    check=check)


    def _correction_check(self):
        service = self._startup_service()
        generation = service._stop_generation()
        epoch = self._guardian.epoch

        def check():
            self._check_boundary()
            if (self._guardian.epoch != epoch or self._guardian.status()["stopped"]
                    or service._stop_generation() != generation):
                raise PermissionError("Correction workflow revoked")
        return check

    async def prepare_routed_correction(self, *, source, manifest, path, baseline,
                                         profiles, objective, preference="balanced"):
        """Compose local suggestion and materialization under separate permissions."""
        self.require(PREPARE_ACTION)
        return await prepare_correction(self, source=source, destination=self._storage / "candidates",
            manifest=manifest, allowed_paths=self._ledger.allowed_paths, path=path, baseline=baseline,
            profiles=profiles, resources=lambda: snapshot(self._storage), objective=objective,
            preference=preference, check=self._correction_check())

    def submit_prepared_correction(self, *, prepared, source, base_manifest, baseline,
                                    candidate_sha, rationale, risk):
        """Record a pending review after independent revision identification."""
        self.require(CORRECTION_ACTION)
        return submit_prepared(self, self._ledger, prepared=prepared, source=source,
            destination=self._storage / "candidates", base_manifest=base_manifest, baseline=baseline,
            candidate_sha=candidate_sha, rationale=rationale, risk=risk, check=self._correction_check())


    def compare_exported_correction(self, proposal_id, *, worker_uid, baseline_session,
                                    candidate_session, base_manifest, candidate_manifest):
        """Read a single independently owned worker export, not caller reports."""
        self.require(EXPORTED_ACTION)
        check = self._correction_check()
        check()
        if worker_uid in (self._maintenance_uid, self._agent_uid, 0):
            raise PermissionError("Independent validation worker required")
        proposal = self.read_proposal(proposal_id)
        result = compare_exported(self, proposal, worker_uid=worker_uid,
                                  baseline_session=baseline_session,
                                  candidate_session=candidate_session,
                                  base_manifest=base_manifest,
                                  candidate_manifest=candidate_manifest)
        if self.read_proposal(proposal_id) != proposal:
            raise ValueError("Proposal changed during comparison")
        check()
        self.require(EXPORTED_ACTION)
        check()
        return result


    def draft_recovery_learning(self, proposal_id, *, worker_uid, baseline_session,
                                candidate_session, base_manifest, candidate_manifest):
        """Prepare a learning proposal; never write to the application database."""
        self.require(LEARN_ACTION)
        check = self._correction_check()
        check()
        if worker_uid in (self._maintenance_uid, self._agent_uid, 0):
            raise PermissionError("Independent validation worker required")
        proposal = self.read_proposal(proposal_id)
        result = draft_recovery_learning(self, proposal, worker_uid=worker_uid,
            baseline_session=baseline_session, candidate_session=candidate_session,
            base_manifest=base_manifest, candidate_manifest=candidate_manifest)
        if self.read_proposal(proposal_id) != proposal:
            raise ValueError("Proposal changed during learning preparation")
        check()
        self.require(LEARN_ACTION)
        check()
        return result


    def archive_recovery_learning(self, proposal_id, *, worker_uid, baseline_session,
                                  candidate_session, base_manifest, candidate_manifest):
        """Persist an independently derived draft in private maintenance storage."""
        self.require(LEARN_ARCHIVE_ACTION)
        stop_check = self._correction_check()

        def check():
            stop_check()
            self.require(READ_ACTION)
            stop_check()

        check()
        if worker_uid in (self._maintenance_uid, self._agent_uid, 0):
            raise PermissionError("Independent validation worker required")
        return archive_recovery(self, self._ledger, self._storage / "recovery-learning",
            proposal_id=proposal_id, worker_uid=worker_uid, baseline_session=baseline_session,
            candidate_session=candidate_session, base_manifest=base_manifest,
            candidate_manifest=candidate_manifest, check=check)

    def read_recovery_learning(self, proposal_id, *, candidate_session):
        """Return a historical draft, not a current review or memory import."""
        self.require(LEARN_ARCHIVE_ACTION)
        return read_recovery_record(self, self._storage / "recovery-learning",
            proposal_id=proposal_id, candidate_session=candidate_session,
            check=self._correction_check())
