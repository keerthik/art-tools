"""VS Code-style keybinding system.

Keybindings are stored in JSON files as an array of binding objects:

    [
        { "key": "ctrl+o",       "command": "file.open" },
        { "key": "mouse.left",   "command": "viewport.orbit" },
        { "key": "shift+mouse.left", "command": "viewport.pan" }
    ]

Two files are loaded:

- ``assets/defaults/keybindings.json`` ships with the build and is the
  canonical source of truth.
- ``assets/config/keybindings.json`` is the user override file. Each
  entry whose ``key`` matches a default replaces that default; entries
  whose ``key`` is unknown are added on top.

Multiple bindings may map to the same command (alternative combos).
A "when" field is reserved for future context-based conditions.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence


_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"


# --- Key / modifier parsing ---

_MODIFIER_MAP = {
    "ctrl": Qt.KeyboardModifier.ControlModifier,
    "shift": Qt.KeyboardModifier.ShiftModifier,
    "alt": Qt.KeyboardModifier.AltModifier,
    "meta": Qt.KeyboardModifier.MetaModifier,
}

_MOUSE_BUTTON_MAP = {
    "mouse.left": Qt.MouseButton.LeftButton,
    "mouse.right": Qt.MouseButton.RightButton,
    "mouse.middle": Qt.MouseButton.MiddleButton,
}

_QT_KEY_MAP: dict[str, Qt.Key] = {}


def _build_qt_key_map():
    """Lazily build a lowercase name -> Qt.Key lookup."""
    if _QT_KEY_MAP:
        return
    for attr in dir(Qt.Key):
        if attr.startswith("Key_"):
            name = attr[4:].lower()
            _QT_KEY_MAP[name] = getattr(Qt.Key, attr)


_SCROLL_TOKEN = "mouse.scroll"


@dataclass
class ParsedBinding:
    """A single parsed keybinding entry."""
    command: str
    modifiers: Qt.KeyboardModifier
    key: Qt.Key | None = None
    mouse_button: Qt.MouseButton | None = None
    is_scroll: bool = False
    scale: list[str] = field(default_factory=list)

    @property
    def is_mouse(self) -> bool:
        return self.mouse_button is not None

    @property
    def uses_mouse_x(self) -> bool:
        return "mouse.x" in self.scale

    @property
    def uses_mouse_y(self) -> bool:
        return "mouse.y" in self.scale

    @property
    def uses_scroll_x(self) -> bool:
        return "mouse.scroll_x" in self.scale

    @property
    def uses_scroll_y(self) -> bool:
        return "mouse.scroll_y" in self.scale


def parse_key_string(key_str: str) -> tuple[Qt.KeyboardModifier, Qt.Key | None, Qt.MouseButton | None, bool]:
    """Parse a VS Code-style key string into Qt modifiers + key/button + scroll flag.

    Examples: "ctrl+o", "shift+mouse.left", "mouse.scroll", "ctrl+shift+s"
    Returns: (modifiers, key, mouse_button, is_scroll)
    """
    _build_qt_key_map()
    parts = [p.strip().lower() for p in key_str.split("+")]
    modifiers = Qt.KeyboardModifier(0)
    key = None
    mouse_button = None
    is_scroll = False

    for part in parts:
        if part in _MODIFIER_MAP:
            modifiers |= _MODIFIER_MAP[part]
        elif part == _SCROLL_TOKEN:
            is_scroll = True
        elif part in _MOUSE_BUTTON_MAP:
            mouse_button = _MOUSE_BUTTON_MAP[part]
        elif part.startswith("mouse."):
            if part in _MOUSE_BUTTON_MAP:
                mouse_button = _MOUSE_BUTTON_MAP[part]
        else:
            key = _QT_KEY_MAP.get(part)

    return modifiers, key, mouse_button, is_scroll


# --- InputManager ---

class InputManager:
    """Manages keybindings loaded from a JSON config file."""

    def __init__(
        self,
        config_path: str | Path | None = None,
        defaults_path: str | Path | None = None,
    ):
        if config_path is None:
            config_path = _ASSETS_DIR / "config" / "keybindings.json"
        if defaults_path is None:
            defaults_path = _ASSETS_DIR / "defaults" / "keybindings.json"
        self._config_path = Path(config_path)
        self._defaults_path = Path(defaults_path)
        self._bindings: list[ParsedBinding] = []
        self._raw: list[dict] = []
        self._callbacks: dict[str, list[callable]] = {}
        self._load()

    @property
    def config_path(self) -> Path:
        return self._config_path

    @property
    def defaults_path(self) -> Path:
        return self._defaults_path

    # --- Loading ---

    def _load(self):
        defaults = self._read_json_list(self._defaults_path)
        overrides = self._read_json_list(self._config_path)
        self._raw = self._merge_bindings(defaults, overrides)

        self._bindings.clear()
        for entry in self._raw:
            key_str = entry.get("key", "")
            command = entry.get("command", "")
            if not key_str or not command:
                continue
            mods, key, btn, scroll = parse_key_string(key_str)
            scale = entry.get("scale", [])
            if isinstance(scale, str):
                scale = [scale]
            self._bindings.append(ParsedBinding(
                command=command,
                modifiers=mods,
                key=key,
                mouse_button=btn,
                is_scroll=scroll,
                scale=scale,
            ))

    @staticmethod
    def _read_json_list(path: Path) -> list[dict]:
        if not path.exists():
            return []
        try:
            with open(path, "r") as f:
                value = json.load(f)
            return value if isinstance(value, list) else []
        except (json.JSONDecodeError, OSError):
            return []

    @staticmethod
    def _merge_bindings(defaults: list[dict], overrides: list[dict]) -> list[dict]:
        """Per-key merge: a user-config entry whose ``key`` matches a default
        replaces that default; entries with new keys are appended."""
        override_keys = {o.get("key") for o in overrides if o.get("key")}
        merged = [d for d in defaults if d.get("key") not in override_keys]
        merged.extend(overrides)
        return merged

    def reload(self):
        """Reload bindings from disk."""
        self._load()

    # --- Callback registration ---

    def register(self, command: str, callback: callable):
        """Register a callback for a command string."""
        self._callbacks.setdefault(command, []).append(callback)

    # --- Input matching ---

    def command_for_key(self, key: Qt.Key, modifiers: Qt.KeyboardModifier) -> str | None:
        """Return the command string for a keyboard key press, or None."""
        for b in self._bindings:
            if not b.is_mouse and not b.is_scroll and b.key == key and b.modifiers == modifiers:
                return b.command
        return None

    def binding_for_scroll(self, modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier(0)) -> ParsedBinding | None:
        """Return the ParsedBinding for a scroll wheel event, or None."""
        for b in self._bindings:
            if b.is_scroll and b.modifiers == modifiers:
                return b
        if modifiers != Qt.KeyboardModifier(0):
            for b in self._bindings:
                if b.is_scroll and b.modifiers == Qt.KeyboardModifier(0):
                    return b
        return None

    def command_for_mouse(self, button: Qt.MouseButton, modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier(0)) -> str | None:
        """Return the command string for a mouse button, or None."""
        binding = self.binding_for_mouse(button, modifiers)
        return binding.command if binding else None

    def binding_for_mouse(self, button: Qt.MouseButton, modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier(0)) -> ParsedBinding | None:
        """Return the full ParsedBinding for a mouse button, or None."""
        # Try modifier-specific bindings first, then plain button
        for b in self._bindings:
            if b.is_mouse and b.mouse_button == button and b.modifiers == modifiers:
                return b
        if modifiers != Qt.KeyboardModifier(0):
            for b in self._bindings:
                if b.is_mouse and b.mouse_button == button and b.modifiers == Qt.KeyboardModifier(0):
                    return b
        return None

    def fire(self, command: str):
        """Invoke all callbacks registered for a command."""
        for cb in self._callbacks.get(command, []):
            cb()

    def try_key(self, key: Qt.Key, modifiers: Qt.KeyboardModifier) -> bool:
        """Match a key event and fire callbacks. Returns True if handled."""
        cmd = self.command_for_key(key, modifiers)
        if cmd:
            self.fire(cmd)
            return True
        return False

    # --- Config editing ---

    def open_config_in_editor(self):
        """Open the user keybindings JSON file in the system default editor.

        Always targets ``assets/config/keybindings.json`` (the user
        override file), never the defaults file. Creates an empty
        ``[]`` file first if missing so the editor has something to
        open.
        """
        if not self._config_path.exists():
            self._config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._config_path, "w") as f:
                json.dump([], f, indent=4)
        path = str(self._config_path)
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])

    # --- Introspection ---

    def bindings_for_command(self, command: str) -> list[str]:
        """Return all key strings bound to a command."""
        return [
            entry["key"] for entry in self._raw
            if entry.get("command") == command
        ]

    def all_commands(self) -> list[str]:
        """Return a sorted list of all bound command strings."""
        return sorted({b.command for b in self._bindings})
