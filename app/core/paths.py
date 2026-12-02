"""Path helpers that work both in development and inside a PyInstaller bundle."""

from __future__ import annotations

import os
import sys


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> str:
    """Directory that holds bundled resources (``app/vendor/...``)."""
    if is_frozen():
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    # app/core/paths.py -> app/core -> app -> project root
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def vendor_dir() -> str:
    return os.path.join(resource_root(), "app", "vendor")


def jpegtran_path() -> str | None:
    candidate = os.path.join(vendor_dir(), "jpegtran", "jpegtran.exe")
    return candidate if os.path.isfile(candidate) else None


def app_dir() -> str:
    """Folder that owns the app (next to the exe when frozen)."""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return resource_root()


def settings_dir() -> str:
    """Per-user config location (kept off the system drive by choice)."""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "MovieTrim")
    os.makedirs(path, exist_ok=True)
    return path
