"""Blunder Console — captures stdout/stderr and displays log output.

Regular print statements appear as normal text. Python tracebacks and
errors are syntax-highlighted in color.
"""

from __future__ import annotations

import io
import re
import sys
import traceback

from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtGui import QAction, QColor, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QVBoxLayout, QTextEdit

from Panels.panel_base import BlunderWidget


# Regex to detect traceback lines
_RE_TRACEBACK_HEADER = re.compile(r"^Traceback \(most recent call last\):")
_RE_FILE_LINE = re.compile(r'^  File "(.+)", line (\d+)')
_RE_ERROR_LINE = re.compile(r"^(\w+(?:\.\w+)*(?:Error|Exception|Warning))\b")
_RE_CARET_LINE = re.compile(r"^\s*[\^~]+\s*$")


class _StreamSignal(QObject):
    """Bridge between a write on any thread and the GUI thread."""
    text_written = Signal(str, str)  # (text, stream_name)


class _StreamCapture(io.TextIOBase):
    """Replacement for sys.stdout / sys.stderr that emits a Qt signal."""

    def __init__(self, signal: _StreamSignal, stream_name: str, original):
        super().__init__()
        self._signal = signal
        self._stream_name = stream_name
        self._original = original

    def write(self, text: str) -> int:
        if text:
            # Still write to the real stream so terminal output works
            if self._original:
                self._original.write(text)
            self._signal.text_written.emit(text, self._stream_name)
        return len(text) if text else 0

    def flush(self):
        if self._original:
            self._original.flush()


class Console(BlunderWidget):
    """Dockable console panel that captures and displays log output."""

    blunder_name = "Console"

    # Colors
    COLOR_NORMAL = QColor(200, 200, 200)
    COLOR_TRACEBACK_HEADER = QColor(255, 100, 100)
    COLOR_FILE_LINE = QColor(180, 180, 255)
    COLOR_CODE_LINE = QColor(220, 220, 170)
    COLOR_ERROR_TYPE = QColor(255, 80, 80)
    COLOR_ERROR_MSG = QColor(255, 150, 150)
    COLOR_CARET = QColor(255, 200, 80)

    def __init__(self, parent=None):
        super().__init__(parent)

        self._text_edit = QTextEdit()
        self._text_edit.setReadOnly(True)
        self._text_edit.setFont(QFont("Consolas", 9))
        self._text_edit.setStyleSheet(
            "QTextEdit { background-color: #1e1e1e; color: #c8c8c8; "
            "border: none; }"
        )
        self._text_edit.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self._text_edit.customContextMenuRequested.connect(
            self._show_context_menu
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._text_edit)

        # Stream capture
        self._signal = _StreamSignal()
        self._signal.text_written.connect(self._on_text)

        self._orig_stdout = sys.stdout
        self._orig_stderr = sys.stderr
        sys.stdout = _StreamCapture(self._signal, "stdout", self._orig_stdout)
        sys.stderr = _StreamCapture(self._signal, "stderr", self._orig_stderr)

        # Install global exception hook
        self._orig_excepthook = sys.excepthook
        sys.excepthook = self._excepthook

        # Track whether we're inside a traceback block for coloring
        self._in_traceback = False

    def _excepthook(self, exc_type, exc_value, exc_tb):
        """Format unhandled exceptions into the console with color."""
        lines = traceback.format_exception(exc_type, exc_value, exc_tb)
        text = "".join(lines)
        self._append_traceback(text)

    def log(self, message: str):
        """Programmatically log a normal message."""
        self._append(message + "\n", self.COLOR_NORMAL)

    def log_error(self, message: str):
        """Programmatically log an error message."""
        self._append(message + "\n", self.COLOR_ERROR_TYPE)

    def clear(self):
        """Empty all log output."""
        self._text_edit.clear()
        self._in_traceback = False

    # --- Internal ---

    def _show_context_menu(self, pos):
        menu = self._text_edit.createStandardContextMenu()
        menu.addSeparator()
        clear_action = QAction("Clear", menu)
        clear_action.triggered.connect(self.clear)
        menu.addAction(clear_action)
        menu.exec(self._text_edit.viewport().mapToGlobal(pos))

    def _on_text(self, text: str, stream_name: str):
        if stream_name == "stderr":
            self._append_traceback(text)
        else:
            self._append(text, self.COLOR_NORMAL)

    def _append_traceback(self, text: str):
        """Append text with per-line traceback coloring."""
        for line in text.splitlines(keepends=True):
            stripped = line.rstrip()
            if _RE_TRACEBACK_HEADER.match(stripped):
                self._in_traceback = True
                self._append(line, self.COLOR_TRACEBACK_HEADER)
            elif _RE_FILE_LINE.match(stripped):
                self._append(line, self.COLOR_FILE_LINE)
            elif _RE_CARET_LINE.match(stripped):
                self._append(line, self.COLOR_CARET)
            elif _RE_ERROR_LINE.match(stripped):
                self._in_traceback = False
                m = _RE_ERROR_LINE.match(stripped)
                # Color the error type and the message separately
                err_name = m.group(1)
                rest = stripped[len(err_name):]
                self._append(err_name, self.COLOR_ERROR_TYPE)
                self._append(rest + "\n", self.COLOR_ERROR_MSG)
            elif self._in_traceback:
                self._append(line, self.COLOR_CODE_LINE)
            else:
                self._append(line, self.COLOR_ERROR_MSG)

    def _append(self, text: str, color: QColor):
        cursor = self._text_edit.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        fmt = QTextCharFormat()
        fmt.setForeground(color)
        cursor.insertText(text, fmt)
        self._text_edit.setTextCursor(cursor)
        self._text_edit.ensureCursorVisible()

    def restore_streams(self):
        """Restore original stdout/stderr. Call on shutdown."""
        sys.stdout = self._orig_stdout
        sys.stderr = self._orig_stderr
        sys.excepthook = self._orig_excepthook
