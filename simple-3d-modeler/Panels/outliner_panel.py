"""Outliner — lists every operation in the project's history stack.

Active operations (indices ``< project.head``) are rendered in foreground
text; the redo tail (indices ``>= head``) is dimmed and italicized so the
cursor position is visible at a glance.

The panel is read-only in v1. Click-to-seek and per-op param editing are
planned for the M3 history panel pass (see ``.llm/project_file.md``).
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QVBoxLayout

from Panels.panel_base import BlunderWidget
from Project import Project


class Outliner(BlunderWidget):
    blunder_name = "Outliner"

    COLOR_ACTIVE = QColor(220, 220, 220)
    COLOR_DIM = QColor(120, 120, 120)
    COLOR_EMPTY = QColor(140, 140, 140)

    def __init__(self, parent=None):
        super().__init__(parent)

        self._project: Project | None = None

        self._list = QListWidget()
        self._list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self._list.setFont(QFont("Consolas", 9))
        self._list.setStyleSheet(
            "QListWidget { background-color: #1e1e1e; color: #c8c8c8; "
            "border: none; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._list)

        self._refresh()

    def set_project(self, project: Project | None) -> None:
        """Bind to *project* and refresh the displayed list."""
        self._project = project
        self._refresh()

    def refresh(self) -> None:
        """Re-read the bound project's state and rebuild the list."""
        self._refresh()

    # --- Internal ---

    def _refresh(self) -> None:
        self._list.clear()
        proj = self._project
        if proj is None or len(proj.operations) == 0:
            item = QListWidgetItem("(no operations)")
            item.setForeground(self.COLOR_EMPTY)
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self._list.addItem(item)
            return

        head = proj.head
        for i, op in enumerate(proj.operations):
            label = f"{op.id or '?':<8}  {op.describe()}"
            item = QListWidgetItem(label)
            if i >= head:
                item.setForeground(self.COLOR_DIM)
                font = QFont(item.font())
                font.setItalic(True)
                item.setFont(font)
            else:
                item.setForeground(self.COLOR_ACTIVE)
            self._list.addItem(item)
