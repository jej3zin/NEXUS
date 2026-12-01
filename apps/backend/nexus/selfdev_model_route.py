"""Route one correction suggestion using independently reviewed model profiles.

The maintenance caller supplies profiles and resource observations, never the
application's writable catalog. Selection is estimated, not a resource grant.
"""
import asyncio
import re

from nexus.model_router import MAX_PROFILES, hardware_budget, identity, route, validate_profile
from nexus.selfdev_model_correction import ACTION as GENERATE_ACTION, _client, _json, suggest_correction

ACTION = 'selfdev.correction.route'
CONTEXT = 4096


def _local_name(name):
    return (len(name) <= 100 and re.fullmatch(r'[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+', name)
            and not name.lower().endswith((':cloud', '-cloud')))


async def suggest_routed(guardian, *, profiles, resources, preference='balanced', check=lambda: None,
                         source, manifest, allowed_paths, path, baseline, objective):
    def authorize():
        check()
        guardian.require(ACTION)
        guardian.require(GENERATE_ACTION)
        check()

    authorize()
    if not isinstance(profiles, list) or not 1 <= len(profiles) <= MAX_PROFILES:
        raise ValueError('Explicit bounded reviewed profiles required')
    reviewed = [validate_profile(p) for p in profiles]
    if len({identity(p['name'], p['digest']) for p in reviewed}) != len(reviewed):
        raise ValueError('Duplicate reviewed profile')
    eligible = [p for p in reviewed if p['device'] == 'cpu' and _local_name(p['name'])]
    if not eligible:
        raise PermissionError('No eligible local CPU profile')
    async with asyncio.timeout(10):
        async with _client() as client:
            raw = await _json(client, 'GET', '/api/tags')
    authorize()
    installed = raw['models']
    if not isinstance(installed, list) or len(installed) > MAX_PROFILES:
        raise ValueError('Invalid installed catalog')
    budget = hardware_budget(resources(), [])
    selection = route(eligible, installed, budget, 'coding', CONTEXT, preference)
    if selection['selected'] is None:
        raise PermissionError('No approved model fits correction task and budget')
    selected = selection['selected']['profile']

    def admitted():
        authorize()
        current = hardware_budget(resources(), [])['ram_mib']
        if current is None or current < selected['ram_mib']:
            raise PermissionError('Correction RAM estimate no longer fits')

    # Recheck the admission estimate before submitting the request. During
    # inference free RAM may decrease as a result of the selected model itself;
    # the independently enforced server budget is the hard resource boundary.
    admitted()
    result = await suggest_correction(guardian, source=source, manifest=manifest,
        allowed_paths=allowed_paths, path=path, baseline=baseline, objective=objective,
        model=selected['name'], digest=selected['digest'], check=authorize)
    authorize()
    return {**result, 'routing': {'identity': selection['selected']['identity'],
            'task': 'coding', 'context_tokens': CONTEXT, 'preference': preference,
            'ram_mib': selected['ram_mib'], 'budget_ram_mib': budget['ram_mib'],
            'estimates_only': True, 'automatic_execution': False}}
