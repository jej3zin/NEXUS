#!/usr/bin/env python3
"""Manage the Foundation desktop entry for the current user."""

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


def update(path, content):
    try:
        meta = path.lstat()
    except FileNotFoundError:
        if content is None:
            return
    else:
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_size > 16384
                or MARKER not in path.read_text().splitlines()):
            raise ValueError(f"Entrada existente não reconhecida: {path}")
    if content is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        pending = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)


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
    path = autostart_path()
    try:
        meta = path.lstat()
    except FileNotFoundError:
        return "off"
    if stat.S_ISREG(meta.st_mode) and meta.st_uid == os.getuid() and meta.st_size <= 16384:
        if MARKER in path.read_text().splitlines():
            return "on"
    return "foreign"
