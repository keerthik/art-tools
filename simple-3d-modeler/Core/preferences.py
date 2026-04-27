"""Blunder preferences manager.

Loads and provides access to user preferences from ``preferences.json``.
Other systems read values through ``PreferenceManager.get()``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


DEFAULTS = {
    "zoom_speed": 1.0,
    "pan_speed": 1.0,
    "rotate_speed": 1.0,
    "default_camera": {
        "position": [0.0, 0.0, 0.0],
        "rotation": [45.0, 30.0, 0.0],
        "distance": 5.0,
    },
}


class PreferenceManager:
    """Loads, caches, and provides typed access to user preferences."""

    def __init__(self, config_path: str | Path | None = None):
        if config_path is None:
            config_path = Path(__file__).resolve().parent.parent / "assets" / "config" / "preferences.json"
        self._path = Path(config_path)
        self._data: dict = {}
        self._load()

    @property
    def path(self) -> Path:
        return self._path

    # --- Persistence ---

    def _load(self):
        if self._path.exists():
            try:
                with open(self._path, "r") as f:
                    self._data = json.load(f)
            except (json.JSONDecodeError, OSError):
                self._data = {}
        else:
            self._data = dict(DEFAULTS)
            self._save()

    def _save(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w") as f:
            json.dump(self._data, f, indent=4)

    def reload(self):
        """Reload preferences from disk."""
        self._load()

    # --- Access ---

    def get(self, key: str, default=None):
        """Return a preference value, falling back to DEFAULTS then *default*."""
        return self._data.get(key, DEFAULTS.get(key, default))

    @property
    def zoom_speed(self) -> float:
        return float(self.get("zoom_speed", 1.0))

    @property
    def pan_speed(self) -> float:
        return float(self.get("pan_speed", 1.0))

    @property
    def rotate_speed(self) -> float:
        return float(self.get("rotate_speed", 1.0))

    @property
    def default_camera(self) -> dict:
        """Return default camera config with position, rotation (yaw, pitch, roll), distance."""
        return self.get("default_camera", DEFAULTS["default_camera"])

    # --- Config editing ---

    def open_in_editor(self):
        """Open the preferences JSON file in the system default editor."""
        path = str(self._path)
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
