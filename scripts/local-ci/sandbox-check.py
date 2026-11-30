#!/usr/bin/env python3
"""Probe isolation and system toolchain without running candidate code."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SYSTEM_TOOLS = ("uv", "node", "npm", "cargo", "rustc", "python",
                "tauri-driver", "xvfb-run", "xauth", "WebKitWebDriver")


def write_guest_config(directory):
    """Create synthetic local name and user records, never copy host /etc."""
    directory.mkdir(mode=0o700)
    records = {
        "hosts": "127.0.0.1 localhost\n::1 localhost\n",
        "nsswitch.conf": "hosts: files\npasswd: files\ngroup: files\n",
        "passwd": f"nexus:x:{os.getuid()}:{os.getgid()}:Sandbox user:/home:/bin/bash\n",
        "group": f"nexus:x:{os.getgid()}:\n",
    }
    for name, content in records.items():
        with (directory / name).open("x") as stream:
            stream.write(content)
    fonts = directory / "fonts"
    fonts.mkdir(mode=0o700)
    (fonts / "fonts.conf").write_text(
        '<?xml version="1.0"?>\n'
        '<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n'
        '<fontconfig><dir>/usr/share/fonts</dir>'
        '<cachedir>/tmp/nexus-font-cache</cachedir></fontconfig>\n')
    return directory


def sandbox_prefix(bwrap, *, run_home=None, config_dir=None):
    return [
        bwrap, "--unshare-all", "--die-with-parent", "--new-session",
        "--clearenv", "--ro-bind", "/usr", "/usr",
        *(["--ro-bind", str(config_dir), "/etc"] if config_dir is not None else []),
        "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib", "/lib64", "--proc", "/proc",
        "--dev", "/dev", "--tmpfs", "/tmp",
        "--perms", "1777", "--dir", "/tmp/.X11-unix",
        "--dir", "/var/lib/xkb",
        # Xvfb must never initialize the host NVIDIA EGL vendor without GPU devices.
        "--setenv", "__EGL_VENDOR_LIBRARY_FILENAMES", "/usr/share/glvnd/egl_vendor.d/50_mesa.json",
        "--setenv", "__GLX_VENDOR_LIBRARY_NAME", "mesa",
        "--setenv", "LIBGL_ALWAYS_SOFTWARE", "1",
        "--setenv", "GALLIUM_DRIVER", "llvmpipe",
        "--setenv", "LP_NUM_THREADS", "2",
        "--setenv", "FONTCONFIG_FILE", "/etc/fonts/fonts.conf",
        *(["--dir", "/home"] if run_home is None else ["--bind", str(run_home), "/home"]),
        "--setenv", "PATH", "/home/.local/bin:/usr/bin", "--setenv", "HOME", "/home",
        "--setenv", "CARGO_NET_OFFLINE", "true",
        # Match the supervisor CPU quota and avoid exhausting its task budget.
        "--setenv", "CARGO_BUILD_JOBS", "2",
        "--setenv", "CARGO_PROFILE_RELEASE_CODEGEN_UNITS", "2",
        "--setenv", "CARGO_PROFILE_RELEASE_BUILD_OVERRIDE_CODEGEN_UNITS", "1",
        "--setenv", "RAYON_NUM_THREADS", "2",
        "--setenv", "UV_OFFLINE", "1", "--setenv", "npm_config_offline", "true",
        "--setenv", "UV_PYTHON", "3.12", "--setenv", "UV_PYTHON_DOWNLOADS", "never",
        "--setenv", "UV_LINK_MODE", "copy",
        "--setenv", "UV_CACHE_DIR", "/home/.cache/uv",
        "--setenv", "UV_PYTHON_INSTALL_DIR", "/home/.local/share/uv/python",
    ]


def run_probe(command):
    return subprocess.run(command, capture_output=True, text=True, timeout=20,
                          stdin=subprocess.DEVNULL)


def graphics_probe():
    """Test the guest X server and GTK before spending time on compilation."""
    bwrap = shutil.which("bwrap")
    if not bwrap or os.getuid() == 0:
        return {"ready": False, "reason": "graphics_sandbox_unavailable"}
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        config = write_guest_config(root / "etc")
        home = root / "home"
        home.mkdir(mode=0o700)
        command = sandbox_prefix(bwrap, run_home=home, config_dir=config) + [
            "--setenv", "GDK_BACKEND", "x11",
            "--", "xvfb-run", "-a", "-e", "/dev/stderr",
            "/usr/bin/python3", "-I", "-c",
            "import ctypes, pathlib, subprocess, stat; "
            "assert stat.S_IMODE(pathlib.Path('/tmp/.X11-unix').stat().st_mode)==0o1777; "
            "assert pathlib.Path('/usr/share/glvnd/egl_vendor.d/50_mesa.json').is_file(), 'Mesa EGL vendor missing'; "
            "font=subprocess.check_output(['fc-match','-f','%{file}'],text=True).strip(); "
            "assert font and pathlib.Path(font).is_file(), 'No usable font'; "
            "gtk=ctypes.CDLL('libgtk-3.so.0'); "
            "gtk.gtk_init_check.argtypes=[ctypes.c_void_p,ctypes.c_void_p]; "
            "gtk.gtk_init_check.restype=ctypes.c_int; "
            "assert gtk.gtk_init_check(None,None), 'GTK cannot open guest X display'; "
            "print('GRAPHICS_PROBE_OK')",
        ]
        try:
            result = run_probe(command)
        except (OSError, subprocess.SubprocessError) as exc:
            return {"ready": False, "reason": "graphics_probe_execution_failed",
                    "diagnostic": str(exc)[-2000:]}
        ready = result.returncode == 0 and "GRAPHICS_PROBE_OK" in result.stdout.splitlines()
        return {"ready": ready, "reason": "graphics_probe_passed" if ready else "graphics_probe_failed",
                "returncode": result.returncode, "diagnostic": result.stderr[-4000:]}


def probe(*, toolchain=False, run_home=None):
    bwrap = shutil.which("bwrap")
    if not bwrap:
        return {"ready": False, "reason": "bubblewrap_missing"}
    if os.getuid() == 0:
        return {"ready": False, "reason": "root_not_supported"}
    with tempfile.TemporaryDirectory() as directory:
        secret = Path(directory) / "host-only"
        secret.write_text("probe")
        config_dir = write_guest_config(Path(directory) / "etc")
        command = sandbox_prefix(bwrap, config_dir=config_dir) + [
            "/usr/bin/python3", "-I", "-c",
            "import os,sys,socket,ipaddress; assert not os.path.exists(sys.argv[1]); "
            "assert os.readlink('/proc/self/ns/net') != sys.argv[2]; "
            "assert not os.path.exists('/run/user'); "
            "assert not os.path.exists(sys.argv[3]); "
            "assert all(ipaddress.ip_address(row[4][0]).is_loopback "
            "for row in socket.getaddrinfo('localhost', 0)); "
            "assert not os.path.exists('/etc/resolv.conf')",
            str(secret), os.readlink("/proc/self/ns/net"), str(Path.home()),
        ]
        try:
            result = run_probe(command)
        except (OSError, subprocess.SubprocessError):
            return {"ready": False, "reason": "probe_execution_failed"}
        if result.returncode:
            return {"ready": False, "reason": "isolation_probe_failed",
                    "returncode": result.returncode, "diagnostic": result.stderr[-2000:]}
        if not toolchain:
            return {"ready": True, "reason": "probe_passed", "returncode": 0}
        command = sandbox_prefix(bwrap, run_home=run_home, config_dir=config_dir) + [
            "/usr/bin/python3", "-I", "-c",
            "import json,shutil,subprocess,sys; "
            "missing=[name for name in sys.argv[1:] if not shutil.which(name)]; "
            "uv=shutil.which('uv'); "
            "print(json.dumps({'missing':missing,'uv_path':uv, "
            "'uv_version':subprocess.check_output([uv,'--version'],text=True).strip() if uv else None}))",
            *SYSTEM_TOOLS,
        ]
        try:
            result = run_probe(command)
            if result.returncode:
                raise ValueError("Toolchain probe failed")
            data = json.loads(result.stdout)
            missing = data["missing"]
            if (not isinstance(missing, list)
                    or any(item not in SYSTEM_TOOLS for item in missing)):
                raise ValueError("Invalid toolchain probe output")
            if run_home is not None and data.get("uv_path") != "/home/.local/bin/uv":
                return {"ready": False, "reason": "seeded_uv_required",
                        "missing": missing, "uv_path": data.get("uv_path"),
                        "uv_version": data.get("uv_version"), "dependency_cache_verified": False}
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            return {"ready": False, "reason": "toolchain_probe_failed"}
        return {"ready": not missing,
                "reason": "system_tools_present" if not missing else "system_tools_missing",
                "missing": missing, "uv_path": data.get("uv_path"),
                "uv_version": data.get("uv_version"), "dependency_cache_verified": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--toolchain", action="store_true")
    parser.add_argument("--graphics", action="store_true")
    parser.add_argument("--bundle", type=Path)
    args = parser.parse_args()
    if args.graphics:
        if args.bundle is not None or args.toolchain:
            parser.error("--graphics is a standalone probe")
        result = graphics_probe()
    elif args.bundle is None:
        result = probe(toolchain=args.toolchain)
    else:
        if not args.toolchain:
            parser.error("--bundle requires --toolchain")
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "offline_bundle", Path(__file__).resolve().with_name("offline-bundle.py"))
        seed = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(seed)
        try:
            seed.private_directory(args.bundle.parent)
            with tempfile.TemporaryDirectory(prefix=".preflight-", dir=args.bundle.parent) as directory:
                run_home = Path(directory)
                manifest = seed.clone_seed(args.bundle, run_home)
                result = probe(toolchain=True, run_home=run_home)
                result["dependency_seed"] = manifest
        except (OSError, ValueError, RuntimeError) as exc:
            result = {"ready": False, "reason": "dependency_seed_invalid",
                      "error": type(exc).__name__, "detail": str(exc)[:500]}
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ready"] else 1)
