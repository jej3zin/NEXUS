"""Preflight is a diagnostic, never authorization or execution of candidate code."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts" / "local-ci"


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("missing", [[], ["uv", "cargo", "tauri-driver"]])
def test_toolchain_checked_inside_same_isolation(monkeypatch, missing):
    probe = load("sandbox-check")
    monkeypatch.setattr(probe.os, "getuid", lambda: 1000)
    monkeypatch.setattr(probe.shutil, "which", lambda _: "/usr/bin/bwrap")
    commands = []

    def run(command):
        commands.append(command)
        return SimpleNamespace(returncode=0, stdout=json.dumps({"missing": missing, "uv_path": None if "uv" in missing else "/usr/bin/uv", "uv_version": None if "uv" in missing else "uv 0.13.10"}), stderr="")

    monkeypatch.setattr(probe, "run_probe", run)
    result = probe.probe(toolchain=True)
    assert result["ready"] == (not missing)
    assert result["missing"] == missing
    assert result["dependency_cache_verified"] is False
    assert len(commands) == 2
    for command in commands:
        config_index = command.index("/etc")
        prefix = probe.sandbox_prefix("/usr/bin/bwrap", config_dir=Path(command[config_index - 1]))
        assert command[:len(prefix)] == prefix
        assert command[config_index - 1] != "/etc"
        assert "--unshare-all" in command and "--clearenv" in command
        assert "--bind" not in command
    assert str(Path.home()) == commands[0][-1]
    assert "socket.getaddrinfo" in commands[0][commands[0].index("-c") + 1]


def test_probe_fails_closed_on_invalid_report(monkeypatch):
    probe = load("sandbox-check")
    monkeypatch.setattr(probe.os, "getuid", lambda: 1000)
    monkeypatch.setattr(probe.shutil, "which", lambda _: "/usr/bin/bwrap")
    monkeypatch.setattr(probe, "run_probe", lambda _: SimpleNamespace(
        returncode=0, stdout='["invented"]', stderr=""))
    assert probe.probe(toolchain=True) == {"ready": False, "reason": "toolchain_probe_failed"}


def test_private_report_dir_rejects_symlink_and_public_mode(tmp_path):
    validator = load("validate-candidate")
    private = validator.private_report_dir(tmp_path / "reports")
    assert private.stat().st_mode & 0o077 == 0
    link = tmp_path / "link"
    link.symlink_to(private, target_is_directory=True)
    with pytest.raises(PermissionError):
        validator.private_report_dir(link)
    private.chmod(0o755)
    with pytest.raises(PermissionError):
        validator.private_report_dir(private)


def test_missing_tools_block_before_archive(monkeypatch, tmp_path):
    validator = load("validate-candidate")
    unit = "nexus-validation-" + "a" * 32 + ".service"
    original = Path.read_text

    def read(path, *args, **kwargs):
        if str(path) == "/proc/self/cgroup":
            return "0::/user.slice/" + unit
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    monkeypatch.setattr(validator.planner, "plan", lambda *args: {"checks": []})
    monkeypatch.setattr(validator.os, "getuid", lambda: tmp_path.stat().st_uid or 1000)
    monkeypatch.setattr(validator.shutil, "which", lambda _: "/usr/bin/bwrap")
    reports = tmp_path / "reports"
    reports.mkdir(mode=0o700)
    monkeypatch.setattr(validator, "private_report_dir", lambda path: path)
    monkeypatch.setattr(validator.sandbox, "probe", lambda **kwargs: {
        "ready": False, "reason": "system_tools_missing", "missing": ["uv"]})
    monkeypatch.setattr(validator.subprocess, "run", lambda *args, **kwargs: pytest.fail("No candidate execution"))
    result = validator.validate(tmp_path, "a"*40, "b"*40, unit, reports)
    assert result["state"] == "blocked"
    assert result["results"] == []
    assert result["integration_allowed"] is False
    assert result["preflight"]["missing"] == ["uv"]
    assert not list(reports.iterdir())


def test_native_smoke_uses_locked_backend_python_and_offline_selenium():
    planner = load("validation-plan")
    smoke = [check for check in planner.CHECKS if check[0] == "native_smoke"]
    assert smoke == [("native_smoke", "apps/desktop", (
        "uv", "run", "--project", "../backend", "--locked", "--offline",
        "--with", "selenium>=4.30,<5", "/bin/sh", "-c", planner.XVFB_WRAPPER,
        "nexus-native-smoke", "python", "-u", "smoke_native.py", "src-tauri/target/release/nexus-desktop", "--expect-resource-denial"))]


def test_only_disposable_home_is_mounted(tmp_path):
    probe = load("sandbox-check")
    run_home = tmp_path / "private-run-home"
    run_home.mkdir(mode=0o700)
    command = probe.sandbox_prefix("/usr/bin/bwrap", run_home=run_home)
    mounts = [command[i+1:i+3] for i, arg in enumerate(command) if arg == "--bind"]
    assert mounts == [[str(run_home), "/home"]]
    assert "--clearenv" in command and "--unshare-all" in command
    # Check host-side mount sources, not the guest /home destination.
    sources = [command[i + 1] for i, arg in enumerate(command)
               if arg in {"--bind", "--ro-bind"}]
    assert sources == ["/usr", str(run_home)]
    assert str(Path.home()) not in sources


def make_seed_sources(tmp_path, bundle):
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    sources = {}
    for name, relative in bundle.LAYOUT.items():
        path = inputs / name / Path(relative).name
        path.parent.mkdir()
        if name in bundle.EXECUTABLES:
            path.write_bytes(b"reviewed driver")
            path.chmod(0o700)
        else:
            path.mkdir()
            (path / "package").write_bytes(name.encode())
        sources[name] = path
    return sources


def test_offline_seed_copy_is_independent_and_tampering_blocks(tmp_path):
    import os
    bundle = load("offline-bundle")
    if os.getuid() == 0:
        pytest.skip("Provisioning requires the normal user")
    sources = make_seed_sources(tmp_path, bundle)
    state = tmp_path / "state"
    destination = state / "offline-bundle"
    result = bundle.provision(destination, sources)
    run_home = tmp_path / "run-home"
    run_home.mkdir(mode=0o700)
    manifest = bundle.clone_seed(destination, run_home)
    assert manifest["sha256"] == result["sha256"]
    for key, relative in bundle.LAYOUT.items():
        source = sources[key] if key in bundle.EXECUTABLES else sources[key] / "package"
        target = run_home / relative
        if key not in bundle.EXECUTABLES:
            target /= "package"
        assert target.read_bytes() == source.read_bytes()
        assert target.stat().st_ino != source.stat().st_ino
    (run_home / ".cache/uv/package").write_bytes(b"candidate modification")
    assert (destination / "home/.cache/uv/package").read_bytes() == b"uv_cache"
    assert sources["uv_cache"].joinpath("package").read_bytes() == b"uv_cache"
    (destination / "home/.cache/uv/package").write_bytes(b"tampered")
    second = tmp_path / "second"
    second.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="integrity mismatch"):
        bundle.clone_seed(destination, second)
    assert not list(second.iterdir())


def test_seed_rejects_external_symlinks_and_special_files(tmp_path):
    import os
    bundle = load("offline-bundle")
    source = tmp_path / "cache"
    source.mkdir()
    outside = tmp_path / "secret"
    outside.write_text("not for candidate")
    link = source / "escape"
    link.symlink_to(outside)
    with pytest.raises(ValueError, match="Escaping"):
        bundle.inventory(source)
    link.unlink()
    os.mkfifo(source / "pipe")
    with pytest.raises(ValueError, match="Special"):
        bundle.inventory(source)


def test_seed_rejects_hardlinks_in_persistent_copy(tmp_path):
    import os
    bundle = load("offline-bundle")
    source = tmp_path / "cache"
    source.mkdir()
    original = source / "a"
    original.write_bytes(b"package")
    os.link(original, source / "b")
    with pytest.raises(ValueError, match="hardlinks"):
        bundle.inventory(source, independent=True)


def test_seed_never_accepts_broad_personal_home(tmp_path):
    import os
    bundle = load("offline-bundle")
    if os.getuid() == 0:
        pytest.skip("Provisioning requires the normal user")
    sources = make_seed_sources(tmp_path, bundle)
    sources["uv_cache"] = tmp_path
    with pytest.raises(ValueError, match="dedicated"):
        bundle.provision(tmp_path / "state" / "offline-bundle", sources)


def test_seeded_preflight_has_disposable_bin_and_no_personal_home(tmp_path):
    probe = load("sandbox-check")
    run_home = tmp_path / "run"
    run_home.mkdir(mode=0o700)
    command = probe.sandbox_prefix("/usr/bin/bwrap", run_home=run_home)
    assert "/home/.local/bin:/usr/bin" in command
    assert "UV_PYTHON" in command and "3.12" in command
    assert "UV_PYTHON_DOWNLOADS" in command and "never" in command
    # Check host-side mount sources, not the guest /home destination.
    sources = [command[i + 1] for i, arg in enumerate(command)
               if arg in {"--bind", "--ro-bind"}]
    assert sources == ["/usr", str(run_home)]
    assert str(Path.home()) not in sources


def test_uv_snapshot_omits_cached_venvs_but_preserves_wheels(tmp_path):
    import shutil
    bundle = load("offline-bundle")
    root = tmp_path / "uv"
    archive = root / "archive-v0"
    venv = archive / "cached-env"
    (venv / "bin").mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = /external/python")
    (venv / "bin/python").symlink_to("/external/python")
    package = archive / "cached-wheel"
    package.mkdir()
    (package / "module.py").write_text("value = 1")
    wheels = root / "wheels-v6"
    wheels.mkdir()
    (wheels / "package").symlink_to("../archive-v0/cached-wheel")
    environments = root / "environments-v2"
    environments.mkdir()
    (environments / "cached").symlink_to("../archive-v0/cached-env")
    (root / "old-env-reference").symlink_to("archive-v0/cached-env")
    ignore, omitted = bundle.uv_cache_filter(root)
    assert omitted == 2
    bundle.inventory(root, ignore=ignore)
    snapshot = tmp_path / "snapshot"
    shutil.copytree(root, snapshot, symlinks=True, ignore=ignore)
    bundle.inventory(snapshot, independent=True)
    assert (snapshot / "wheels-v6/package/module.py").read_text() == "value = 1"
    assert not (snapshot / "archive-v0/cached-env").exists()
    assert not (snapshot / "environments-v2").exists()
    assert not (snapshot / "old-env-reference").is_symlink()
    assert (venv / "bin/python").is_symlink()
    assert (environments / "cached").is_symlink()


def test_uv_snapshot_still_rejects_unrelated_external_link(tmp_path):
    bundle = load("offline-bundle")
    root = tmp_path / "uv"
    archive = root / "archive-v0" / "unknown-package"
    archive.mkdir(parents=True)
    (archive / "unsafe").symlink_to("/etc/passwd")
    ignore, omitted = bundle.uv_cache_filter(root)
    assert omitted == 0
    with pytest.raises(ValueError, match="Escaping"):
        bundle.inventory(root, ignore=ignore)


def test_managed_python_absolute_alias_relocated_inside_seed(tmp_path):
    import os
    bundle = load("offline-bundle")
    if os.getuid() == 0:
        pytest.skip("Provisioning requires the normal user")
    sources = make_seed_sources(tmp_path, bundle)
    root = sources["uv_python"]
    install = root / "cpython-3.12.12-linux-x86_64-gnu"
    install.mkdir()
    (install / "python").write_bytes(b"reviewed python")
    alias = root / "cpython-3.12-linux-x86_64-gnu"
    alias.symlink_to(install, target_is_directory=True)
    destination = tmp_path / "state" / "offline-bundle"
    summary = bundle.provision(destination, sources)
    assert summary["relocated_python_aliases"] == 1
    copied = destination / "home" / bundle.LAYOUT["uv_python"] / alias.name
    assert os.readlink(copied) == install.name
    assert copied.resolve().parent == copied.parent
    assert (copied / "python").read_bytes() == b"reviewed python"
    assert os.readlink(alias) == str(install)
    run_home = tmp_path / "run-home"
    run_home.mkdir(mode=0o700)
    bundle.clone_seed(destination, run_home)
    cloned = run_home / bundle.LAYOUT["uv_python"] / alias.name
    assert cloned.resolve().parent == cloned.parent


@pytest.mark.parametrize("target_name,external", [
    ("cpython-3.12.12-linux-x86_64-gnu", True),
    ("cpython-3.13.1-linux-x86_64-gnu", False),
    ("cpython-3.12.12-linux-aarch64-gnu", False),
])
def test_managed_python_alias_rejects_external_or_mismatched_target(tmp_path, target_name, external):
    bundle = load("offline-bundle")
    root = tmp_path / "python"
    root.mkdir()
    target = (tmp_path if external else root) / target_name
    target.mkdir()
    (root / "cpython-3.12-linux-x86_64-gnu").symlink_to(target, target_is_directory=True)
    with pytest.raises(ValueError, match="not a matching local installation"):
        bundle.uv_python_aliases(root)


def test_unrecognized_absolute_python_link_still_rejected(tmp_path):
    bundle = load("offline-bundle")
    root = tmp_path / "python"
    root.mkdir()
    target = root / "actual"
    target.mkdir()
    (root / "unexpected").symlink_to(target, target_is_directory=True)
    ignore, aliases = bundle.uv_python_aliases(root)
    assert not aliases
    with pytest.raises(ValueError, match="Escaping dependency symlink"):
        bundle.inventory(root, ignore=ignore)


@pytest.mark.parametrize("uv_path,expected", [
    ("/usr/bin/uv", False),
    ("/home/.local/bin/uv", True),
])
def test_seeded_preflight_never_falls_back_to_system_uv(tmp_path, monkeypatch, uv_path, expected):
    probe = load("sandbox-check")
    monkeypatch.setattr(probe.os, "getuid", lambda: 1000)
    monkeypatch.setattr(probe.shutil, "which", lambda _: "/usr/bin/bwrap")
    commands = []

    def run(command):
        commands.append(command)
        return SimpleNamespace(returncode=0, stdout=json.dumps({
            "missing": [], "uv_path": uv_path, "uv_version": "uv 0.13.7"}), stderr="")

    monkeypatch.setattr(probe, "run_probe", run)
    result = probe.probe(toolchain=True, run_home=tmp_path)
    assert result["ready"] is expected
    assert result["uv_path"] == uv_path
    assert result["uv_version"] == "uv 0.13.7"
    assert result["dependency_cache_verified"] is False
    assert ("seeded_uv_required" if not expected else "system_tools_present") == result["reason"]
    assert "UV_CACHE_DIR" in commands[-1] and "/home/.cache/uv" in commands[-1]
    assert "UV_PYTHON_INSTALL_DIR" in commands[-1]


def test_seed_requires_explicit_uv_binary(tmp_path):
    bundle = load("offline-bundle")
    if bundle.os.getuid() == 0:
        pytest.skip("Provisioning requires the normal user")
    sources = make_seed_sources(tmp_path, bundle)
    del sources["uv_binary"]
    with pytest.raises(ValueError, match="six dependency sources"):
        bundle.provision(tmp_path / "state" / "offline-bundle", sources)


def test_guest_config_is_synthetic_and_read_only(tmp_path):
    probe = load("sandbox-check")
    config = probe.write_guest_config(tmp_path / "etc")
    assert set(p.name for p in config.iterdir()) == {
        "hosts", "nsswitch.conf", "passwd", "group", "fonts"}
    font_config = (config / "fonts/fonts.conf").read_text()
    assert "<dir>/usr/share/fonts</dir>" in font_config
    assert "<cachedir>/tmp/nexus-font-cache</cachedir>" in font_config
    assert (config / "hosts").read_text() == "127.0.0.1 localhost\n::1 localhost\n"
    assert (config / "nsswitch.conf").read_text().splitlines() == [
        "hosts: files", "passwd: files", "group: files"]
    assert not (config / "resolv.conf").exists()
    command = probe.sandbox_prefix("/usr/bin/bwrap", config_dir=config)
    mounts = [command[i+1:i+3] for i, arg in enumerate(command)
              if arg in {"--bind", "--ro-bind"}]
    assert mounts == [["/usr", "/usr"], [str(config), "/etc"]]
    assert "--unshare-all" in command
    assert "/etc" not in [mount[0] for mount in mounts]


def test_rust_parallelism_matches_supervisor_budget():
    probe = load("sandbox-check")
    command = probe.sandbox_prefix("/usr/bin/bwrap")
    env = {command[i+1]: command[i+2] for i, arg in enumerate(command)
           if arg == "--setenv"}
    assert env["CARGO_NET_OFFLINE"] == "true"
    assert env["CARGO_BUILD_JOBS"] == "2"
    assert env["CARGO_PROFILE_RELEASE_CODEGEN_UNITS"] == "2"
    assert env["CARGO_PROFILE_RELEASE_BUILD_OVERRIDE_CODEGEN_UNITS"] == "1"
    assert env["RAYON_NUM_THREADS"] == "2"


def test_cold_build_timeouts_remain_bounded():
    validator = load("validate-candidate")
    assert validator.check_timeout("rust") == 1800
    assert validator.check_timeout("release") == 2700
    assert validator.check_timeout("native_smoke") == 900
    assert validator.check_timeout("backend") == 900


@pytest.mark.parametrize("code,stdout,expected", [
    (0, "GRAPHICS_PROBE_OK\n", True),
    (0, "", False),
    (1, "", False),
])
def test_graphics_probe_requires_actual_gtk_and_font_success(monkeypatch, code, stdout, expected):
    probe = load("sandbox-check")
    monkeypatch.setattr(probe.os, "getuid", lambda: 1000)
    monkeypatch.setattr(probe.shutil, "which", lambda _: "/usr/bin/bwrap")
    def run(command):
        assert "--unshare-all" in command
        assert "/var/lib/xkb" in command
        assert "/etc/fonts/fonts.conf" in command
        assert command[command.index("xvfb-run"):command.index("xvfb-run")+5] == [
            "xvfb-run", "-a", "-e", "/dev/stderr", "/usr/bin/python3"]
        return SimpleNamespace(returncode=code, stdout=stdout, stderr="diagnostic")
    monkeypatch.setattr(probe, "run_probe", run)
    result = probe.graphics_probe()
    assert result["ready"] is expected
    assert result["diagnostic"] == "diagnostic"


def test_graphics_is_software_only_with_private_x11_socket_directory():
    probe = load("sandbox-check")
    command = probe.sandbox_prefix("/usr/bin/bwrap")
    env = {command[i+1]: command[i+2] for i, arg in enumerate(command)
           if arg == "--setenv"}
    assert env["__EGL_VENDOR_LIBRARY_FILENAMES"] == "/usr/share/glvnd/egl_vendor.d/50_mesa.json"
    assert env["__GLX_VENDOR_LIBRARY_NAME"] == "mesa"
    assert env["LIBGL_ALWAYS_SOFTWARE"] == "1"
    assert env["GALLIUM_DRIVER"] == "llvmpipe"
    assert env["LP_NUM_THREADS"] == "2"
    socket_index = command.index("/tmp/.X11-unix")
    assert command[socket_index-3:socket_index+1] == [
        "--perms", "1777", "--dir", "/tmp/.X11-unix"]
    assert command.index("--tmpfs") < socket_index
    mounts = [command[i+1:i+3] for i, arg in enumerate(command)
              if arg in {"--bind", "--ro-bind", "--dev-bind"}]
    assert mounts == [["/usr", "/usr"]]
    assert "--unshare-all" in command
    assert "WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS" not in env


@pytest.mark.parametrize("exit_code", [0, 1, 42])
def test_xvfb_wrapper_preserves_exit_code_and_private_log(tmp_path, exit_code):
    import os
    import subprocess
    planner = load("validation-plan")
    fake = tmp_path / "xvfb-run"
    fake.write_text(
        '#!/bin/sh\n'
        'test "$1" = -a && test "$2" = -e || exit 97\n'
        'test -f "$3" || exit 98\n'
        'printf "%s\\n" "$3" > "$TEST_LOG_PATH"\n'
        'printf "test Xvfb diagnostic\\n" >> "$3"\n'
        'shift 3\n'
        'exec "$@"\n')
    fake.chmod(0o700)
    log_path = tmp_path / "log-path"
    result = subprocess.run(
        ["/bin/sh", "-c", planner.XVFB_WRAPPER, "nexus-native-smoke",
         "/bin/sh", "-c", 'printf "child output\\n"; exit "$1"', "test", str(exit_code)],
        env=dict(os.environ, PATH=str(tmp_path) + ":/usr/bin", TEST_LOG_PATH=str(log_path)),
        capture_output=True, text=True, timeout=10)
    assert result.returncode == exit_code
    assert "child output" in result.stdout
    assert "test Xvfb diagnostic" in result.stderr
    assert f"Xvfb command exited {exit_code}" in result.stderr
    assert not Path(log_path.read_text().strip()).exists()
    assert "/dev/stderr" not in planner.XVFB_WRAPPER
