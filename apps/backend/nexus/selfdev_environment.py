"""Bounded preflight inventory receipt, not proof of execution or equivalence."""
from dataclasses import asdict
from hashlib import sha256
import json
import re

from nexus.selfdev_validation_plan import CHECKS

FIELDS = frozenset({'runtime_sha256', 'source_manifest_sha256',
                    'dependency_catalog_sha256', 'plan_sha256'})


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                             ensure_ascii=True).encode('ascii')).hexdigest()


def validate_environment(value):
    if (not isinstance(value, dict) or set(value) != FIELDS
            or any(not isinstance(v, str) or not re.fullmatch(r'[0-9a-f]{64}', v)
                   for v in value.values())):
        raise ValueError('Invalid environment receipt')
    return dict(value)


def preflight_environment(runtime, manifest, catalogs):
    return validate_environment(dict(runtime_sha256=runtime,
        source_manifest_sha256=digest(manifest), dependency_catalog_sha256=digest(catalogs),
        plan_sha256=digest([asdict(check) for check in CHECKS])))


def compare_inventory(base, candidate, before, after):
    """Compare declared inventory only, binding each receipt to its source manifest."""
    old, new = base.get('environment'), candidate.get('environment')
    for receipt, manifest in ((old, before), (new, after)):
        if receipt is not None and receipt['source_manifest_sha256'] != digest(manifest):
            raise ValueError('Environment receipt source mismatch')
    if old is None or new is None:
        return None
    return all(old[key] == new[key] for key in FIELDS - {'source_manifest_sha256'})
