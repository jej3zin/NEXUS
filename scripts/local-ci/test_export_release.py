from pathlib import Path
import os

import pytest

import export_release as exporter
from release_integrity import tree_digest

HEAD = "a" * 40


@pytest.fixture
def build(tmp_path):
    source = tmp_path / "source"
    seed = tmp_path / "seed"
    reports = tmp_path / "reports"
    for path in (source, seed, reports):
        path.mkdir(mode=0o700)
    version = "cpython-3.12.16-linux-x86_64-gnu"
    python = seed / ".local/share/uv/python" / version
    paths = {
        python / "bin/python3.12": b"interpreter",
        python / "lib/python3.12/os.py": b"stdlib",
        source / "apps/backend/.venv/pyvenv.cfg":
            ("home = /home/.local/share/uv/python/" + version + "/bin\n").encode(),
        source / "apps/backend/.venv/lib/python3.12/site-packages/fastapi/__init__.py": b"dependency",
        source / "apps/backend/nexus/main.py": b"backend",
        source / exporter.DESKTOP: b"desktop",
        source / "scripts/start-profile.py": b"launcher",
        source / "scripts/consolidation/endurance_pilot.py": b"runner",
        source / "scripts/unreviewed.py": b"excluded",
        source / "apps/desktop/node_modules/irrelevant": b"excluded",
        source / "apps/backend/nexus/__pycache__/stale.pyc": b"excluded",
    }
    for path, data in paths.items():
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o700)
    (python / "bin/python").symlink_to("python3.12")
    return source, seed, reports, python


def test_export_copies_only_runtime_and_binds_probe(build):
    source, seed, reports, python = build
    seen = []
    def probe(package, sha):
        assert sha == HEAD
        assert (package / exporter.PYTHON).read_bytes() == b"interpreter"
        assert (package / "runtime/python/bin/python").read_bytes() == b"interpreter"
        assert not (package / "runtime/python/bin/python").is_symlink()
        assert not (package / "apps/backend/.venv").exists()
        assert not (package / "apps/desktop/node_modules").exists()
        assert not (package / "apps/backend/nexus/__pycache__").exists()
        assert not (package / "approved-release").exists()
        assert (package / "scripts/start-profile.py").read_bytes() == b"launcher"
        assert (package / "scripts/consolidation/endurance_pilot.py").read_bytes() == b"runner"
        assert not (package / "scripts/unreviewed.py").exists()
        seen.append(tree_digest(package))
    result = exporter.export(source, seed, reports, head=HEAD, probe=probe, digest=tree_digest)
    package = reports / "artifacts" / result["name"]
    assert result["packaged_health"] is True
    assert result["sha256"] == seen[0] == tree_digest(package)
    assert (package / exporter.PYTHON).stat().st_ino != (python / "bin/python3.12").stat().st_ino


def test_probe_failure_never_publishes(build):
    source, seed, reports, _ = build
    def fail(*args):
        raise RuntimeError("health failed")
    with pytest.raises(RuntimeError, match="health failed"):
        exporter.export(source, seed, reports, head=HEAD, probe=fail, digest=tree_digest)
    assert not list((reports / "artifacts").iterdir())


def test_probe_mutation_never_publishes(build):
    source, seed, reports, _ = build
    def mutate(package, sha):
        (package / "apps/backend/nexus/main.py").write_bytes(b"changed")
    with pytest.raises(PermissionError, match="changed"):
        exporter.export(source, seed, reports, head=HEAD, probe=mutate, digest=tree_digest)
    assert not list((reports / "artifacts").iterdir())


@pytest.mark.parametrize("kind", ["escape", "absolute", "cycle", "fifo"])
def test_rejects_unsafe_python_tree(build, kind):
    source, seed, reports, python = build
    link = python / "bad"
    if kind == "escape":
        link.symlink_to("../../../../../../source")
    elif kind == "absolute":
        link.symlink_to(python / "bin/python3.12")
    elif kind == "cycle":
        link.symlink_to(".")
    else:
        os.mkfifo(link)
    with pytest.raises((ValueError, OSError)):
        exporter.export(source, seed, reports, head=HEAD,
                        probe=lambda *args: pytest.fail("unsafe package executed"), digest=tree_digest)
    assert not list((reports / "artifacts").iterdir())


def test_rejects_nonseed_python_home(build):
    source, seed, reports, _ = build
    (source / "apps/backend/.venv/pyvenv.cfg").write_text("home = /usr/bin\n")
    with pytest.raises(ValueError, match="seed-backed"):
        exporter.export(source, seed, reports, head=HEAD,
                        probe=lambda *args: pytest.fail("unsafe package executed"), digest=tree_digest)


def test_seed_minor_alias_resolves_inside_installations(build):
    source, seed, reports, python = build
    alias = python.parent / "cpython-3.12-linux-x86_64-gnu"
    alias.symlink_to(python.name, target_is_directory=True)
    (source / "apps/backend/.venv/pyvenv.cfg").write_text(
        "home = /home/.local/share/uv/python/" + alias.name + "/bin\n")
    result = exporter.export(source, seed, reports, head=HEAD,
                             probe=lambda *args: None, digest=tree_digest)
    assert result["packaged_health"] is True


def test_standard_site_packages_readme_does_not_block_packaging(build):
    source, seed, reports, python = build
    packages = python / "lib/python3.12/site-packages"
    packages.mkdir(mode=0o700)
    (packages / "README.txt").write_text("standard CPython site-packages")
    result = exporter.export(source, seed, reports, head=HEAD,
                             probe=lambda *args: None, digest=tree_digest)
    assert result["packaged_health"] is True


def test_preinstalled_dependencies_are_excluded(build):
    source, seed, reports, python = build
    packages = python / "lib/python3.12/site-packages"
    packages.mkdir(mode=0o700)
    (packages / "unknown.py").write_text("unreviewed")
    (packages / "unreviewed.pth").write_text("import unknown")
    result = exporter.export(source, seed, reports, head=HEAD,
                             probe=lambda *args: None, digest=tree_digest)
    copied = reports / "artifacts" / result["name"] / "runtime/python/lib/python3.12/site-packages"
    assert not (copied / "unknown.py").exists()
    assert not (copied / "unreviewed.pth").exists()
    assert (copied / "fastapi/__init__.py").read_bytes() == b"dependency"


def test_link_to_excluded_dependency_tree_blocks(build):
    source, seed, reports, python = build
    packages = python / "lib/python3.12/site-packages"
    packages.mkdir(mode=0o700)
    (packages / "unknown.py").write_text("unreviewed")
    (python / "bad").symlink_to("lib/python3.12/site-packages/unknown.py")
    with pytest.raises(ValueError, match="Link to excluded"):
        exporter.export(source, seed, reports, head=HEAD,
                        probe=lambda *args: pytest.fail("unsafe package executed"), digest=tree_digest)
    assert not list((reports / "artifacts").iterdir())


@pytest.mark.parametrize("relative", ["scripts/start-profile.py", "scripts/consolidation/endurance_pilot.py"])
@pytest.mark.parametrize("change", ["missing", "symlink", "oversize"])
def test_g6_inputs_fail_closed(build, relative, change):
    source, seed, reports, _ = build
    path = source / relative
    path.unlink()
    if change == "symlink":
        path.symlink_to(source / exporter.DESKTOP)
    elif change == "oversize":
        path.write_bytes(b"x" * (1024**2 + 1))
    with pytest.raises((ValueError, OSError)):
        exporter.export(source, seed, reports, head=HEAD,
                        probe=lambda *args: pytest.fail("incomplete G6 package executed"),
                        digest=tree_digest)
    assert not list((reports / "artifacts").iterdir())
