import hashlib
import json
import os

import pytest

import stage_release as stage
from release_integrity import tree_digest, verify_release

BASE, HEAD = "a" * 40, "b" * 40
EXECUTOR, SEED = "c" * 64, "d" * 64


@pytest.fixture
def reviewed(tmp_path, monkeypatch):
    if os.getuid() == 0:
        pytest.skip("Staging requires a normal user")
    root, source = tmp_path / "managed", tmp_path / "artifact"
    root.mkdir(mode=0o700)
    source.mkdir(mode=0o700)
    (root / "current").symlink_to("releases/" + BASE)
    for name in (*stage.COMPONENTS, "apps/backend/nexus/main.py"):
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("reviewed fixture")
        path.chmod(0o700)
    (source / "release-format").write_text("nexus-local-release-v1\n")
    (source / "release-format").chmod(0o600)
    report = tmp_path / "report.json"
    doc = {"base_sha": BASE, "head_sha": HEAD, "state": "checks_completed",
           "integration_allowed": False, "executor_sha256": EXECUTOR,
           "results": stage._checks(), "preflight": {"ready": True, "missing": [],
               "graphics": {"ready": True, "returncode": 0},
               "dependency_seed": {"sha256": SEED}}}
    doc["artifact"] = {"format": "nexus-local-release-v1", "name": HEAD + "-" + "a"*32,
                       "sha256": tree_digest(source), "packaged_health": True}
    def write():
        report.write_text(json.dumps(doc))
        report.chmod(0o600)
        return hashlib.sha256(report.read_bytes()).hexdigest()
    options = dict(base=BASE, head=HEAD, artifact_sha256=tree_digest(source),
                   report_sha256=write(), executor_sha256=EXECUTOR,
                   seed_sha256=SEED, confirmed=True)
    return root, source, report, options, doc, write


def test_stage_independent_and_never_activates(reviewed):
    root, source, report, options, _, _ = reviewed
    result = stage.stage_release(root, source, report, **options)
    target = root / "releases" / HEAD
    assert os.readlink(root / "current") == "releases/" + BASE
    assert not (root / "state").exists()
    assert not (root / "pending-install.json").exists()
    assert result["activation_allowed"] is False
    assert (target / "approved-release").read_text() == HEAD + "\n"
    assert not (source / "approved-release").exists()
    expected = (root / "approvals" / (HEAD + ".sha256")).read_text().strip()
    verify_release(target, expected)
    assert json.loads((root / "approvals" / (HEAD + ".json")).read_text()) == result
    assert (target / stage.COMPONENTS[0]).stat().st_ino != (source / stage.COMPONENTS[0]).stat().st_ino
    with pytest.raises(FileExistsError):
        stage.stage_release(root, source, report, **options)


@pytest.mark.parametrize("field,value", [
    ("head_sha", "e" * 40), ("state", "blocked"),
    ("integration_allowed", True), ("export_error", "RuntimeError"),
    ("executor_sha256", "f" * 64),
    ("results", []),
])
def test_rejects_even_pinned_incomplete_report(reviewed, field, value):
    root, source, report, options, doc, write = reviewed
    doc[field] = value
    options["report_sha256"] = write()
    with pytest.raises(PermissionError):
        stage.stage_release(root, source, report, **options)
    assert not (root / "releases").exists()


def test_report_bytes_and_artifact_are_independently_pinned(reviewed):
    root, source, report, options, doc, write = reviewed
    report.write_text(report.read_text() + "\n")
    with pytest.raises(PermissionError, match="report digest"):
        stage.stage_release(root, source, report, **options)
    options["report_sha256"] = write()
    (source / stage.COMPONENTS[0]).write_text("modified")
    with pytest.raises(PermissionError, match="integrity mismatch"):
        stage.stage_release(root, source, report, **options)
    assert not (root / "releases" / HEAD).exists()


def test_no_implicit_review_or_overwrite(reviewed):
    root, source, report, options, _, _ = reviewed
    options["confirmed"] = False
    with pytest.raises(PermissionError):
        stage.stage_release(root, source, report, **options)
    options["confirmed"] = True
    (root / "pending-install.json").touch()
    with pytest.raises(RuntimeError, match="recovery"):
        stage.stage_release(root, source, report, **options)
    assert not (root / "releases").exists()


def test_stage_refuses_existing_lifecycle_lock(reviewed):
    root, source, report, options, _, _ = reviewed
    with stage.lifecycle_lock(root), pytest.raises(BlockingIOError):
        stage.stage_release(root, source, report, **options)
    assert not (root / "releases").exists()


def test_rejects_candidate_approval_marker(reviewed):
    root, source, report, options, _, _ = reviewed
    (source / "approved-release").write_text(HEAD + "\n")
    options["artifact_sha256"] = tree_digest(source)
    doc = reviewed[4]
    doc["artifact"]["sha256"] = options["artifact_sha256"]
    options["report_sha256"] = reviewed[5]()
    with pytest.raises(ValueError, match="approval marker"):
        stage.stage_release(root, source, report, **options)
    assert not (root / "releases" / HEAD).exists()


def test_report_must_bind_exact_exported_bytes(reviewed):
    root, source, report, options, doc, write = reviewed
    doc["artifact"]["sha256"] = "f" * 64
    options["report_sha256"] = write()
    with pytest.raises(PermissionError, match="evidence"):
        stage.stage_release(root, source, report, **options)
    assert not (root / "releases").exists()


def test_stage_requires_canonical_managed_root(reviewed):
    root, source, report, options, _, _ = reviewed
    wrong = root.parent / "unexpected"
    wrong.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="Canonical private directories"):
        stage.stage_release(wrong, source, report, **options)
    assert list(wrong.iterdir()) == []


@pytest.mark.parametrize("kind", ["duplicate_top", "duplicate_nested", "nan", "recursive"])
def test_pinned_ambiguous_report_is_rejected(reviewed, kind):
    root, source, report, options, doc, _ = reviewed
    raw = json.dumps(doc)
    if kind == "duplicate_top":
        raw = '{"state":"blocked",' + raw[1:]
    elif kind == "duplicate_nested":
        raw = raw.replace('"ready": true', '"ready": false, "ready": true', 1)
    elif kind == "nan":
        raw = '{"extra":NaN,' + raw[1:]
    else:
        raw = '{"extra":' + "["*2000 + "0" + "]"*2000 + "," + raw[1:]
    report.write_text(raw)
    options["report_sha256"] = hashlib.sha256(report.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="evidence JSON"):
        stage.stage_release(root, source, report, **options)
    assert not (root / "releases").exists()


def test_private_evidence_replaced_during_read(tmp_path, monkeypatch):
    import pathlib
    path = tmp_path / "evidence"
    path.write_text("reviewed")
    path.chmod(0o600)
    replacement = tmp_path / "replacement"
    replacement.write_text("reviewed")
    replacement.chmod(0o600)
    real_lstat = pathlib.Path.lstat
    def replace_on_check(self, *args, **kwargs):
        if self == path and replacement.exists():
            os.replace(replacement, path)
        return real_lstat(self, *args, **kwargs)
    monkeypatch.setattr(pathlib.Path, "lstat", replace_on_check)
    with pytest.raises(ValueError, match="changed during read"):
        stage._read_private(path, 128)


def test_evidence_depth_contract_is_independent_of_runtime():
    limit = stage.MAX_EVIDENCE_DEPTH
    assert stage.strict_evidence_json(b"["*limit + b"0" + b"]"*limit) is not None
    for depth in (limit+1, 2000):
        with pytest.raises(ValueError, match="evidence JSON"):
            stage.strict_evidence_json(b"["*depth + b"0" + b"]"*depth)


def test_evidence_depth_counts_objects_and_arrays_together():
    limit = stage.MAX_EVIDENCE_DEPTH
    raw = '{"key":[' * (limit//2) + '0' + ']}' * (limit//2)
    assert isinstance(stage.strict_evidence_json(raw), dict)
    with pytest.raises(ValueError, match="evidence JSON"):
        stage.strict_evidence_json("[" + raw + "]")


def test_evidence_brackets_inside_strings_do_not_count():
    value = {"message": '[{"' * 2000 + '\\' + '"' + ']}'*2000}
    assert stage.strict_evidence_json(json.dumps(value).encode()) == value


@pytest.mark.parametrize("number", ["1e999", "-1e999", "Infinity", "-Infinity"])
def test_evidence_numeric_overflow_rejected(number):
    with pytest.raises(ValueError, match="evidence JSON"):
        stage.strict_evidence_json('{"number":' + number + '}')
