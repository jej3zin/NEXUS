"""Check local release prerequisites; never install, publish or modify files."""
import argparse
import ast
import re
import json
from pathlib import Path
import sys
import tomllib

TARGET = "1.0.0"
ROOT = Path(__file__).resolve().parents[2]
MANIFESTS = {
    "apps/backend/pyproject.toml": ("project", "version"),
    "apps/desktop/package.json": ("version",),
    "apps/desktop/src-tauri/Cargo.toml": ("package", "version"),
    "apps/desktop/src-tauri/tauri.conf.json": ("version",),
}
LOCKS = {
    "apps/backend/uv.lock": "toml",
    "apps/desktop/package-lock.json": "json",
    "apps/desktop/src-tauri/Cargo.lock": "toml",
}


def load(root: Path, relative: str, kind: str) -> dict:
    path = root / relative
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing or unsafe file")
    with path.open("rb") as handle:
        value = json.load(handle) if kind == "json" else tomllib.load(handle)
    if not isinstance(value, dict):
        raise ValueError("expected object")
    return value


def inspect(root: Path, expected: str = TARGET) -> list[str]:
    issues = []
    for relative, keys in MANIFESTS.items():
        try:
            value = load(root, relative, "json" if relative.endswith(".json") else "toml")
            for key in keys:
                value = value[key]
            if value != expected:
                issues.append(f"{relative}: version does not match {expected}")
        except (OSError, ValueError, KeyError, TypeError):
            issues.append(f"{relative}: missing or invalid version manifest")
    try:
        module = ast.parse((root / "apps/backend/nexus/main.py").read_text(encoding="utf-8"))
        versions = [node.value.value for node in module.body
                    if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                    and any(isinstance(t, ast.Name) and t.id == "VERSION" for t in node.targets)]
        if versions != [expected]:
            raise ValueError("runtime version mismatch")
    except (OSError, SyntaxError, ValueError):
        issues.append("apps/backend/nexus/main.py: runtime version mismatch or unreadable file")
    try:
        source = (root / "apps/desktop/src/health.ts").read_text(encoding="utf-8")
        versions = re.findall(r'v\.version\s*===\s*"([^"]+)"', source)
        if versions != [expected]:
            raise ValueError("desktop health version mismatch")
    except (OSError, ValueError):
        issues.append("apps/desktop/src/health.ts: health contract version mismatch")
    for relative, kind in LOCKS.items():
        try:
            data = load(root, relative, kind)
            if kind == "json":
                if not isinstance(data.get("lockfileVersion"), int):
                    raise ValueError("invalid npm lock")
                if data.get("packages", {}).get("", {}).get("version") != expected:
                    raise ValueError("npm root version mismatch")
            else:
                if not isinstance(data.get("version"), int):
                    raise ValueError("invalid lock version")
                name = "nexus-backend" if relative.endswith("uv.lock") else "nexus-desktop"
                if not any(isinstance(p, dict) and p.get("name") == name and p.get("version") == expected
                           for p in data.get("package", [])):
                    raise ValueError("root package absent or version mismatch")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            issues.append(f"{relative}: missing, invalid or inconsistent lock")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-only", action="store_true",
                        help="report blockers without a failing exit code; not release approval")
    args = parser.parse_args()
    issues = inspect(ROOT)
    if issues:
        print("RELEASE BLOCKED: local prerequisite checks failed")
        for issue in issues:
            print("- " + issue)
        return 0 if args.report_only else 1
    print("Local metadata and lock structure checks passed; CI, locked builds, security review and approval still required.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
