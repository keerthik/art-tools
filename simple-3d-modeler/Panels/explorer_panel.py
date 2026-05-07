"""Explorer — lists every external file the project depends on.

Two top-level groups:

- **Files** — paths referenced by operations (e.g. ``mesh.load``).
  Collected across the entire op list (active + redo tail) so the
  display reflects what's actually stored in the project file.
- **Scripts** — Python scripts registered via ``Project.add_script``,
  shown as ``name — path``.

Each group also carries a ``[new file]`` / ``[new script]`` row at
the top.

- ``[new file]`` opens a file picker; the chosen file is symlinked
  into the project directory.
- ``[new script]`` creates an empty ``.blx`` file (``script.blx``,
  ``script_1.blx``, ...) next to the project file and registers it
  as a script.

Both require the project to have been saved at least once so a
project directory exists on disk.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QFileDialog,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from Panels.panel_base import BlunderWidget
from Project import Project


class Explorer(BlunderWidget):
    blunder_name = "Explorer"

    # Emitted with the script's registered name when the user double-clicks
    # a script row. Wired in ``main.py`` to append a ``parametric.run_script``
    # op so the runtime executes the .blx and the result lands in the viewport.
    script_run_requested = Signal(str)

    COLOR_HEADER = QColor(180, 180, 220)
    COLOR_ITEM = QColor(220, 220, 220)
    COLOR_EMPTY = QColor(140, 140, 140)
    COLOR_NEW = QColor(140, 140, 140)
    COLOR_NEW_HIGHLIGHT = QColor(255, 255, 255)

    NEW_FILE_TEXT = "[new file]"
    NEW_SCRIPT_TEXT = "[new script]"

    _ROLE_KIND = Qt.ItemDataRole.UserRole
    _ROLE_NAME = Qt.ItemDataRole.UserRole + 1
    _KIND_NEW_FILE = "new_file"
    _KIND_NEW_SCRIPT = "new_script"
    _KIND_SCRIPT_ENTRY = "script_entry"
    _NEW_KINDS = (_KIND_NEW_FILE, _KIND_NEW_SCRIPT)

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
        self._tree.itemClicked.connect(self._on_item_clicked)
        self._tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._tree.itemSelectionChanged.connect(self._update_new_item_colors)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._tree)

        self._refresh()

    def set_project(self, project: Project | None) -> None:
        self._project = project
        self._refresh()

    def refresh(self) -> None:
        self._refresh()

    # --- Internal: build ---

    def _refresh(self) -> None:
        self._tree.clear()
        proj = self._project

        files = proj.referenced_files() if proj else []
        scripts = list(proj.scripts) if proj else []

        files_node = QTreeWidgetItem(["Files"])
        files_node.setForeground(0, self.COLOR_HEADER)
        files_node.setFlags(Qt.ItemFlag.ItemIsEnabled)
        files_node.addChild(
            self._make_new_item(self.NEW_FILE_TEXT, self._KIND_NEW_FILE)
        )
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
        scripts_node.addChild(
            self._make_new_item(self.NEW_SCRIPT_TEXT, self._KIND_NEW_SCRIPT)
        )
        if scripts:
            for s in scripts:
                child = QTreeWidgetItem([f"{s.name} — {s.path}"])
                child.setForeground(0, self.COLOR_ITEM)
                child.setData(0, self._ROLE_KIND, self._KIND_SCRIPT_ENTRY)
                child.setData(0, self._ROLE_NAME, s.name)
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

    def _make_new_item(self, text: str, kind: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem([text])
        item.setForeground(0, self.COLOR_NEW)
        item.setData(0, self._ROLE_KIND, kind)
        return item

    # --- Internal: highlight ---

    def _update_new_item_colors(self) -> None:
        for top_idx in range(self._tree.topLevelItemCount()):
            top = self._tree.topLevelItem(top_idx)
            for child_idx in range(top.childCount()):
                child = top.child(child_idx)
                if child.data(0, self._ROLE_KIND) not in self._NEW_KINDS:
                    continue
                color = (
                    self.COLOR_NEW_HIGHLIGHT
                    if child.isSelected()
                    else self.COLOR_NEW
                )
                child.setForeground(0, color)

    # --- Internal: actions ---

    def _on_item_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        kind = item.data(0, self._ROLE_KIND)
        if kind == self._KIND_NEW_FILE:
            self._add_new_file()
        elif kind == self._KIND_NEW_SCRIPT:
            self._add_new_script()

    def _on_item_double_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        if item.data(0, self._ROLE_KIND) != self._KIND_SCRIPT_ENTRY:
            return
        name = item.data(0, self._ROLE_NAME)
        if name:
            self.script_run_requested.emit(name)

    def _add_new_file(self) -> None:
        source = self._prompt_file("Add file to project", "All Files (*)")
        if not source:
            return
        self._link_into_project_dir(Path(source))
        self._refresh()

    def _add_new_script(self) -> None:
        proj = self._project
        if proj is None or proj.path is None:
            print(
                "Cannot create script: project has no path on disk yet. "
                "Save the project first.",
                file=sys.stderr,
            )
            return
        target = self._next_script_path(proj.path.parent, proj)
        try:
            target.touch(exist_ok=False)
        except OSError as e:
            print(f"Failed to create script: {e}", file=sys.stderr)
            return
        try:
            proj.add_script(target.stem, target.name)
        except ValueError as e:
            print(f"Failed to register script: {e}", file=sys.stderr)
        self._refresh()

    @staticmethod
    def _next_script_path(project_dir: Path, proj: Project) -> Path:
        base_name = "script"
        candidate = project_dir / f"{base_name}.blx"
        if not candidate.exists() and not proj.has_script(base_name):
            return candidate
        i = 1
        while True:
            name = f"{base_name}_{i}"
            candidate = project_dir / f"{name}.blx"
            if not candidate.exists() and not proj.has_script(name):
                return candidate
            i += 1

    def _prompt_file(self, title: str, name_filter: str) -> str:
        path, _ = QFileDialog.getOpenFileName(self, title, "", name_filter)
        return path

    def _link_into_project_dir(self, source: Path) -> Path | None:
        proj = self._project
        if proj is None or proj.path is None:
            print(
                "Cannot link file: project has no path on disk yet. "
                "Save the project first.",
                file=sys.stderr,
            )
            return None
        project_dir = proj.path.parent
        target = project_dir / source.name
        resolved_source = source.resolve()
        if target.is_symlink() and target.resolve() == resolved_source:
            return target
        if target.exists() or target.is_symlink():
            print(
                f"Cannot link {source.name!r}: a file with that name "
                f"already exists in the project directory",
                file=sys.stderr,
            )
            return None
        try:
            target.symlink_to(resolved_source)
        except OSError as e:
            print(f"Failed to create symlink: {e}", file=sys.stderr)
            return None
        return target
