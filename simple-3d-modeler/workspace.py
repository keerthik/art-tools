"""Workspace persistence for the Simple 3D Modeler.

Saves and restores:
- Last opened file (reopened on launch if it still exists)
- Last browsed folder for the Open dialog
- Window geometry and dock/toolbar layout

State is stored as ``.3dworkspace.json`` in the OS-appropriate application
support directory under the package name **blunder**.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from base64 import b64decode, b64encode
from pathlib import Path

from PySide6.QtCore import QByteArray
from PySide6.QtWidgets import QMainWindow


APP_NAME = "blunder"


def _app_support_dir() -> Path:
    """Return the OS-appropriate application support directory."""
    if sys.platform == "win32":
        base = Path.home() / "AppData" / "Roaming"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        # XDG_DATA_HOME or ~/.local/share
        import os
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / APP_NAME


class Workspace:
    """Persists and restores application workspace state."""

    FILENAME = ".3dworkspace.json"

    def __init__(self, directory: Path | None = None):
        self._dir = directory or _app_support_dir()
        self._path = self._dir / self.FILENAME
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
            self._data = {}

    def save(self):
        self._dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w") as f:
            json.dump(self._data, f, indent=4)

    # --- Path helpers ---

    @staticmethod
    def _to_posix(filepath: str | None) -> str | None:
        """Convert a file path to POSIX (forward-slash) format for storage."""
        if filepath is None:
            return None
        return Path(filepath).as_posix()

    @staticmethod
    def _to_native(filepath: str | None) -> str | None:
        """Convert a stored POSIX path back to the native OS format."""
        if filepath is None:
            return None
        return str(Path(filepath))

    # --- Last opened file ---

    @property
    def last_file(self) -> str | None:
        stored = self._data.get("last_file")
        native = self._to_native(stored)
        if native and Path(native).exists():
            return native
        return None

    @last_file.setter
    def last_file(self, filepath: str | None):
        self._data["last_file"] = self._to_posix(filepath)

    # --- Last opened project ---

    @property
    def last_project(self) -> str | None:
        stored = self._data.get("last_project")
        native = self._to_native(stored)
        if native and Path(native).exists():
            return native
        return None

    @last_project.setter
    def last_project(self, filepath: str | None):
        self._data["last_project"] = self._to_posix(filepath)

    # --- Last browsed folder ---

    @property
    def last_folder(self) -> str | None:
        stored = self._data.get("last_folder")
        native = self._to_native(stored)
        if native and Path(native).is_dir():
            return native
        return None

    @last_folder.setter
    def last_folder(self, folder: str | None):
        self._data["last_folder"] = self._to_posix(folder)

    # --- View flags ---

    @property
    def lit(self) -> bool:
        return self._data.get("lit", False)

    @lit.setter
    def lit(self, value: bool):
        self._data["lit"] = value

    # --- Window layout (geometry + dock state) ---

    def save_layout(self, window: QMainWindow):
        """Capture window geometry and dock/toolbar arrangement."""
        self._data["geometry"] = b64encode(bytes(window.saveGeometry())).decode("ascii")
        self._data["window_state"] = b64encode(bytes(window.saveState())).decode("ascii")

    def restore_layout(self, window: QMainWindow) -> bool:
        """Restore window geometry and dock/toolbar arrangement.

        Returns True if layout was restored, False if no saved state.
        """
        geo = self._data.get("geometry")
        state = self._data.get("window_state")
        restored = False
        if geo:
            window.restoreGeometry(QByteArray.fromBase64(geo.encode("ascii")))
            restored = True
        if state:
            window.restoreState(QByteArray.fromBase64(state.encode("ascii")))
            restored = True
        return restored

    # --- Config editing ---

    def open_in_editor(self):
        """Open the workspace JSON file in the system default editor."""
        path = str(self._path)
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
