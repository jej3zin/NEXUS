"""Packaged G6 graphics environment; no display, model or service starts."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "endurance_pilot_graphics", Path(__file__).with_name("endurance_pilot.py"))
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


def test_packaged_desktop_graphics_does_not_mutate_model_environment():
    base = {"PATH": "/usr/bin", "DISPLAY": ":99", "XAUTHORITY": "/work/auth",
            "OLLAMA_HOST": "127.0.0.1:11434", "OLLAMA_MODELS": "/models"}
    original = dict(base)
    desktop = pilot.launcher_environment(base, packaged=True)
    assert base == original
    assert desktop == {**original, "GDK_BACKEND": "x11",
                       "__EGL_VENDOR_LIBRARY_FILENAMES": "/usr/share/glvnd/egl_vendor.d/50_mesa.json",
                       "__GLX_VENDOR_LIBRARY_NAME": "mesa",
                       "LIBGL_ALWAYS_SOFTWARE": "1", "GALLIUM_DRIVER": "llvmpipe",
                       "LP_NUM_THREADS": "2"}


def test_checkout_graphics_environment_unchanged():
    base = {"PATH": "/usr/bin", "DISPLAY": ":99"}
    desktop = pilot.launcher_environment(base, packaged=False)
    assert desktop == base
    assert desktop is not base


def test_packaged_graphics_values_are_fixed():
    base = {"GDK_BACKEND": "other", "GALLIUM_DRIVER": "other", "LP_NUM_THREADS": "99"}
    desktop = pilot.launcher_environment(base, packaged=True)
    assert desktop["GDK_BACKEND"] == "x11"
    assert desktop["GALLIUM_DRIVER"] == "llvmpipe"
    assert desktop["LP_NUM_THREADS"] == "2"
    assert base["GALLIUM_DRIVER"] == "other"
