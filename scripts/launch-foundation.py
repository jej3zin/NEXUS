#!/usr/bin/env python3
"""Linux Foundation launcher. Own only the processes started by this session."""
import argparse
from contextlib import contextmanager
import http.client
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "apps/backend"
DESKTOP = ROOT / "apps/desktop"
HOST = "127.0.0.1"
PORT = 8765


def session_directory():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    directory = (Path(runtime) / "nexus-foundation" if runtime else
                 Path(tempfile.gettempdir()) / f"nexus-foundation-{os.getuid()}")
    if not directory.is_absolute():
        raise RuntimeError("Diretório de sessão precisa ser absoluto.")
    directory.mkdir(mode=0o700, exist_ok=True)
    meta = directory.lstat()
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
        raise RuntimeError("Diretório de sessão inseguro.")
    return directory


def request_focus(directory):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(0.5)
        try:
            client.connect(str(directory / "focus.sock"))
        except (FileNotFoundError, ConnectionRefusedError, TimeoutError):
            return False
    return True


@contextmanager
def own_session(directory):
    import fcntl
    fd = os.open(directory / "session.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        meta = os.fstat(fd)
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077 or meta.st_nlink != 1:
            raise RuntimeError("Bloqueio de sessão inseguro.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            # Only the lock owner may replace the last session's socket.
            endpoint = directory / "focus.sock"
            endpoint.unlink(missing_ok=True)
            try:
                yield True
            finally:
                endpoint.unlink(missing_ok=True)
    finally:
        os.close(fd)


def reserve_port(port):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((HOST, port))
        listener.listen(128)
        return listener
    except OSError:
        listener.close()
        raise


def healthy(port, token_path):
    connection = None
    try:
        fd = os.open(token_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as token_file:
            meta = os.fstat(token_file.fileno())
            if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
                    or meta.st_mode & 0o077 or meta.st_nlink != 1 or meta.st_size not in (64, 65)):
                return False
            token = token_file.read(66).removesuffix(b"\n").decode("ascii")
        if len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
            return False
        connection = http.client.HTTPConnection(HOST, port, timeout=1)
        connection.request("GET", "/health", headers={"Authorization": "Bearer " + token})
        response = connection.getresponse()
        if response.status != 200:
            return False
        payload = json.loads(response.read(4096))
        return isinstance(payload, dict) and payload.get("status") == "ok" and payload.get("database") == "ok"
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        if connection is not None:
            connection.close()


def signal_group(process, sig):
    try:
        os.killpg(process.pid, sig)
        return True
    except ProcessLookupError:
        return False


def stop_group(process, timeout=8):
    if process is None:
        return
    if signal_group(process, signal.SIGTERM):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            process.poll()
            if not signal_group(process, 0):
                break
            time.sleep(0.05)
        else:
            signal_group(process, signal.SIGKILL)
    process.wait(timeout=3)


class BackendFailure(RuntimeError):
    pass


def start_backend(command, listener):
    fd = listener.fileno()
    return subprocess.Popen(
        [*command, "--fd", str(fd), "--timeout-graceful-shutdown", "5"],
        cwd=BACKEND, start_new_session=True, pass_fds=(fd,),
    )


def wait_ready(backend, port, token_path, stop, timeout, desktop=None):
    deadline = time.monotonic() + timeout
    while not stop.is_set():
        if desktop is not None and desktop.poll() is not None:
            return False
        if backend.poll() is not None:
            raise BackendFailure("Backend encerrou antes de ficar pronto.")
        if healthy(port, token_path):
            return True
        if time.monotonic() >= deadline:
            raise BackendFailure("Backend não ficou saudável dentro do prazo.")
        stop.wait(0.1)
    return False


@contextmanager
def session_control(directory):
    if directory is None:
        yield None
        return
    path = directory / "control.sock"
    path.unlink(missing_ok=True)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as control:
            control.bind(str(path))
            control.setblocking(False)
            yield control
    finally:
        path.unlink(missing_ok=True)


def session_command(control, directory, binary, recoveries):
    if control is None:
        return False
    try:
        packet, peer = control.recvfrom(64)
    except BlockingIOError:
        return False
    # Replies only go to a socket in the private session directory. Other
    # local paths, abstract sockets and arbitrary commands are rejected.
    if not isinstance(peer, str) or not peer or Path(peer).parent != directory or not Path(peer).name.startswith("reply-"):
        return False
    from foundation_entries import autostart_path, autostart_state, desktop_entry, update
    response = {"ok": False}
    restart = False
    try:
        if packet in (b"autostart-on", b"autostart-off") and binary is not None:
            update(autostart_path(), desktop_entry(binary) if packet == b"autostart-on" else None)
        elif packet not in (b"status", b"restart"):
            raise ValueError("Unknown action")
        response = {"ok": True, "managed": True, "autostart": autostart_state(),
                    "can_configure": binary is not None, "recoveries": recoveries}
        restart = packet == b"restart"
    except (OSError, UnicodeError, ValueError):
        pass
    try:
        control.sendto(json.dumps(response).encode("ascii"), peer)
    except OSError:
        pass
    return restart


def supervise(backend_command, desktop_command, *, token_path, stop, port=PORT, ready_timeout=30, session_dir=None, binary=None):
    if stop.is_set():
        return 0
    desktop = backend = None
    # Keep ownership of the port across every health check and recovery. A
    # different listener cannot intercept the bearer probe if our backend dies.
    with reserve_port(port) as listener, session_control(session_dir) as control:
        bound_port = listener.getsockname()[1]
        attempts = 0
        try:
            while not stop.is_set():
                if desktop is not None and desktop.poll() is not None:
                    return int(desktop.returncode != 0)
                backend = start_backend(backend_command, listener)
                try:
                    ready = wait_ready(backend, bound_port, token_path, stop, ready_timeout, desktop)
                    if not ready:
                        return int(desktop is not None and desktop.poll() not in (None, 0))
                    if desktop is None:
                        desktop_env = dict(os.environ)
                        if session_dir:
                            (session_dir / "focus.sock").unlink(missing_ok=True)
                            desktop_env["NEXUS_FOUNDATION_SESSION_DIR"] = str(session_dir)
                        desktop = subprocess.Popen(desktop_command, cwd=DESKTOP, start_new_session=True, env=desktop_env)
                    missed = 0
                    next_probe = time.monotonic() + 10
                    manual = False
                    while not stop.wait(0.1):
                        if desktop.poll() is not None:
                            return int(desktop.returncode != 0)
                        if session_command(control, session_dir, binary, attempts):
                            manual = True
                            break
                        if backend.poll() is not None:
                            raise BackendFailure("Backend encerrou durante a sessão.")
                        if time.monotonic() >= next_probe:
                            missed = 0 if healthy(bound_port, token_path) else missed + 1
                            next_probe = time.monotonic() + 10
                            if missed >= 3:
                                raise BackendFailure("Três verificações consecutivas de saúde falharam.")
                    if not manual or stop.is_set():
                        return 0
                    stop_group(desktop)
                    desktop = None
                    attempts = 0
                except BackendFailure as error:
                    if desktop is None or attempts >= 2:
                        raise
                    attempts += 1
                    print(f"NEXUS: {error} Recuperação do backend {attempts}/2.", file=sys.stderr)
                stop_group(backend)
                backend = None
                if attempts and stop.wait(2 ** (attempts - 1)):
                    return 0
            return 0
        finally:
            try:
                stop_group(desktop)
            finally:
                stop_group(backend)


def launch_menu(directory, binary):
    if request_focus(directory):
        return 0
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise RuntimeError("O atalho requer uma sessão gráfica Linux.")
    # When no user manager is available the same launcher supervises directly.
    systemctl = shutil.which("systemctl")
    systemd_run = shutil.which("systemd-run")
    command = [sys.executable, str(Path(__file__).resolve()), "--binary", str(binary)]
    if not systemctl or not systemd_run or subprocess.run(
        [systemctl, "--user", "show", "--property=Version"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4,
    ).returncode:
        return subprocess.call(command)

    unit = "nexus-foundation-session.service"
    options = ["--user", "--collect", "--quiet", "--service-type=exec", "--unit=" + unit,
               "--property=PartOf=graphical-session.target", "--property=KillMode=mixed",
               "--property=TimeoutStopSec=30s", "--property=Restart=no"]
    # Keep the selected graphical session and local user configuration scoped
    # to this unit rather than changing the service manager's environment.
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS", "PATH",
                 "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR", "XDG_SESSION_TYPE", "NEXUS_WEBKIT_SOFTWARE",
                 "NEXUS_WHISPER_MODEL", "NEXUS_LLAMA_CPP_REVIEWED_REVISION", "NEXUS_LOCALAI_REVIEWED_REVISION"):
        if name in os.environ:
            options.append("--setenv=" + name)
    result = subprocess.run([systemd_run, *options, "--", *command], timeout=12)
    if result.returncode:
        state = subprocess.run([systemctl, "--user", "show", unit, "--property=ActiveState", "--value"],
                               capture_output=True, text=True, timeout=4)
        if state.stdout.strip() in {"active", "activating"}:
            request_focus(directory)
            return 0
    return result.returncode


def lifecycle_diagnostics(binary):
    from foundation_entries import autostart_state

    def executable(path):
        return path.is_file() and os.access(path, os.X_OK)

    service = {}
    systemctl = shutil.which("systemctl")
    if systemctl:
        # Query only enumerated service states. Avoid environment, command
        # lines and journal messages, which can contain user data.
        fields = ("LoadState", "ActiveState", "SubState", "Result")
        try:
            result = subprocess.run(
                [systemctl, "--user", "show", "nexus-foundation-session.service",
                 "--property=" + ",".join(fields)],
                capture_output=True, text=True, timeout=3, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
        else:
            for row in result.stdout.splitlines():
                key, sep, value = row.partition("=")
                if sep and key in fields and len(value) <= 40 and value.isascii() and value.replace("-", "").isalnum():
                    service[key] = value
    try:
        autostart = autostart_state()
    except (OSError, ValueError):
        autostart = "unknown"
    return {
        "backend_python_executable": executable(BACKEND / ".venv/bin/python"),
        "desktop_executable": executable(binary),
        "graphical_display_present": bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")),
        "autostart": autostart,
        "systemd_user_unit": service or None,
    }


def main():
    parser = argparse.ArgumentParser(description="Iniciar e encerrar o NEXUS Foundation como um aplicativo.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dev", action="store_true", help="Usar Tauri dev (dependências já instaladas).")
    mode.add_argument("--binary", type=Path, help="Caminho de um executável Tauri já compilado.")
    parser.add_argument("--menu", action="store_true", help="Iniciar na sessão gráfica com supervisão systemd de usuário quando disponível.")
    parser.add_argument("--diagnose", action="store_true", help="Mostrar diagnóstico local em JSON sem iniciar a sessão.")
    args = parser.parse_args()
    if args.menu and args.dev:
        parser.error("O atalho gráfico usa o binário compilado.")
    if sys.platform != "linux":
        parser.error("Este launcher é exclusivo para Linux.")
    binary = (args.binary or DESKTOP / "src-tauri/target/release/nexus-desktop").resolve()
    if args.diagnose:
        print(json.dumps(lifecycle_diagnostics(binary), indent=2))
        return 0
    python = BACKEND / ".venv/bin/python"
    if not python.is_file() or not os.access(python, os.X_OK):
        parser.error("Backend não instalado: execute uv sync --locked em apps/backend.")
    if not args.dev and (not binary.is_file() or not os.access(binary, os.X_OK)):
        parser.error("Desktop não compilado: execute npm run tauri -- build --no-bundle em apps/desktop.")
    desktop = ["npm", "run", "tauri", "--", "dev"] if args.dev else [str(binary)]
    token_path = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nexus/foundation/api-token"
    stop = threading.Event()
    old = {sig: signal.signal(sig, lambda *_: stop.set()) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        directory = session_directory()
        if args.menu:
            return launch_menu(directory, binary)
        with own_session(directory) as owner:
            if not owner:
                if not request_focus(directory):
                    print("A sessão NEXUS já está iniciando ou encerrando.", file=sys.stderr)
                return 0
            return supervise([str(python), "-m", "uvicorn", "nexus.main:app"], desktop,
                             token_path=token_path, stop=stop, session_dir=directory, binary=None if args.dev else binary)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"NEXUS: {error}", file=sys.stderr)
        return 1
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    sys.exit(main())
