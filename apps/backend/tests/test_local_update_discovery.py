import importlib.util
from pathlib import Path
import sqlite3

import pytest


ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / 'scripts/local-ci/monitor.py').is_file())
SPEC = importlib.util.spec_from_file_location('ci_monitor', ROOT / 'scripts/local-ci/monitor.py')
monitor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(monitor)
CANDIDATE = {'state': 'review_required', 'base_sha': 'a'*40, 'head_sha': 'b'*40}


def test_discovery_deduplicated(tmp_path):
    root = tmp_path / 'state'
    root.mkdir(mode=0o700)
    monitor.record_discovery(root, CANDIDATE)
    monitor.record_discovery(root, CANDIDATE)
    monitor.record_discovery(root, {**CANDIDATE, 'head_sha':'c'*40})
    with sqlite3.connect(root / 'events.db') as db:
        assert db.execute('SELECT actor,event,head_sha FROM local_update_events ORDER BY id').fetchall() == [
            ('nexus','discovered','b'*40), ('nexus','discovered','c'*40)]
    assert (root / 'events.db').stat().st_mode & 0o777 == 0o600


def test_no_change_creates_no_database(tmp_path):
    monitor.record_discovery(tmp_path, {'state':'up_to_date'})
    assert not (tmp_path / 'events.db').exists()


def test_reject_symlink(tmp_path):
    root = tmp_path / 'state'
    root.mkdir(mode=0o700)
    outside = tmp_path / 'outside'
    outside.write_bytes(b'unchanged')
    (root / 'events.db').symlink_to(outside)
    with pytest.raises(OSError):
        monitor.record_discovery(root, CANDIDATE)
    assert outside.read_bytes() == b'unchanged'
