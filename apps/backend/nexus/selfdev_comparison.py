"""Read-only comparison of declared correction evidence; never approves a change."""
import json
from datetime import datetime

from nexus.selfdev_correction import _digest, _manifest
from nexus.selfdev_startup import CHECKS
from nexus.selfdev_startup_summary import project_reports
from nexus.selfdev_environment import compare_inventory

ACTION = 'selfdev.correction.compare'


def compare_correction(guardian, proposal, *, baseline, candidate, base_manifest, candidate_manifest):
    guardian.require(ACTION)
    payload = proposal['payload']
    if proposal['state'] != 'pending' or _digest(payload) != proposal['digest']:
        raise ValueError('Expected intact pending proposal')
    provenance = json.loads(payload['provenance'])
    if provenance['kind'] != 'startup_correction':
        raise ValueError('Expected correction provenance')
    base, new = project_reports([baseline, candidate])
    if (base['state'] != 'failed' or base['session'] != provenance['baseline_session']
            or _digest(base) != provenance['baseline_summary_sha256']
            or base['revision'] != payload['base_sha'] or new['revision'] != payload['candidate_sha']
            or datetime.fromisoformat(new['started']) < datetime.fromisoformat(base['ended'])):
        raise ValueError('Reports do not match the proposed correction')
    before, after = _manifest(base_manifest), _manifest(candidate_manifest)
    if (_digest(before) != provenance['base_manifest_sha256']
            or _digest(after) != provenance['candidate_manifest_sha256']
            or set(before) != set(after)
            or sorted(name for name in before if before[name] != after[name]) != payload['paths']):
        raise ValueError('Manifests do not match the proposed correction')
    inventory_matches = compare_inventory(base, new, before, after)
    changes = {}
    for check in CHECKS:
        old = base['checks'].get(check, 'unavailable')
        current = new['checks'].get(check, 'unavailable')
        if current == 'unavailable':
            outcome = 'unconfirmed'
        elif old == 'passed' and current == 'failed':
            outcome = 'regression'
        elif old == 'failed' and current == 'passed':
            outcome = 'observed_recovery'
        elif current == 'failed':
            outcome = 'persistent_failure' if old == 'failed' else 'new_failure'
        else:
            outcome = 'unchanged_pass' if old == 'passed' else 'new_pass'
        changes[check] = dict(baseline=old, candidate=current, outcome=outcome)
    outcomes = {row['outcome'] for row in changes.values()}
    if 'regression' in outcomes:
        assessment = 'regression'
    elif outcomes & {'persistent_failure', 'new_failure'}:
        assessment = 'failure'
    elif new['state'] != 'passed' or 'unconfirmed' in outcomes:
        assessment = 'inconclusive'
    else:
        assessment = 'reported_recovery'
    if inventory_matches is False and assessment == "reported_recovery":
        assessment = "inconclusive"
    guardian.require(ACTION)
    return dict(proposal_id=proposal['id'], proposal_digest=proposal['digest'],
                baseline_session=base['session'], candidate_session=new['session'],
                candidate_summary_sha256=_digest(new), checks=changes, assessment=assessment,
                environment_inventory_matches=inventory_matches,
                environment_equivalence_verified=False, improvement_verified=False,
                promotion_authorized=False)
