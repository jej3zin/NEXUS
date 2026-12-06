"""Terminal allowlist and non-bypassable denial of system mutation entry points."""
import json
import os
import sys

import pytest

from nexus import developer_apps_controller as controller
from nexus import developer_apps, developer_app_plan, developer_storage, developer_restore_drill
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile


@pytest.mark.parametrize("operation", controller.BLOCKED)
def test_system_commands_refused_before_opening_managed_state(monkeypatch, capsys, operation):
    monkeypatch.setattr(controller, "open_managed_controller",
                        lambda *a: pytest.fail("blocked operation opened managed state"))
    monkeypatch.setattr(controller, "confirm", lambda *a: pytest.fail("blocked operation requested approval"))
    assert controller.main([operation]) == 1
    result = json.loads(capsys.readouterr().err)
    assert result["state"] == "refused"
    assert result["authorization_to_execute"] is False
    assert "recovery" in result["error"]


@pytest.mark.parametrize("operation", [*controller.BLOCKED, "shell", "sudo", "install", "rollback"])
def test_dispatch_never_calls_unapproved_operation(operation):
    with pytest.raises((PermissionError, ValueError)):
        controller.dispatch(None, None, operation, confirm=lambda *a: pytest.fail("unexpected approval"))


@pytest.mark.parametrize("argv", [["shell"], ["inventory", "extra"], ["preview-remove"],
                                  ["system-install", "--force"], ["system-rollback", "receipt"]])
def test_parser_rejects_arbitrary_arguments(monkeypatch, argv):
    monkeypatch.setattr(controller, "open_managed_controller",
                        lambda *a: pytest.fail("invalid command opened managed state"))
    with pytest.raises(SystemExit) as exc:
        controller.main(argv)
    assert exc.value.code == 2


@pytest.mark.parametrize("target", ["pacman", "glibc", "../unsafe"])
def test_protected_or_invalid_removal_never_opens_state(monkeypatch, target):
    monkeypatch.setattr(controller, "open_managed_controller",
                        lambda *a: pytest.fail("invalid target opened managed state"))
    assert controller.main(["preview-remove", target]) == 1


@pytest.mark.parametrize("operation,module,method", [
    ("inventory", developer_apps, "inventory_apps"),
    ("preview-remove", developer_app_plan, "plan_apps"),
    ("storage", developer_storage, "inspect_storage"),
    ("restore-drill", developer_restore_drill, "restore_drill")])
def test_only_selected_diagnostic_policy_and_fixed_dispatch(monkeypatch, capsys, operation, module, method):
    root, guardian = object(), object()
    seen = []
    def opening(actions):
        assert actions == {module.ACTION}
        seen.append("opened")
        return root, guardian
    monkeypatch.setattr(controller, "open_managed_controller", opening)
    def selected(*args, **kwargs):
        assert args[:2] == (root, guardian)
        assert args[2:] == (("remove", "fixture") if operation == "preview-remove" else ())
        assert kwargs == {"confirm": controller.confirm}
        seen.append("called")
        return {"authorization_to_execute": False, "result": "diagnostic"}
    monkeypatch.setattr(module, method, selected)
    assert controller.main([operation, "fixture"] if operation == "preview-remove" else [operation]) == 0
    assert seen == ["opened", "called"]
    assert json.loads(capsys.readouterr().out)["authorization_to_execute"] is False


def test_unexpected_authority_is_not_printed_as_success(monkeypatch, capsys):
    monkeypatch.setattr(controller, "open_managed_controller", lambda *a: (None, None))
    monkeypatch.setattr(controller, "dispatch", lambda *a, **kw: {"authorization_to_execute": True})
    assert controller.main(["storage"]) == 1
    output = capsys.readouterr()
    assert not output.out
    assert json.loads(output.err)["authorization_to_execute"] is False


def test_terminal_confirmation_requires_tty(monkeypatch):
    monkeypatch.setattr(os, "getuid", lambda: 1000)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    with pytest.raises(PermissionError, match="interactive terminal"):
        controller.confirm("diagnostic")


def test_terminal_confirmation_rejects_root(monkeypatch):
    monkeypatch.setattr(os, "getuid", lambda: 0)
    with pytest.raises(PermissionError, match="interactive terminal"):
        controller.confirm("diagnostic")


def test_confirmation_requires_exact_yes(monkeypatch):
    monkeypatch.setattr(os, "getuid", lambda: 1000)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    assert controller.confirm("diagnostic") is False
    monkeypatch.setattr("builtins.input", lambda prompt: "YES")
    assert controller.confirm("diagnostic") is True


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit native managed diagnostic dispatch")
def test_native_diagnostic_dispatch(profile):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({developer_storage.ACTION, developer_restore_drill.ACTION})))
    storage = controller.dispatch(root, guardian, "storage", confirm=lambda s: True)
    drill = controller.dispatch(root, guardian, "restore-drill", confirm=lambda s: True)
    assert storage["authorization_to_execute"] is False
    assert drill["fixture_restore_verified"] is True
    assert drill["system_restore_verified"] is False
    assert drill["authorization_to_execute"] is False
    assert not guardian.approvals
    print("NATIVE DEVELOPER APP DIAGNOSTIC CONTROLLER: PASS", flush=True)
