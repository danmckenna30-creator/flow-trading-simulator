"""Make sure a visitor gets the newest logic after a push.

Streamlit re-reads the page files on every visit, but keeps imported folders in memory
until the server restarts. So after a push, new pages could run with old logic. This
forgets the old copy when any of its files has changed.
"""
import importlib
import sys
from pathlib import Path


def newest_change(folder: Path) -> int:
    return max(f.stat().st_mtime_ns for f in (*folder.glob("*.py"), *folder.glob("*/*.js")))


def refresh(package: str, folder: Path) -> bool:
    """Returns True if an old copy was dropped."""
    stamp, loaded = newest_change(folder), sys.modules.get(package)
    old = loaded is not None and getattr(loaded, "loaded_version", None) != stamp
    if old:
        for name in [n for n in sys.modules if n == package or n.startswith(package + ".")]:
            del sys.modules[name]
    importlib.import_module(package).loaded_version = stamp
    return old
