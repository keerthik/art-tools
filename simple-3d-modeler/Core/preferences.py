"""Blunder preferences manager.

Loads user preferences with a two-tier scheme:

- ``assets/defaults/preferences.json`` ships with the build and is the
  canonical source of truth for every preference key.
- ``assets/config/preferences.json`` is the user override file. Any
  key present here wins over the same key in defaults; missing keys
  fall through to the defaults file.

Other systems read values through ``PreferenceManager.get()``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"


class PreferenceManager:
    """Loads, caches, and provides typed access to user preferences."""

    def __init__(
        self,
        config_path: str | Path | None = None,
        defaults_path: str | Path | None = None,
    ):
        if config_path is None:
            config_path = _ASSETS_DIR / "config" / "preferences.json"
        if defaults_path is None:
            defaults_path = _ASSETS_DIR / "defaults" / "preferences.json"
        self._path = Path(config_path)
        self._defaults_path = Path(defaults_path)
        self._defaults: dict = {}
        self._data: dict = {}
        self._load()

    @property
    def path(self) -> Path:
        return self._path

    @property
    def defaults_path(self) -> Path:
        return self._defaults_path

    # --- Persistence ---

    def _load(self):
        self._defaults = self._read_json(self._defaults_path)
        self._data = self._read_json(self._path)

    @staticmethod
    def _read_json(path: Path) -> dict:
        if not path.exists():
            return {}
        try:
            with open(path, "r") as f:
                value = json.load(f)
            return value if isinstance(value, dict) else {}
        except (json.JSONDecodeError, OSError):
            return {}

    def reload(self):
        """Reload preferences from disk."""
        self._load()

    # --- Access ---

    def get(self, key: str, default=None):
        """Return a preference value: user config > defaults file > *default*."""
        if key in self._data:
            return self._data[key]
        if key in self._defaults:
            return self._defaults[key]
        return default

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
        return self.get("default_camera", {
            "position": [0.0, 0.0, 0.0],
            "rotation": [45.0, 30.0, 0.0],
            "distance": 5.0,
        })

    # --- Config editing ---

    def open_in_editor(self):
        """Open the user preferences JSON file in the system default editor.

        Creates an empty ``{}`` file first if missing so the editor has
        something to open.
        """
        if not self._path.exists():
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._path, "w") as f:
                json.dump({}, f, indent=4)
        path = str(self._path)
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
