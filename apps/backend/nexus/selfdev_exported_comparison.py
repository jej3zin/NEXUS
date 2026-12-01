"""Compare two worker-owned exported summaries, not agent-supplied reports.

Inventory equality is not runtime equivalence or a promotion grant.
"""
from nexus.selfdev_comparison import compare_correction, ACTION as COMPARE_ACTION
from nexus.selfdev_startup import _session
from nexus.selfdev_worker_results import read_results

ACTION = 'selfdev.correction.compare_exported'
WORKER_CATEGORIES = ('backend', 'frontend', 'desktop')


def compare_exported(guardian, proposal, *, worker_uid, baseline_session,
                     candidate_session, base_manifest, candidate_manifest):
    guardian.require(ACTION)
    guardian.require(COMPARE_ACTION)
    baseline_session, candidate_session = map(_session, (baseline_session, candidate_session))
    if baseline_session == candidate_session:
        raise ValueError('Distinct validation sessions required')
    # One atomic export snapshot, never a mixture of two export generations.
    records = {row['session']: row for row in read_results(worker_uid=worker_uid)}
    if baseline_session not in records or candidate_session not in records:
        raise ValueError('Both sessions must exist in the current worker export')
    baseline, candidate = records[baseline_session], records[candidate_session]
    guardian.require(ACTION)
    result = compare_correction(guardian, proposal, baseline=baseline, candidate=candidate,
                                base_manifest=base_manifest, candidate_manifest=candidate_manifest)
    confirmed = (result['environment_inventory_matches'] is True
                 and candidate['state'] in ('passed', 'incomplete')
                 and all(baseline['checks'].get(k) in ('passed', 'failed') for k in WORKER_CATEGORIES)
                 and any(baseline['checks'].get(k) == 'failed' for k in WORKER_CATEGORIES)
                 and all(candidate['checks'].get(k) == 'passed' for k in WORKER_CATEGORIES))
    guardian.require(COMPARE_ACTION)
    guardian.require(ACTION)
    return {**result, 'report_source': 'worker_export',
            'worker_scope_recovery_reported': confirmed}
