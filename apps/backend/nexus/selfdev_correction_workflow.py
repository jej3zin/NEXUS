"""Compose reviewed local suggestions and private candidates, never deploy them.

Preparation receipts bind data, not authority. The independent maintainer must
establish the actual Git revision and completeness before submitting it.
"""
from copy import deepcopy
from pathlib import Path
import re

from nexus.selfdev_candidate import ACTION as MATERIALIZE, materialize_candidate
from nexus.selfdev_correction import ACTION as PROPOSE, _digest, _manifest, draft_correction
from nexus.selfdev_model_route import ACTION as ROUTE, suggest_routed
from nexus.selfdev_model_correction import ACTION as GENERATE
from nexus.selfdev_snapshot import _directory
from nexus.selfdev_startup_summary import project_reports

ACTION = 'selfdev.correction.prepare'


class _Guard:
    def __init__(self, guardian, check):
        self.guardian, self.check = guardian, check

    def require(self, action):
        self.check()
        self.guardian.require(action)
        self.check()


async def prepare_correction(guardian, *, source, destination, manifest, allowed_paths,
                             path, baseline, profiles, resources, objective,
                             preference='balanced', check=lambda: None):
    guard = _Guard(guardian, check)
    for action in (ACTION, ROUTE, GENERATE, MATERIALIZE):
        guard.require(action)
    base = _manifest(manifest)
    baseline = project_reports([baseline])[0]
    scope = frozenset(allowed_paths)
    suggestion = await suggest_routed(guard, source=source, manifest=base, allowed_paths=scope,
        path=path, baseline=baseline, profiles=deepcopy(profiles), resources=resources,
        objective=objective, preference=preference, check=check)
    guard.require(ACTION)
    if (suggestion['baseline_session'] != baseline['session']
            or suggestion['base_manifest_sha256'] != _digest(base)
            or len(suggestion['edits']) != 1 or suggestion['edits'][0]['path'] != path):
        raise ValueError('Suggestion does not match preparation inputs')
    candidate = materialize_candidate(guard, source=source, destination=destination,
        manifest=base, allowed_paths=scope, edits=suggestion['edits'])
    receipt = dict(kind='prepared_correction', baseline_session=baseline['session'],
        baseline_summary_sha256=_digest(baseline), base_revision=baseline['revision'],
        base_manifest_sha256=_digest(base), candidate_manifest_sha256=candidate['manifest_sha256'],
        directory=candidate['root'].name, paths=candidate['paths'],
        model=suggestion['model'], model_digest=suggestion['model_digest'],
        edit_sha256=_digest(suggestion['edits']))
    guard.require(ACTION)
    return dict(receipt=receipt, receipt_sha256=_digest(receipt), manifest=candidate['manifest'],
                revision=None, executed=False, approved=False)


def submit_prepared(guardian, ledger, *, prepared, source, destination, base_manifest,
                    baseline, candidate_sha, rationale, risk, check=lambda: None):
    guard = _Guard(guardian, check)
    guard.require(PROPOSE)
    receipt = deepcopy(prepared['receipt'])
    if receipt['kind'] != 'prepared_correction' or _digest(receipt) != prepared['receipt_sha256']:
        raise ValueError('Preparation receipt mismatch')
    base, candidate = _manifest(base_manifest), _manifest(prepared['manifest'])
    baseline = project_reports([baseline])[0]
    if (receipt['base_manifest_sha256'] != _digest(base)
            or receipt['candidate_manifest_sha256'] != _digest(candidate)
            or receipt['baseline_summary_sha256'] != _digest(baseline)
            or receipt['baseline_session'] != baseline['session']
            or receipt['base_revision'] != baseline['revision']):
        raise ValueError('Preparation evidence mismatch')
    name = receipt['directory']
    if not isinstance(name, str) or not re.fullmatch(r'candidate-[a-zA-Z0-9_-]{1,64}', name):
        raise ValueError('Invalid prepared candidate directory')
    if (not isinstance(candidate_sha, str) or candidate_sha == receipt['candidate_manifest_sha256']
            or candidate_sha == prepared['receipt_sha256']):
        raise ValueError('Actual candidate revision required, not a preparation digest')
    root = _directory(destination) / name
    draft = draft_correction(guard, baseline=baseline, candidate_sha=candidate_sha,
        base_root=source, candidate_root=root, base_manifest=base, candidate_manifest=candidate,
        allowed_paths=ledger.allowed_paths, rationale=rationale, risk=risk)
    if draft['paths'] != receipt['paths']:
        raise ValueError('Prepared changes mismatch')
    # Preserve the existing comparison contract while binding the receipt.
    import json
    provenance = json.loads(draft['provenance'])
    provenance['preparation_receipt_sha256'] = prepared['receipt_sha256']
    draft['provenance'] = json.dumps(provenance, sort_keys=True, separators=(',', ':'))
    with guardian.lock:
        guard.require(PROPOSE)
        return ledger.submit(**draft)
