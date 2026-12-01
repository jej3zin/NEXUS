import pytest

from nexus import selfdev_worker_budget as budget


@pytest.fixture
def limits(tmp_path, monkeypatch):
    root = tmp_path / 'cgroup'
    path = root / budget.SERVICE.lstrip('/')
    path.mkdir(parents=True)
    member = tmp_path / 'membership'
    member.write_text('0::' + budget.SERVICE + '\n')
    values = {'memory.max': str(budget.MAX_MEMORY), 'memory.swap.max': '0',
              'pids.max': '128', 'cpu.max': '200000 100000',
              'cgroup.procs': '', 'cgroup.threads': '', 'cgroup.subtree_control': ''}
    for name, value in values.items():
        (path / name).write_text(value)
    monkeypatch.setattr(budget, 'MEMBERSHIP', member)
    monkeypatch.setattr(budget, 'CGROUP_ROOT', root)
    monkeypatch.setattr(budget.os, 'getuid', lambda: 1000)
    monkeypatch.setattr(budget.os, 'getresuid', lambda: (1000,) * 3)
    # Simulate root-owned kernel controls; actual contents read from files.
    monkeypatch.setattr(budget, '_protected', lambda *args, **kwargs: None)
    return path, member


def test_valid_finite_limits(limits):
    budget.require_worker_budget()


@pytest.mark.parametrize('name,value', [('memory.max','max'), ('memory.max',str(budget.MAX_MEMORY+1)),
                                       ('memory.swap.max','1'), ('pids.max','129'),
                                       ('cpu.max','max 100000'), ('cpu.max','200001 100000'),
                                       ('cpu.max','1 0'), ('pids.max','0')])
def test_reject_unsafe_limits(limits, name, value):
    (limits[0] / name).write_text(value)
    with pytest.raises(PermissionError):
        budget.require_worker_budget()


def test_wrong_membership(limits):
    limits[1].write_text('0::/\n')
    with pytest.raises(PermissionError):
        budget.require_worker_budget()


def test_missing_controller(limits):
    (limits[0] / 'memory.max').unlink()
    with pytest.raises(PermissionError):
        budget.require_worker_budget()


def test_writable_control_rejected(tmp_path, monkeypatch):
    file = tmp_path / 'memory.max'
    file.touch()
    monkeypatch.setattr(budget.os, 'access', lambda *args: True)
    with pytest.raises(PermissionError):
        budget._protected(file)


def test_symlink_rejected(tmp_path, monkeypatch):
    target = tmp_path / 'target'
    target.touch()
    link = tmp_path / 'link'
    link.symlink_to(target)
    monkeypatch.setattr(budget.os, 'access', lambda *args: False)
    with pytest.raises(PermissionError):
        budget._protected(link)
