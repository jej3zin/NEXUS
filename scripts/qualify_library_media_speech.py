#!/usr/bin/env python3
"""Read-only speech engine discovery. No native execution or model download."""
import importlib.util
import json
import shutil
import sys


def main():
    tools = {name: shutil.which(name) for name in
             ("whisper-cli", "whisper", "whisper-cpp", "espeak-ng", "espeak", "piper")}
    modules = {name: importlib.util.find_spec(name) is not None for name in
               ("whisper", "faster_whisper", "torch")}
    print(json.dumps({
        "python": sys.version.split()[0],
        "executables": tools,
        "python_modules_present": modules,
        "native_executed": False,
        "model_checked": False,
        "qualified": False,
    }, indent=2))


if __name__ == "__main__":
    main()
