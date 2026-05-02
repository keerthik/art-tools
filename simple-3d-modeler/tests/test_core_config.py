"""Tests for Core config loading after the assets/config/ reorganization."""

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
