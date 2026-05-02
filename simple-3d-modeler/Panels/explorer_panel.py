"""Explorer — lists every external file the project depends on.

Two top-level groups:

- **Files** — paths referenced by operations (e.g. ``mesh.load``).
  Collected across the entire op list (active + redo tail) so the
  display reflects what's actually stored in the project file.
- **Scripts** — Python scripts registered via ``Project.add_script``,
  shown as ``name — path``.

Read-only in v1. Future: open file in editor, mark missing files.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem, QVBoxLayout

from Panels.panel_base import BlunderWidget
from Project import Project


class Explorer(BlunderWidget):
    blunder_name = "Explorer"

    COLOR_HEADER = QColor(180, 180, 220)
    COLOR_ITEM = QColor(220, 220, 220)
    COLOR_EMPTY = QColor(140, 140, 140)

    def __init__(self, parent=None):
        super().__init__(parent)

        self._project: Project | None = None

        self._tree = QTreeWidget()
        self._tree.setHeaderHidden(True)
        self._tree.setFont(QFont("Consolas", 9))
        self._tree.setStyleSheet(
            "QTreeWidget { background-color: #1e1e1e; color: #c8c8c8; "
            "border: none; }"
        )
        self._tree.setRootIsDecorated(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._tree)

        self._refresh()

    def set_project(self, project: Project | None) -> None:
        self._project = project
        self._refresh()

    def refresh(self) -> None:
        self._refresh()

    # --- Internal ---

    def _refresh(self) -> None:
        self._tree.clear()
        proj = self._project

        files = proj.referenced_files() if proj else []
        scripts = list(proj.scripts) if proj else []

        files_node = QTreeWidgetItem(["Files"])
        files_node.setForeground(0, self.COLOR_HEADER)
        files_node.setFlags(Qt.ItemFlag.ItemIsEnabled)
        if files:
            for path in files:
                child = QTreeWidgetItem([path])
                child.setForeground(0, self.COLOR_ITEM)
                files_node.addChild(child)
        else:
            placeholder = QTreeWidgetItem(["(none)"])
            placeholder.setForeground(0, self.COLOR_EMPTY)
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            files_node.addChild(placeholder)

        scripts_node = QTreeWidgetItem(["Scripts"])
        scripts_node.setForeground(0, self.COLOR_HEADER)
        scripts_node.setFlags(Qt.ItemFlag.ItemIsEnabled)
        if scripts:
            for s in scripts:
                child = QTreeWidgetItem([f"{s.name} — {s.path}"])
                child.setForeground(0, self.COLOR_ITEM)
                scripts_node.addChild(child)
        else:
            placeholder = QTreeWidgetItem(["(none)"])
            placeholder.setForeground(0, self.COLOR_EMPTY)
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            scripts_node.addChild(placeholder)

        self._tree.addTopLevelItem(files_node)
        self._tree.addTopLevelItem(scripts_node)
        files_node.setExpanded(True)
        scripts_node.setExpanded(True)
