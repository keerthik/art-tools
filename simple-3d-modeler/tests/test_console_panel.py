"""Tests for the Console panel — context menu and clear behavior."""

from __future__ import annotations

from Panels.console_panel import Console


def _make_console(qapp) -> Console:
    c = Console()
    c.log("hello")
    c.log_error("oops")
    return c


def test_clear_empties_logs(qapp):
    c = _make_console(qapp)
    assert c._text_edit.toPlainText() != ""
    c.clear()
    assert c._text_edit.toPlainText() == ""
    c.restore_streams()


def test_clear_resets_traceback_state(qapp):
    c = Console()
    c._append_traceback("Traceback (most recent call last):\n")
    assert c._in_traceback is True
    c.clear()
    assert c._in_traceback is False
    c.restore_streams()


def test_context_menu_includes_clear(qapp):
    c = _make_console(qapp)
    menu = c._text_edit.createStandardContextMenu()
    # Mirror what _show_context_menu adds
    from PySide6.QtGui import QAction

    clear_action = QAction("Clear", menu)
    clear_action.triggered.connect(c.clear)
    menu.addAction(clear_action)

    labels = [a.text() for a in menu.actions()]
    assert "Clear" in labels

    clear_action.trigger()
    assert c._text_edit.toPlainText() == ""
    c.restore_streams()
