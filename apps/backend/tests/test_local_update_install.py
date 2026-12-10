import os
from threading import RLock
import pytest
from nexus.guardian import Policy

from nexus.local_update_install import Installer, ACTION
from nexus.local_update_policy import Candidate, Evidence, REQUIRED_CHECKS, UpdateMode
from nexus.local_update_release import selected, switch_release

C = Candidate('a' * 40, 'b' * 40)
E = Evidence(C, REQUIRED_CHECKS)


class Guardian:
    shared_control = True
    generation = 0

    def __init__(self):
        self.lock = RLock()
        self.policy = Policy(approval_required=frozenset({ACTION}))

    @property
    def epoch(self):
        return self.generation
    stopped = False

    def status(self):
        return {'stopped': self.stopped}

    def stop_generation(self):
        return self.generation

    def require(self, action, *, scope, approval):
        if self.stopped or action != ACTION or scope != f'{C.base_sha}:{C.head_sha}' or approval != 'valid':
            raise PermissionError('denied')


class Runtime:
    def __init__(self, guardian):
        self.guardian = guardian
        self.calls = []
        self.fail = False
        self.revoke = False

    def prepare(self, candidate):
        self.calls.append(('prepare', candidate.head_sha))

    def stop(self, sha):
        self.calls.append(('stop', sha))

    def start(self, sha):
        self.calls.append(('start', sha))

    def healthy(self, sha):
        if sha == C.head_sha and self.revoke:
            self.guardian.generation += 1
        return not (sha == C.head_sha and self.fail)

    def publish(self, sha):
        self.calls.append(('publish', sha))


class Journal:
    def __init__(self):
        self.events = []

    def record(self, candidate, event, actor):
        self.events.append(event)


@pytest.fixture
def installation(tmp_path):
    for sha in (C.base_sha, C.head_sha):
        (tmp_path / 'releases' / sha).mkdir(parents=True)
    (tmp_path / 'current').symlink_to('releases/' + C.base_sha)
    guardian = Guardian()
    runtime = Runtime(guardian)
    journal = Journal()
    return Installer(tmp_path, guardian, runtime, journal), runtime, journal


def test_install(installation):
    installer, runtime, journal = installation
    installer.install(C, E, 'valid')
    assert selected(installer.root) == C.head_sha
    assert not installer.pending.exists()
    assert runtime.calls[-1] == ('publish', C.head_sha)
    assert journal.events == ['installation_started', 'backup_created', 'deployed']


@pytest.mark.parametrize('approval, evidence, mode', [
    ('invalid', E, UpdateMode.SUPERVISED),
    ('valid', Evidence(C, frozenset()), UpdateMode.SUPERVISED),
    ('valid', E, UpdateMode.AUTONOMOUS),
])
def test_denial(installation, approval, evidence, mode):
    installer, runtime, _ = installation
    with pytest.raises(PermissionError):
        installer.install(C, evidence, approval, mode=mode)
    assert runtime.calls == []
    assert selected(installer.root) == C.base_sha


def test_health_failure_rolls_back(installation):
    installer, runtime, journal = installation
    runtime.fail = True
    with pytest.raises(RuntimeError, match='health check'):
        installer.install(C, E, 'valid')
    assert selected(installer.root) == C.base_sha
    assert runtime.calls[-1] == ('publish', C.base_sha)
    assert journal.events[-1] == 'rolled_back'
    assert not installer.pending.exists()


def test_revocation_prevents_restart(installation):
    installer, runtime, _ = installation
    runtime.revoke = True
    with pytest.raises(PermissionError):
        installer.install(C, E, 'valid')
    assert selected(installer.root) == C.base_sha
    assert not any(action == 'publish' for action, _ in runtime.calls)
    assert ('start', C.base_sha) not in runtime.calls


def test_recover_interrupted(installation):
    installer, runtime, _ = installation
    installer._mark(C, 0)
    switch_release(installer.root, C.base_sha, C.head_sha)
    assert installer.recover_interrupted()
    assert selected(installer.root) == C.base_sha
    assert not installer.recover_interrupted()
    assert runtime.calls[-1] == ('publish', C.base_sha)


def test_lock_blocks_second_install(installation):
    installer, runtime, _ = installation
    with installer._lock(), pytest.raises(BlockingIOError):
        installer.install(C, E, 'valid')
    assert runtime.calls == []


def test_rollback_clears_pending_before_publish(installation, monkeypatch):
    installer, runtime, _ = installation
    runtime.fail = True
    publish = runtime.publish
    def check(sha):
        assert not installer.pending.exists()
        publish(sha)
    monkeypatch.setattr(runtime, 'publish', check)
    with pytest.raises(RuntimeError, match='health check'):
        installer.install(C, E, 'valid')
    assert selected(installer.root) == C.base_sha
    assert runtime.calls[-1] == ('publish', C.base_sha)


def test_recovery_rejects_symlink_transaction(installation, tmp_path):
    installer, runtime, _ = installation
    installer.pending.symlink_to(tmp_path / 'missing')
    with pytest.raises(OSError):
        installer.recover_interrupted()
    assert not runtime.calls


def test_recovery_rejects_malformed_generation(installation):
    installer, runtime, _ = installation
    installer.pending.write_text('{"base":"' + C.base_sha + '","head":"' + C.head_sha + '","generation":true}')
    installer.pending.chmod(0o600)
    with pytest.raises(ValueError, match='Invalid installation transaction'):
        installer.recover_interrupted()
    assert not runtime.calls


def test_publication_failure_preserves_committed_state(installation, monkeypatch):
    installer, runtime, journal = installation
    def fail(sha):
        raise RuntimeError('publication failed')
    monkeypatch.setattr(runtime, 'publish', fail)
    with pytest.raises(RuntimeError, match='publication failed'):
        installer.install(C, E, 'valid')
    assert selected(installer.root) == C.head_sha
    assert not installer.pending.exists()
    assert runtime.calls[-1] == ('stop', C.head_sha)
    assert journal.events == ['installation_started', 'backup_created', 'blocked']


def test_non_shared_guardian_denied(installation):
    installer, runtime, journal = installation
    runtime.guardian.shared_control = False
    with pytest.raises(PermissionError, match="Independent Guardian"):
        Installer(installer.root, runtime.guardian, runtime, journal)
    assert runtime.calls == []


def test_hardlinked_lock_denied(installation):
    installer, runtime, _ = installation
    lock = installer.root / "install.lock"
    lock.touch(mode=0o600)
    os.link(lock, installer.root / "alias")
    with pytest.raises(PermissionError, match="Unsafe installation lock"):
        installer.install(C, E, 'valid')
    assert runtime.calls == []


def test_real_shared_guardian_revocation_and_single_use(installation, tmp_path, monkeypatch):
    from nexus.guardian import Policy
    from nexus.guardian_storage import provision_guardian, open_guardian
    from nexus.schema import initialize_schema
    from nexus.local_update_guardian import scope
    installer, runtime, journal = installation
    source = tmp_path / "legacy"
    security = tmp_path / "security"
    source.mkdir(mode=0o700)
    security.mkdir(mode=0o700)
    db = source / "nexus.db"
    initialize_schema(db)
    owner_policy = Policy(allowed=frozenset({"guardian.stop", "guardian.resume"}))
    owner = provision_guardian(security, db, owner_policy, confirmed_quiesced=True)
    owner.set_stopped(False)
    worker = open_guardian(security, Policy(approval_required=frozenset({ACTION})))
    runtime.guardian = worker
    installer = Installer(installer.root, worker, runtime, journal)
    token = worker.approve(ACTION, scope(C))
    original_healthy = runtime.healthy
    def revoke_after_probe(sha):
        if sha == C.head_sha:
            owner.set_stopped(True)
            owner.set_stopped(False)
        return original_healthy(sha)
    monkeypatch.setattr(runtime, "healthy", revoke_after_probe)
    with pytest.raises(PermissionError):
        installer.install(C, E, token)
    assert selected(installer.root) == C.base_sha
    assert not any(action == "publish" for action, _ in runtime.calls)
    assert journal.events[-1] == "rolled_back"
    calls = list(runtime.calls)
    with pytest.raises(PermissionError):
        installer.install(C, E, token)
    assert runtime.calls == calls


def test_marker_publication_single_link_and_no_overwrite(installation):
    installer, runtime, _ = installation
    with installer._lock():
        installer._mark(C, 0)
        original = installer.pending.read_bytes()
        assert installer.pending.stat().st_nlink == 1
        assert installer.pending.stat().st_mode & 0o777 == 0o600
        assert not list(installer.root.glob(".install-*"))
        with pytest.raises(FileExistsError):
            installer._mark(C, 1)
        assert installer.pending.read_bytes() == original
    assert runtime.calls == []


@pytest.mark.parametrize("suffix", [',"generation":0', ',"unknown":NaN'])
def test_recovery_rejects_ambiguous_json(installation, suffix):
    installer, runtime, journal = installation
    installer.pending.write_text(
        '{"base":"' + C.base_sha + '","head":"' + C.head_sha
        + '","generation":0' + suffix + '}'
    )
    installer.pending.chmod(0o600)
    with pytest.raises(ValueError, match="installation transaction"):
        installer.recover_interrupted()
    assert installer.pending.exists()
    assert selected(installer.root) == C.base_sha
    assert runtime.calls == []
    assert journal.events == []


def test_marker_rename_failure_does_not_publish(installation, monkeypatch):
    import nexus.local_update_install as module
    installer, runtime, _ = installation

    def fail(*args):
        raise OSError("injected rename failure")

    monkeypatch.setattr(module.os, "rename", fail)
    with installer._lock(), pytest.raises(OSError, match="injected rename failure"):
        installer._mark(C, 0)
    assert not installer.pending.exists()
    assert not list(installer.root.glob(".install-*"))
    assert runtime.calls == []


@pytest.mark.parametrize("policy", ["allow", "deny"])
def test_install_policy_requires_explicit_approval(installation, policy):
    installer, runtime, journal = installation
    runtime.guardian.policy = Policy(allowed=frozenset({ACTION}) if policy == "allow" else frozenset())
    with pytest.raises(PermissionError, match="Explicit installation approval"):
        installer.install(C, E, "valid")
    assert not runtime.calls and not journal.events
    assert not installer.pending.exists()
    assert selected(installer.root) == C.base_sha


@pytest.mark.parametrize("policy", ["allow", "deny"])
def test_policy_revoked_during_probe_rolls_back_without_restart(installation, monkeypatch, policy):
    installer, runtime, journal = installation
    original = runtime.healthy
    def healthy(sha):
        if sha == C.head_sha:
            runtime.guardian.policy = Policy(allowed=frozenset({ACTION}) if policy == "allow" else frozenset())
        return original(sha)
    monkeypatch.setattr(runtime, "healthy", healthy)
    with pytest.raises(PermissionError, match="revoked"):
        installer.install(C, E, "valid")
    assert selected(installer.root) == C.base_sha
    assert not installer.pending.exists()
    assert ("start", C.base_sha) not in runtime.calls
    assert not any(action == "publish" for action, _ in runtime.calls)
    assert journal.events == ["installation_started", "backup_created", "rolled_back"]


def test_endurance_lifecycle_blocks_install_before_side_effects(installation):
    from nexus.inference_reservation import endurance_lifecycle

    installer, runtime, journal = installation
    with endurance_lifecycle(installer.root) as check:
        with pytest.raises(BlockingIOError):
            installer.install(C, E, 'valid')
        check()
    assert not runtime.calls and not journal.events
    assert not installer.pending.exists()
    assert selected(installer.root) == C.base_sha
    installer.install(C, E, 'valid')


def test_install_lock_blocks_new_endurance(installation):
    from nexus.inference_reservation import endurance_lifecycle, InferenceBusy

    installer, runtime, journal = installation
    with installer._lock(), pytest.raises(InferenceBusy):
        with endurance_lifecycle(installer.root):
            pytest.fail("G6 entered during installation")
    assert not runtime.calls and not journal.events


def test_orphaned_g6_marker_blocks_install_until_verified_cleanup(installation):
    from nexus.inference_reservation import (
        endurance_lifecycle, endurance_reservation, recover_reservation,
        InferenceBusy, MARKER,
    )

    installer, runtime, journal = installation
    run_id = 'd'*32
    with endurance_lifecycle(installer.root):
        with endurance_reservation(installer.root, run_id):
            pass
    marker = installer.root / MARKER
    with pytest.raises(InferenceBusy, match="G6"):
        installer.install(C, E, 'valid')
    assert marker.read_text() == run_id + '\n'
    assert not runtime.calls and not journal.events
    assert not installer.pending.exists()
    assert selected(installer.root) == C.base_sha

    recover_reservation(installer.root, run_id, verify_quiescent=lambda key: key == run_id)
    installer.install(C, E, 'valid')
    assert selected(installer.root) == C.head_sha


def test_dual_recovery_markers_are_preserved(installation):
    from nexus.inference_reservation import endurance_reservation, InferenceBusy, MARKER

    installer, runtime, journal = installation
    with endurance_reservation(installer.root, 'e'*32):
        pass
    installer._mark(C, 0)
    with pytest.raises(InferenceBusy, match="G6"):
        installer.recover_interrupted()
    assert installer.pending.exists()
    assert (installer.root / MARKER).exists()
    assert not runtime.calls and not journal.events
