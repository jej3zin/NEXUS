"""Inspect diverged commits without altering the current branch or index."""
import re
import json
from nexus.developer_patch import safe_path

SHA = re.compile(r"[0-9a-f]{40}")


def parse_merge_preview(output):
    """Parse Git merge-tree --write-tree --name-only -z output."""
    if not isinstance(output, str) or len(output.encode()) > 1048576:
        raise ValueError("Invalid merge preview")
    fields = output.split("\0")
    if len(fields) < 2 or not SHA.fullmatch(fields[0]):
        raise ValueError("Missing merge tree identity")
    tree = fields[0]
    paths = []
    for field in fields[1:]:
        if not field:
            break
        safe_path(field)
        if field in paths or len(paths) >= 64:
            raise ValueError("Unsupported conflict list")
        paths.append(field)
    return tree, paths


def review_resolution(git, base, other, candidate):
    """Require exact two-parent candidate; do not synthesize a merge commit."""
    if not all(isinstance(v, str) and SHA.fullmatch(v) for v in (base, other, candidate)):
        raise ValueError("Invalid commit identity")
    if len({base, other, candidate}) != 3:
        raise ValueError("Distinct commits required")
    parents = git("rev-list", "--parents", "-n", "1", candidate).split()
    if parents != [candidate, base, other]:
        raise ValueError("Resolution must preserve both exact parents in order")
    for sha in (base, other):
        if git("rev-parse", "--verify", sha + "^{commit}") != sha:
            raise ValueError("Invalid parent commit")
    return {"base_sha": base, "other_sha": other, "candidate_sha": candidate}


def resolution_input(value):
    try:
        data = json.loads(value)
    except (TypeError, ValueError) as error:
        raise ValueError("Expected JSON with base, other and candidate") from error
    if not isinstance(data, dict) or set(data) != {"base", "other", "candidate"}:
        raise ValueError("Expected base, other and candidate")
    if not all(isinstance(v, str) and SHA.fullmatch(v) for v in data.values()):
        raise ValueError("Expected full commit SHAs")
    return data
