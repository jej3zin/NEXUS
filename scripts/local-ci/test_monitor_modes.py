import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).with_name('monitor.py')


@pytest.fixture
def setup(tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    config = home / '.config/nexus-local-ci'
    config.mkdir(mode=0o700, parents=True)
    repo = tmp_path / 'repo'
    repo.mkdir()
    def git(*args):
        subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True)
    git('init')
    git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '--allow-empty', '-m', 'base')
    git('update-ref', 'refs/remotes/origin/master', 'HEAD')
    state = home / '.local/state/nexus-local-ci/status.json'
    def run(*args):
        proc = subprocess.run([sys.executable, str(SCRIPT), '--repo', str(repo), '--state', str(state), *args],
                              env={**os.environ, 'HOME': str(home)}, capture_output=True, text=True, timeout=10)
        return proc.returncode, json.loads(state.read_text())
    return config, run


def test_default_discovers_local(setup):
    _, run = setup
    code, report = run()
    assert code == 0 and report['state'] == 'up_to_date'
    assert report['network_requested'] is False


@pytest.mark.parametrize('mode,flag,expected', [
    ('disabled', [], 'disabled'), ('disabled', ['--manual'], 'disabled'),
    ('manual', [], 'manual_required'), ('manual', ['--manual'], 'up_to_date'),
    ('autonomous', ['--allow-network'], 'network_denied'),
    ('supervised', ['--allow-network'], 'network_denied'),
])
def test_gate(setup, mode, flag, expected):
    config, run = setup
    (config / 'mode').write_text(mode)
    code, report = run(*flag)
    assert code == 0 and report['state'] == expected


def test_bad_mode_blocks(setup):
    config, run = setup
    (config / 'mode').write_text('bad')
    code, report = run()
    assert code == 1 and report['state'] == 'blocked'
