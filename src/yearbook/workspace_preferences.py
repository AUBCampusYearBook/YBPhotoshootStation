"""Keep temporary demonstrations out of the persistent event selection."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3


def is_demo_workspace(root):
    database = Path(root).resolve() / "station.sqlite3"
    if not database.is_file():
        return False
    try:
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
            return any(json.loads(value) is True for (value,) in connection.execute(
                "SELECT value FROM settings WHERE key IN ('is_demo','is_camera_demo')"
            ))
    except (sqlite3.Error, ValueError, OSError):
        # Let the normal workspace-opening error explain a damaged database.
        return False


def event_workspace(settings, default, *, exclude=None):
    excluded = Path(exclude).resolve() if exclude else None
    for key in ("last_event_workspace", "camera_demo_return_workspace", "workspace"):
        value = settings.value(key, "")
        if not isinstance(value, str) or not value.strip():
            continue
        candidate = Path(value).resolve()
        if candidate != excluded and (candidate / "station.sqlite3").is_file() and not is_demo_workspace(candidate):
            return candidate
    candidate = Path(default).resolve()
    # Preserve legacy demo folders, even if someone used the default event path.
    while candidate == excluded or is_demo_workspace(candidate):
        candidate = candidate.with_name(candidate.name + "-event")
    return candidate


def startup_workspace(settings, default):
    value = settings.value("workspace", str(default))
    selected = Path(value).resolve() if isinstance(value, str) and value.strip() else Path(default).resolve()
    return event_workspace(settings, default, exclude=selected) if is_demo_workspace(selected) else selected


def remember_event_workspace(settings, root):
    root = Path(root).resolve()
    if not is_demo_workspace(root):
        settings.setValue("workspace", str(root))
        settings.setValue("last_event_workspace", str(root))
        settings.sync()
