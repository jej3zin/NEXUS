"""Prepare a pending correction review from independently supplied evidence.

Only a trusted maintenance caller may supply reports, revisions and manifests.
No code generation, execution, Git changes, approval or deployment occurs here.
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from nexus.selfdev_startup_integrity import inspect_manifest, _relative, MAX_FILES
from nexus.selfdev_startup_summary import project_reports

ACTION = 'selfdev.correction.propose'


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                             ensure_ascii=True).encode('ascii')).hexdigest()


def _manifest(value):
    if not isinstance(value, dict) or not 1 <= len(value) <= MAX_FILES:
        raise ValueError('Bounded source manifest required')
    result = dict(value)
    for name, digest in result.items():
        parts = _relative(name)
        if any(p.startswith('.') or p in {'node_modules', 'target', '__pycache__', 'dist'} for p in parts):
            raise ValueError('Generated or private path outside correction scope')
        if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
            raise ValueError('Invalid source digest')
    return result


def draft_correction(guardian, *, baseline, candidate_sha, base_root, candidate_root,
                     base_manifest, candidate_manifest, allowed_paths, rationale, risk):
    guardian.require(ACTION)
    baseline = project_reports([baseline])[0]
    if baseline['state'] != 'failed':
        raise ValueError('A recorded failed baseline is required')
    base_sha = baseline['revision']
    if (not isinstance(candidate_sha, str) or len(candidate_sha) != len(base_sha)
            or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', candidate_sha) or candidate_sha == base_sha):
        raise ValueError('Distinct candidate revision required')
    if (not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 2000
            or '\x00' in rationale or risk not in ('low', 'medium', 'high')):
        raise ValueError('Explicit rationale and risk required')
    base, candidate = _manifest(base_manifest), _manifest(candidate_manifest)
    if set(base) != set(candidate):
        raise ValueError('Additions and deletions require a separate review workflow')
    changed = sorted(name for name in base if base[name] != candidate[name])
    if not 1 <= len(changed) <= 20:
        raise ValueError('Expected 1–20 modified files')
    if not set(changed) <= set(allowed_paths):
        raise PermissionError('Changed file outside maintenance scope')
    if any(Path(name).name in {'uv.lock', 'package-lock.json', 'Cargo.lock'} for name in changed):
        raise PermissionError('Dependency changes require separate review')
    roots = tuple(Path(path) for path in (base_root, candidate_root))
    if any(not p.is_absolute() or p == Path('/') or p.resolve(strict=True) != p for p in roots):
        raise ValueError('Canonical source roots required')
    if roots[0] == roots[1] or roots[0] in roots[1].parents or roots[1] in roots[0].parents:
        raise ValueError('Independent source roots required')
    for root, manifest in zip(roots, (base, candidate)):
        guardian.require(ACTION)
        if not inspect_manifest(root, manifest)['all_listed_files_match']:
            raise ValueError('Source snapshot differs from supplied manifest')
    guardian.require(ACTION)
    failed = sorted(name for name, outcome in baseline['checks'].items() if outcome == 'failed')
    provenance = json.dumps(dict(kind='startup_correction', baseline_session=baseline['session'],
                                 baseline_summary_sha256=_digest(baseline),
                                 base_manifest_sha256=_digest(base), candidate_manifest_sha256=_digest(candidate),
                                 manifest_completeness_verified=False), sort_keys=True, separators=(',', ':'))
    return dict(objective='Investigate reported failure: ' + ', '.join(failed),
                rationale=rationale, risk=risk, base_sha=base_sha, candidate_sha=candidate_sha,
                paths=changed, provenance=provenance)


def submit_correction(guardian, ledger, **inputs):
    """Submit only a pending record; the ledger independently checks its scope."""
    draft = draft_correction(guardian, allowed_paths=ledger.allowed_paths, **inputs)
    with guardian.lock:
        guardian.require(ACTION)
        return ledger.submit(**draft)
