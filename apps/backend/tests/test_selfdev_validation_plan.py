import pytest

from nexus.selfdev_validation_plan import CHECKS, aggregate_worker_results


def test_fixed_offline_plan():
    assert len({c.name for c in CHECKS}) == len(CHECKS) == 6
    assert all(c.cwd.startswith('apps/') and 0 < c.timeout_seconds <= 600 for c in CHECKS)
    assert all('install' not in c.argv and 'sync' not in c.argv for c in CHECKS)
    assert all('--offline' in c.argv and '--locked' in c.argv for c in CHECKS if c.category == 'desktop')


def test_all_checks():
    assert aggregate_worker_results({c.name: 'passed' for c in CHECKS}) == {
        'backend': 'passed', 'frontend': 'passed', 'desktop': 'passed'}


def test_missing_checks():
    assert aggregate_worker_results({'typescript': 'passed'}) == {
        'backend': 'unavailable', 'frontend': 'unavailable', 'desktop': 'unavailable'}


@pytest.mark.parametrize('outcome,expected', [('failed', 'failed'), ('timeout', 'failed'),
                                             ('cancelled', 'unavailable'), ('unavailable', 'unavailable')])
def test_nonpassing_frontend(outcome, expected):
    results = {c.name: 'passed' for c in CHECKS}
    results['vite-build'] = outcome
    assert aggregate_worker_results(results)['frontend'] == expected


@pytest.mark.parametrize('results', [{'arbitrary-command': 'passed'}, {'vitest': True}, {'vitest': 'ok'}, []])
def test_invalid_results(results):
    with pytest.raises(ValueError):
        aggregate_worker_results(results)
