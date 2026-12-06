"""Regression for report publication and concurrent supervised validations."""
import importlib.util
import json
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validator = load("validate-candidate")
acceptance = load("acceptance-test")
A = "nexus-validation-" + "a" * 32 + ".service"
B = "nexus-validation-" + "b" * 32 + ".service"


def test_reports_are_bound_to_invocation(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir(mode=0o700)
    (reports / "report-historical.json").write_text("{}")
    first = validator.publish_report(reports, A, {"service_unit": A})
    second = validator.publish_report(reports, B, {"service_unit": B})
    assert first != second
    assert acceptance.report_for_unit(reports, [A]) == first
    assert acceptance.report_for_unit(reports, [B]) == second
    assert json.loads(first.read_text()) == {"service_unit": A}
    assert first.stat().st_mode & 0o777 == 0o600
    assert first.stat().st_nlink == 1
    assert not list(reports.glob(".report-*"))


def test_no_overwrite_or_partial_report(tmp_path):
    first = validator.publish_report(tmp_path, A, {"original": True})
    with pytest.raises(FileExistsError):
        validator.publish_report(tmp_path, A, {"original": False})
    assert json.loads(first.read_text()) == {"original": True}
    with pytest.raises(TypeError):
        validator.publish_report(tmp_path, B, {"invalid": object()})
    with pytest.raises(FileNotFoundError):
        acceptance.report_for_unit(tmp_path, [B])
    assert not list(tmp_path.glob(".report-*"))


@pytest.mark.parametrize("units", [[], [A, B], ["other.service"], ["../" + A]])
def test_invalid_invocation_denied(tmp_path, units):
    with pytest.raises(ValueError):
        acceptance.report_for_unit(tmp_path, units)


def test_other_report_cannot_satisfy_missing_unit(tmp_path):
    validator.publish_report(tmp_path, B, {"service_unit": B})
    with pytest.raises(FileNotFoundError):
        acceptance.report_for_unit(tmp_path, [A])
