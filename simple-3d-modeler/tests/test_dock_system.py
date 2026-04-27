"""Tests for the dock system."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMainWindow

from Panels.dock_system import DockManager, DockPanel, make_placeholder


def test_make_placeholder(qapp):
    widget = make_placeholder("Test Label")
    assert widget is not None


def test_add_panel(qapp):
    window = QMainWindow()
    manager = DockManager(window)
    widget = make_placeholder("Test")
    panel = manager.add_panel("Test Panel", widget)
    assert isinstance(panel, DockPanel)
    assert "Test Panel" in manager.panels


def test_tab_panels(qapp):
    window = QMainWindow()
    manager = DockManager(window)
    manager.add_panel("A", make_placeholder("A"))
    manager.add_panel("B", make_placeholder("B"))
    manager.tab_panels("A", "B")
    assert manager.get_panel("A") is not None
    assert manager.get_panel("B") is not None


def test_split_panels(qapp):
    window = QMainWindow()
    manager = DockManager(window)
    manager.add_panel("A", make_placeholder("A"))
    manager.add_panel("B", make_placeholder("B"))
    manager.split_panels("A", "B", Qt.Orientation.Horizontal)
    assert manager.get_panel("A") is not None
    assert manager.get_panel("B") is not None
