#!/usr/bin/env python3
"""Manage the NEXUS Foundation menu entry."""
import argparse
import os
from pathlib import Path
import sys

from foundation_entries import ENTRY, ROOT, autostart_path, desktop_entry, update, user_root


def main():
    parser = argparse.ArgumentParser(description="Gerenciar o atalho local do NEXUS Foundation no Linux.")
    parser.add_argument("action", choices=["install", "uninstall", "enable-autostart", "disable-autostart"])
    parser.add_argument("--binary", type=Path, help="Executável Tauri compilado.")
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("O atalho requer Linux.")
    menu = user_root("XDG_DATA_HOME", ".local/share") / "applications" / ENTRY
    autostart = autostart_path()
    if args.action == "uninstall":
        update(autostart, None)
        update(menu, None)
        return
    if args.action == "disable-autostart":
        update(autostart, None)
        return
    binary = (args.binary or ROOT / "apps/desktop/src-tauri/target/release/nexus-desktop").resolve()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        parser.error("Compile o desktop ou informe o caminho com --binary.")
    entry = desktop_entry(binary)
    target = menu if args.action == "install" else autostart
    update(target, entry)
    print(f"Entrada instalada em {target}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(f"NEXUS: {error}")
