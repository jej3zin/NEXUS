#!/usr/bin/env python3
"""Manage the Foundation desktop entry for the current user."""

import fcntl
import os
from pathlib import Path
import stat
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENTRY = "com.nexus.foundation.desktop"
MARKER = "X-Nexus-Foundation-Managed=true"


def exec_argument(value):
    # Desktop Entry Specification applies value escapes before Exec quoting.
    if any(ord(c) < 32 or c == "\x7f" for c in value):
        raise ValueError("Caminho contém caracteres de controle.")
    quoted = "".join("\\" + c if c in '\\"$`' else "%%" if c == "%" else c for c in value)
    return '"' + quoted.replace("\\", "\\\\") + '"'


def user_root(variable, default):
    root = Path(os.environ.get(variable) or Path.home() / default)
    if not root.is_absolute():
        raise ValueError(f"{variable} precisa ser absoluto.")
    return root


def entry_state(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return "off"
    except OSError:
        return "foreign"
    try:
        meta = os.fstat(fd)
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
                or meta.st_nlink != 1 or meta.st_size > 16384):
            return "foreign"
        with os.fdopen(fd, "rb", closefd=False) as handle:
            raw = handle.read(16385)
        if len(raw) > 16384 or MARKER not in raw.decode("utf-8").splitlines():
            return "foreign"
        return "on"
    except (OSError, UnicodeError):
        return "foreign"
    finally:
        os.close(fd)


def update(path, content):
    if content is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
    try:
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    except FileNotFoundError:
        if content is None:
            return
        raise
    try:
        # The installer and the running launcher may both change this entry.
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = entry_state(path)
        if state == "foreign":
            raise ValueError(f"Entrada existente não reconhecida: {path}")
        if content is None:
            if state == "on":
                path.unlink()
                os.fsync(directory)
            return
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            pending = Path(handle.name)
            try:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
                if state == "off":
                    os.link(pending, path)
                else:
                    os.replace(pending, path)
            finally:
                pending.unlink(missing_ok=True)
        os.fsync(directory)
    finally:
        os.close(directory)


def desktop_entry(binary):
    command = " ".join(exec_argument(s) for s in [
        sys.executable, str(ROOT / "scripts/launch-foundation.py"), "--menu", "--binary", str(binary),
    ])
    return "\n".join(("[Desktop Entry]", "Type=Application", "Name=NEXUS Foundation",
                       "Comment=Assistente local NEXUS", "Exec=" + command,
                       "Terminal=false", "Categories=Utility;", MARKER, ""))

def autostart_path():
    return user_root("XDG_CONFIG_HOME", ".config") / "autostart" / ENTRY


def autostart_state():
    return entry_state(autostart_path())
