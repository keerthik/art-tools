"""Tests for Core config loading after the assets/config/ reorganization."""

import json
from pathlib import Path

from Core.input_manager import InputManager
from Core.preferences import PreferenceManager


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "assets" / "config"
DEFAULTS_DIR = PROJECT_ROOT / "assets" / "defaults"


def test_preferences_default_path_resolves_to_assets_config():
    pm = PreferenceManager()
    assert pm.path == CONFIG_DIR / "preferences.json"
    assert pm.path.exists()


def test_preferences_values_load():
    pm = PreferenceManager()
    assert isinstance(pm.zoom_speed, float)
    assert isinstance(pm.pan_speed, float)
    assert isinstance(pm.rotate_speed, float)
    cam = pm.default_camera
    assert "position" in cam
    assert "rotation" in cam
    assert "distance" in cam


def test_input_manager_default_path_resolves_to_assets_config():
    im = InputManager()
    assert im.config_path == CONFIG_DIR / "keybindings.json"
    assert im.config_path.exists()


def test_input_manager_loads_expected_commands():
    im = InputManager()
    commands = im.all_commands()
    assert "file.open" in commands
    assert "file.quit" in commands
    assert "viewport.orbit" in commands
    assert "viewport.zoom" in commands
    assert "viewport.reset" in commands


def test_input_manager_loads_project_commands():
    im = InputManager()
    commands = im.all_commands()
    for expected in (
        "project.new",
        "project.open",
        "project.save",
        "project.save_as",
        "project.undo",
        "project.redo",
    ):
        assert expected in commands


def test_key_names_json_present():
    assert (DEFAULTS_DIR / "key_names.json").exists()


def test_operations_json_present():
    assert (DEFAULTS_DIR / "operations.json").exists()


# --- Defaults / overrides split ---


def test_preferences_falls_back_to_defaults_when_user_config_empty(tmp_path):
    user = tmp_path / "preferences.json"
    user.write_text("{}")
    defaults = DEFAULTS_DIR / "preferences.json"
    pm = PreferenceManager(config_path=user, defaults_path=defaults)
    # Defaults file pins these — verify the defaults values bleed through.
    expected = json.loads(defaults.read_text())
    assert pm.zoom_speed == float(expected["zoom_speed"])
    assert pm.default_camera == expected["default_camera"]


def test_preferences_user_config_overrides_defaults(tmp_path):
    user = tmp_path / "preferences.json"
    user.write_text(json.dumps({"zoom_speed": 99.0}))
    defaults = DEFAULTS_DIR / "preferences.json"
    pm = PreferenceManager(config_path=user, defaults_path=defaults)
    assert pm.zoom_speed == 99.0
    # Unspecified keys still come from defaults.
    expected = json.loads(defaults.read_text())
    assert pm.pan_speed == float(expected["pan_speed"])


def test_preferences_missing_user_config_uses_defaults_only(tmp_path):
    user = tmp_path / "missing.json"  # does not exist
    defaults = DEFAULTS_DIR / "preferences.json"
    pm = PreferenceManager(config_path=user, defaults_path=defaults)
    expected = json.loads(defaults.read_text())
    assert pm.zoom_speed == float(expected["zoom_speed"])


def test_input_manager_falls_back_to_defaults_when_user_config_empty(tmp_path):
    user = tmp_path / "keybindings.json"
    user.write_text("[]")
    defaults = DEFAULTS_DIR / "keybindings.json"
    im = InputManager(config_path=user, defaults_path=defaults)
    commands = im.all_commands()
    assert "file.open" in commands
    assert "viewport.orbit" in commands
    assert "project.save" in commands


def test_input_manager_user_override_replaces_default_for_same_key(tmp_path):
    user = tmp_path / "keybindings.json"
    user.write_text(json.dumps([{"key": "r", "command": "custom.reset"}]))
    defaults = DEFAULTS_DIR / "keybindings.json"
    im = InputManager(config_path=user, defaults_path=defaults)
    # Default is r -> viewport.reset; override should win.
    assert im.bindings_for_command("viewport.reset") == []
    assert im.bindings_for_command("custom.reset") == ["r"]


def test_input_manager_user_override_adds_new_binding(tmp_path):
    user = tmp_path / "keybindings.json"
    user.write_text(json.dumps([{"key": "j", "command": "file.open"}]))
    defaults = DEFAULTS_DIR / "keybindings.json"
    im = InputManager(config_path=user, defaults_path=defaults)
    # Both the default ctrl+o and the new j map to file.open.
    keys = im.bindings_for_command("file.open")
    assert "ctrl+o" in keys
    assert "j" in keys


def test_open_in_editor_targets_user_config_not_defaults(tmp_path, monkeypatch):
    """Edit Preferences / Keybindings must open the user config file
    so user edits don't end up mutating the shipped defaults."""
    opened: list[str] = []

    def fake_popen(args, *a, **k):
        opened.append(args[-1])
        class _P:  # noqa: D401
            pass
        return _P()

    monkeypatch.setattr("subprocess.Popen", fake_popen)

    user_pref = tmp_path / "preferences.json"
    pm = PreferenceManager(
        config_path=user_pref,
        defaults_path=DEFAULTS_DIR / "preferences.json",
    )
    pm.open_in_editor()
    assert opened[-1] == str(user_pref)
    assert user_pref.exists()  # auto-created when missing

    user_kb = tmp_path / "keybindings.json"
    im = InputManager(
        config_path=user_kb,
        defaults_path=DEFAULTS_DIR / "keybindings.json",
    )
    im.open_config_in_editor()
    assert opened[-1] == str(user_kb)
    assert user_kb.exists()
