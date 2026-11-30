"""Read-only inventory of explicitly supplied source snapshots for maintainers."""
import ast
from hashlib import sha256

from nexus.self_development import _path

ACTION = "selfdev.inventory.inspect"
MAX_FILES = 32
MAX_FILE_BYTES = 64 * 1024
MAX_TOTAL_BYTES = 512 * 1024


def inspect_sources(guardian, *, allowed_paths, snapshots):
    """Inspect supplied bytes, never enumerate or open a real repository.

    The caller is a trusted maintenance controller. The result is informational:
    no fixes, execution, imports, model calls, or changes to source files.
    """
    guardian.require(ACTION)
    if not isinstance(snapshots, dict) or not 1 <= len(snapshots) <= MAX_FILES:
        raise ValueError("Invalid snapshot count")
    scope = frozenset(_path(path) for path in allowed_paths)
    total = 0
    for path, data in snapshots.items():
        if _path(path) not in scope:
            raise PermissionError("Path outside inspection scope")
        if not path.endswith(".py"):
            raise ValueError("Only Python source is supported")
        if type(data) is not bytes or len(data) > MAX_FILE_BYTES:
            raise ValueError("Invalid source bytes or size")
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise ValueError("Snapshot total exceeds limit")

    records = []
    for path, data in sorted(snapshots.items()):
        guardian.require(ACTION)
        record = {
            "path": path,
            "sha256": sha256(data).hexdigest(),
            "bytes": len(data),
            "lines": len(data.splitlines()),
            "status": "parsed",
        }
        try:
            tree = ast.parse(data.decode("utf-8"), filename=path)
        except UnicodeDecodeError:
            record["status"] = "invalid_encoding"
        except (SyntaxError, ValueError):
            record["status"] = "invalid_syntax"
        except RecursionError:
            record["status"] = "analysis_limit"
        else:
            record["top_level_functions"] = sum(
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                for node in tree.body
            )
            record["top_level_classes"] = sum(isinstance(node, ast.ClassDef) for node in tree.body)
        records.append(record)
    guardian.require(ACTION)
    return {
        "files": records,
        "total_bytes": total,
        "parsed": sum(record["status"] == "parsed" for record in records),
        "requires_review": sum(record["status"] != "parsed" for record in records),
        "execution_performed": False,
    }
