#!/usr/bin/env python3
"""R4b4: separate automatic and explicitly known Portuguese fixture gates."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import resource
import socket
import subprocess
import sys
import tempfile
import time

SCRIPT = Path(__file__).resolve()
PKG = SCRIPT.parents[1] / "apps/backend/nexus"
UNIT = "nexus-speech-resource-qualification.service"
PYTHON = "/usr/bin/python3"
HOST_ENGINE = "/usr/bin/whisper-cli"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def environment():
    uid = os.getuid()
    return {"PATH": "/usr/bin", "LC_ALL": "C", "XDG_RUNTIME_DIR": f"/run/user/{uid}",
            "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{uid}/bus"}


def expected_path(uid):
    return f"/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/{UNIT}"


def verify_isolation():
    host = os.environ.get("NEXUS_HOST_NETNS", "")
    decoy = os.environ.get("NEXUS_SPEECH_DECOY", "")
    require(re.fullmatch(r"net:\[\d+\]", host) is not None
            and os.readlink("/proc/self/ns/net") != host,
            "Expected separate network namespace")
    require({name for _, name in socket.if_nameindex()} == {"lo"},
            "Unexpected network interface inventory")
    require(decoy.startswith("/tmp/nexus-speech-host-") and not Path(decoy).exists(),
            "Host private decoy visible")
    require(all(not Path(path).exists() for path in ("/home", "/run/user", "/sys", "/dev/dri", "/dev/nvidia0")),
            "Unexpected host filesystem or GPU device")
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    require(status.get("NoNewPrivs", "").strip() == "1"
            and int(status.get("CapEff", "1").strip(), 16) == 0,
            "Privilege isolation unavailable")
    for name in os.listdir("/proc/self/fd"):
        if int(name) > 2:
            try:
                os.fstat(int(name))
            except OSError:
                continue
            raise RuntimeError("Unexpected inherited descriptor")
    for path in ("/engine/whisper-cli", "/model/model.bin"):
        require(not os.access(path, os.W_OK), "Pinned artifact mount is writable")
    print("PASS: network namespace, loopback only, private paths, no GPU/capabilities, pinned read-only artifacts", flush=True)


def report_evidence(item, *, model_profile):
    record = asdict(item)
    record.update(model_profile=model_profile, expected_language=item.language,
                  language_match=item.language_match,
                  word_error_gate=item.word_error_gate, quality_passed=item.quality_passed)
    print("SPEECH EVIDENCE:", json.dumps(record, sort_keys=True), flush=True)


def report_portuguese_diagnostic(item, *, model_profile):
    record = asdict(item)
    record["model_profile"] = model_profile
    # Forced output is a reported language, not language identification.
    forced = record["forced"]
    forced["reported_language"] = forced.pop("detected_language")
    forced["word_error_gate"] = item.forced.word_error_gate
    forced["auto_quality_passed"] = item.forced.quality_passed
    print("PORTUGUESE DIAGNOSTIC:", json.dumps(record, sort_keys=True), flush=True)


def report_known_portuguese(fixture_id, item, *, model_profile):
    record = asdict(item)
    record["reported_language"] = record.pop("detected_language")
    record.update(fixture_id=fixture_id, model_profile=model_profile,
                  expected_language=item.language, word_error_gate=item.word_error_gate,
                  known_pt_passed=item.known_pt_passed, auto_quality_passed=item.quality_passed,
                  auto_language_qualified=False)
    print("KNOWN PORTUGUESE EVIDENCE:", json.dumps(record, sort_keys=True), flush=True)


def inside(args):
    sys.path.insert(0, "/qualify")
    from nexus.library_media_speech_fixture import (
        qualify_speech, qualification_model, diagnose_portuguese, qualify_known_portuguese,
    )
    from nexus.library_media_transcription import SpeechProfile
    verify_isolation()
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (4*1024*1024, 4*1024*1024))
    selected = qualification_model(args.model_profile, args.model_sha256, size=args.model_bytes)
    profile = SpeechProfile(args.engine_sha256, args.model_sha256,
                            args.model_bytes, selected.model_type, 2)
    print("MODEL PROFILE:", args.model_profile, flush=True)
    print("ENGINE SHA-256:", profile.engine_sha256, flush=True)
    print("MODEL SHA-256:", profile.model_sha256, "bytes:", profile.model_bytes, flush=True)
    if args.diagnose_pt:
        result = diagnose_portuguese(profile, cancelled=lambda: False)
        require(not result.auto_language_qualified and not result.production_qualified,
                "Unexpected diagnostic qualification")
        report_portuguese_diagnostic(result, model_profile=args.model_profile)
        print("NOTE: forced Portuguese diagnostic only; no automatic language or production qualification",
              flush=True)
        return
    if args.qualify_known_pt:
        evidence = qualify_known_portuguese(
            profile, cancelled=lambda: False,
            report=lambda fixture_id, item: report_known_portuguese(
                fixture_id, item, model_profile=args.model_profile))
        require(len(evidence) == 2 and all(item.known_pt_passed and not item.quality_passed
                                          for item in evidence), "Incomplete known-Portuguese fixture evidence")
        print("NOTE: explicit known Portuguese synthetic gate only; auto language and production not qualified",
              flush=True)
        return
    evidence = qualify_speech(profile, cancelled=lambda: False,
                              report=lambda item: report_evidence(item, model_profile=args.model_profile))
    require([item.language for item in evidence] == ["en", "pt"]
            and all(item.quality_passed for item in evidence), "Incomplete synthetic fixture evidence")
    print("PASS: two authored synthetic fixtures, automatic language and bounded transcription; review required", flush=True)
    print("NOTE: dynamic dependencies are host /usr read-only, not individually pinned; no production/GPU qualification", flush=True)
    print("=== R4b2 SANDBOX SPEECH FIXTURE PASS ===", flush=True)


def sandbox_command(decoy, engine_fd, model_fd, engine_digest, model_digest, size, model_profile,
                    diagnose_pt=False, qualify_known_pt=False):
    require(not (diagnose_pt and qualify_known_pt), "Conflicting speech modes")
    argv = ["/usr/bin/bwrap", "--unshare-all", "--unshare-user", "--disable-userns",
            "--die-with-parent", "--new-session", "--cap-drop", "ALL", "--clearenv",
            "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/tmp",
            "--setenv", "LC_ALL", "C",
            "--setenv", "NEXUS_HOST_NETNS", os.readlink("/proc/self/ns/net"),
            "--setenv", "NEXUS_SPEECH_DECOY", str(decoy),
            "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev",
            "--size", str(16*1024*1024), "--tmpfs", "/tmp",
            "--size", str(4*1024*1024), "--tmpfs", "/input",
            "--size", str(4*1024*1024), "--tmpfs", "/output",
            "--dir", "/qualify", "--dir", "/qualify/nexus",
            "--dir", "/engine", "--dir", "/model",
            "--perms", "0500", "--ro-bind-data", str(engine_fd), "/engine/whisper-cli",
            "--perms", "0400", "--ro-bind-data", str(model_fd), "/model/model.bin"]
    for link in ("/lib", "/lib64"):
        if os.path.exists(link):
            target = os.path.realpath(link)
            require(target in ("/usr/lib", "/usr/lib64"), "Unsupported host library layout")
            argv.extend(("--symlink", target.removeprefix("/"), link))
    for name in ("__init__.py", "library_media_subtitles.py", "library_media_transcription.py",
                 "library_media_speech_fixture.py", "library_scanner_seals.py"):
        argv.extend(("--ro-bind", str(PKG/name), "/qualify/nexus/"+name))
    argv.extend(("--ro-bind", str(SCRIPT), "/qualify/worker.py",
                 "--remount-ro", "/", "--chdir", "/tmp", "--",
                 PYTHON, "-I", "-S", "/qualify/worker.py", "--inside",
                 "--engine-sha256", engine_digest, "--model-sha256", model_digest,
                 "--model-bytes", str(size), "--model-profile", model_profile))
    if diagnose_pt:
        argv.append("--diagnose-pt")
    if qualify_known_pt:
        argv.append("--qualify-known-pt")
    return argv


def service(args):
    sys.path.insert(0, str(PKG.parent))
    from qualify_library_acquisition_resources import CGROOT, MANAGER, fields, snapshot, singleton, delta
    from nexus.library_media_speech_fixture import (
        artifact_identity, pin_artifact, qualification_model, MAX_ENGINE,
    )
    selected = qualification_model(args.model_profile, args.model_sha256)
    uid = os.getuid()
    group = expected_path(uid)
    require(uid != 0 and Path("/proc/self/cgroup").read_text().splitlines() == ["0::"+group],
            "Expected dedicated regular user cgroup")
    cmd = ["/usr/bin/systemctl", "--user", "show", UNIT]
    for key in (*MANAGER, "InvocationID", "MainPID", "ControlGroup", "ActiveState"):
        cmd.extend(("-p", key))
    record = fields(subprocess.check_output(cmd, text=True, timeout=10, env=environment()), "=")
    invocation = os.environ.get("INVOCATION_ID", "")
    require(re.fullmatch(r"[a-f0-9]{32}", invocation) is not None
            and record.get("InvocationID") == invocation and record.get("MainPID") == str(os.getpid())
            and record.get("ControlGroup") == group and record.get("ActiveState") == "active"
            and all(record.get(k) == v for k, v in MANAGER.items()), "Systemd policy mismatch")
    path = CGROOT/group.lstrip("/")
    singleton(path, os.getpid())
    before = snapshot(path)
    print("PASS: exact manager and kernel limits; memory=768MiB, swap=0, CPU=50%, tasks=64", flush=True)
    start = time.monotonic()
    engine_digest, _ = artifact_identity(HOST_ENGINE, MAX_ENGINE)
    with pin_artifact(HOST_ENGINE, engine_digest, MAX_ENGINE) as (engine_fd, _):
        with pin_artifact(args.model, args.model_sha256, selected.size) as (model_fd, size):
            qualification_model(args.model_profile, args.model_sha256, size=size)
            with tempfile.TemporaryDirectory(prefix="nexus-speech-host-", dir="/tmp") as scratch:
                decoy = Path(scratch)/"private.txt"
                decoy.write_text("generated host-only decoy")
                process = subprocess.Popen(
                    sandbox_command(decoy, engine_fd, model_fd, engine_digest, args.model_sha256,
                                    size, args.model_profile, args.diagnose_pt, args.qualify_known_pt),
                    cwd="/", env={"PATH": "/usr/bin", "LC_ALL": "C"},
                    stdin=subprocess.DEVNULL, close_fds=True, pass_fds=(engine_fd, model_fd))
                try:
                    require(Path(f"/proc/{process.pid}/cgroup").read_text().splitlines() == ["0::"+group],
                            "Sandbox launcher outside capped cgroup")
                    remaining = max(1, 105-(time.monotonic()-start))
                    exit_code = process.wait(timeout=remaining)
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=5)
                require(decoy.read_text() == "generated host-only decoy", "Host decoy changed")
            require(artifact_identity(args.model, selected.size) == (args.model_sha256, size)
                    and artifact_identity(HOST_ENGINE, MAX_ENGINE)[0] == engine_digest,
                    "Host model/engine changed")
    singleton(path, os.getpid())
    metrics = delta(before, snapshot(path))
    metrics["wall_seconds"] = round(time.monotonic()-start, 3)
    print("GROUP RESOURCE METRICS:", json.dumps(metrics, sort_keys=True), flush=True)
    print("PASS: exact model preserved; no ceiling/OOM events or remaining descendants", flush=True)
    require(exit_code == 0, "Isolated native speech fixture failed; resource cleanup verified")


def confirm_collection(listed, group_exists, exit_code):
    deadline = time.monotonic()+10
    while listed() or group_exists():
        require(time.monotonic() < deadline, "Speech unit/cgroup cleanup unconfirmed")
        time.sleep(.2)
    print("PASS: systemd service and cgroup collected", flush=True)
    # Collection is independent of the speech result, never a substitute.
    require(exit_code == 0, "Native speech qualification failed (unit collected)")


def launch(args):
    sys.path.insert(0, str(PKG.parent))
    from qualify_library_acquisition_resources import CGROOT, PROPERTIES, RUNTIME
    from nexus.library_media_speech_fixture import qualification_model
    uid = os.getuid()
    require(uid != 0, "Run as regular user, without sudo")
    require(args.model and Path(args.model).is_absolute()
            and re.fullmatch(r"[a-f0-9]{64}", args.model_sha256 or "") is not None,
            "Explicit absolute local model and independently verified SHA-256 required")
    require(args.model_bytes is None and args.engine_sha256 is None,
            "Unexpected internal arguments")
    qualification_model(args.model_profile, args.model_sha256)
    path = CGROOT/expected_path(uid).lstrip("/")
    env = environment()
    def listed():
        return bool(subprocess.check_output(["/usr/bin/systemctl", "--user", "list-units", "--all",
            "--plain", "--no-legend", UNIT], text=True, timeout=5, env=env).strip())
    require(not listed() and not path.exists(), "Existing qualification unit; no replacement")
    for tool in (PYTHON, "/usr/bin/bwrap", HOST_ENGINE, "/usr/bin/espeak-ng", "/usr/bin/ffmpeg"):
        require(os.access(tool, os.X_OK), "Required installed executable missing")
    command = ["/usr/bin/systemd-run", "--user", "--wait", "--pipe", "--collect",
               "--unit="+UNIT, "--slice=app.slice", "--service-type=exec"]
    command.extend("-p"+p for p in PROPERTIES)
    command.extend((PYTHON, str(SCRIPT), "--service", "--model", args.model,
                    "--model-sha256", args.model_sha256, "--model-profile", args.model_profile))
    if args.diagnose_pt:
        command.append("--diagnose-pt")
    if args.qualify_known_pt:
        command.append("--qualify-known-pt")
    result = subprocess.run(command, check=False, env=env, timeout=RUNTIME+30)
    confirm_collection(listed, path.exists, result.returncode)
    if args.diagnose_pt:
        print("=== V1.2.6 R4b3 PT DIAGNOSTIC COMPLETE (NOT QUALIFIED) ===", flush=True)
    elif args.qualify_known_pt:
        print("=== V1.2.6 R4b4 KNOWN PORTUGUESE SYNTHETIC PASS (AUTO NOT QUALIFIED) ===", flush=True)
    else:
        print("=== V1.2.6 R4b2 NATIVE SPEECH RESOURCE PASS ===", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--service", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--model", help="Explicit local multilingual GGML model")
    parser.add_argument("--model-profile", choices=("tiny", "base-q8_0"), default="tiny",
                        help="Exact pinned qualification profile; no fallback")
    parser.add_argument("--model-sha256", help="Independently verified exact model digest")
    purpose = parser.add_mutually_exclusive_group()
    purpose.add_argument("--diagnose-pt", action="store_true",
                         help="Only forced Portuguese and UTF-8 source comparison; never qualification")
    purpose.add_argument("--qualify-known-pt", action="store_true",
                         help="Two explicit Portuguese fixtures; never automatic or production qualification")
    parser.add_argument("--engine-sha256", help=argparse.SUPPRESS)
    parser.add_argument("--model-bytes", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.inside:
        inside(args)
    elif args.service:
        require(args.model and Path(args.model).is_absolute(), "Explicit model path required")
        service(args)
    else:
        launch(args)


if __name__ == "__main__":
    main()
