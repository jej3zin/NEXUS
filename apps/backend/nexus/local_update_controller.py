"""Trusted local controller. Validation success is not deployment approval."""
from pathlib import Path
import sys

from nexus.local_update_policy import Candidate
from nexus.local_update_supervisor import supervise_unit
from nexus.local_update_journal import UpdateJournal


class UpdateController:
    def __init__(self, guardian, journal: UpdateJournal, *, executor: Path,
                 repo: Path, reports: Path):
        self.guardian = guardian
        self.journal = journal
        self.executor = executor.resolve(strict=True)
        self.repo = repo.resolve(strict=True)
        self.reports = reports.resolve()

    def validate(self, candidate: Candidate, approval: str) -> bool:
        argv = (sys.executable, str(self.executor), "--repo", str(self.repo),
                "--base", candidate.base_sha, "--head", candidate.head_sha,
                "--report-dir", str(self.reports))
        self.journal.record(candidate, "validation_started", "nexus")
        try:
            code = supervise_unit(self.guardian, candidate, approval, argv)
        except PermissionError:
            self.journal.record(candidate, "blocked", "nexus")
            raise
        except Exception:
            self.journal.record(candidate, "validation_failed", "nexus")
            raise
        self.journal.record(candidate, "validation_passed" if code == 0
                            else "validation_failed", "nexus")
        return code == 0
