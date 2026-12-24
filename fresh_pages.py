"""Make sure a visitor gets the newest page files after a push, even if the app is open elsewhere.

Streamlit remembers page files until nobody has the app open. So one forgotten tab can keep
every visitor on the old version. This clears that memory when a page file has changed.

The page someone opens is new straight away. A change to the menu shows from their next click.
"""
from pathlib import Path

from streamlit import runtime

_seen: dict[str, int] = {}


def _forget():
    try:
        runtime.get_instance()._script_cache.clear()
    except Exception:       # not running as an app, or Streamlit has moved it. Pages then update as before
        pass


def refresh(root: Path) -> bool:
    """Returns True if pages have changed since the last visit."""
    now = {str(f): f.stat().st_mtime_ns for f in [root / "dashboard.py", *sorted((root / "views").glob("*.py"))]}
    if now == _seen:
        return False
    changed = bool(_seen)
    _seen.clear()
    _seen.update(now)
    _forget()
    return changed
