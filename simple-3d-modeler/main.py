"""Simple 3D Modeler – main entry point."""

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow

from Core.input_manager import InputManager
from Core.preferences import PreferenceManager
from FileInterfaces import get_supported_extensions
from Panels.console_panel import Console
from Panels.dock_system import DockManager, make_placeholder
from Panels.explorer_panel import Explorer
from Panels.outliner_panel import Outliner
from Project import Project
from Project.operations.mesh_ops import MeshLoadOp
from Project.operations.parametric_ops import ParametricRunScriptOp
from viewport import Viewport
from workspace import Workspace

PROJECT_FILTER = f"Blunder Project (*{Project.FILE_EXTENSION})"

ICON_PATH = Path(__file__).parent / "assets" / "icon.svg"
APP_ID = "blunder.simple-3d-modeler"


def _load_app_icon() -> QIcon:
    icon = QIcon(str(ICON_PATH))
    # On macOS, set the dock image directly so it doesn't fall back to the
    # generic Python launcher icon when running via `python main.py`.
    if sys.platform == "darwin":
        try:
            from AppKit import NSApplication, NSImage  # type: ignore[import-not-found]

            ns_image = NSImage.alloc().initByReferencingFile_(str(ICON_PATH))
            if ns_image is not None:
                NSApplication.sharedApplication().setApplicationIconImage_(ns_image)
        except ImportError:
            pass
    return icon


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Simple 3D Modeler")
        self.resize(1280, 800)

        # Shared services
        self.workspace = Workspace()
        self.input_manager = InputManager()
        self.prefs = PreferenceManager()
        self.project = Project()

        # Central 3D viewport
        self.viewport = Viewport(
            input_manager=self.input_manager,
            workspace=self.workspace,
            prefs=self.prefs,
        )
        self.setCentralWidget(self.viewport)

        # Build mesh-import file filter from supported extensions
        exts = " ".join(f"*.{e}" for e in get_supported_extensions())
        self._mesh_filter = f"3D Models ({exts});;All Files (*)"

        # Register keyboard commands
        self.input_manager.register("file.open", self.import_mesh)
        self.input_manager.register("file.quit", self.close)
        self.input_manager.register("viewport.reset", self.viewport.reset_camera)
        self.input_manager.register("project.new", self.new_project)
        self.input_manager.register("project.open", self.open_project)
        self.input_manager.register("project.save", self.save_project)
        self.input_manager.register("project.save_as", self.save_project_as)
        self.input_manager.register("project.undo", self.undo)
        self.input_manager.register("project.redo", self.redo)

        # File menu
        file_menu = self.menuBar().addMenu("File")

        new_proj_action = self._menu_action("New Project", "project.new", self.new_project)
        file_menu.addAction(new_proj_action)

        open_proj_action = self._menu_action("Open Project...", "project.open", self.open_project)
        file_menu.addAction(open_proj_action)

        save_proj_action = self._menu_action("Save Project", "project.save", self.save_project)
        file_menu.addAction(save_proj_action)

        save_as_action = self._menu_action("Save Project As...", "project.save_as", self.save_project_as)
        file_menu.addAction(save_as_action)

        file_menu.addSeparator()

        import_action = self._menu_action("Import Mesh...", "file.open", self.import_mesh)
        file_menu.addAction(import_action)

        file_menu.addSeparator()

        undo_action = self._menu_action("Undo", "project.undo", self.undo)
        file_menu.addAction(undo_action)

        redo_action = self._menu_action("Redo", "project.redo", self.redo)
        file_menu.addAction(redo_action)

        file_menu.addSeparator()

        keybindings_action = QAction("Keybindings...", self)
        keybindings_action.triggered.connect(self.input_manager.open_config_in_editor)
        file_menu.addAction(keybindings_action)

        prefs_action = QAction("Preferences...", self)
        prefs_action.triggered.connect(self.prefs.open_in_editor)
        file_menu.addAction(prefs_action)

        workspace_action = QAction("Workspace...", self)
        workspace_action.triggered.connect(self.workspace.open_in_editor)
        file_menu.addAction(workspace_action)

        file_menu.addSeparator()

        quit_action = self._menu_action("Quit", "file.quit", self.close)
        file_menu.addAction(quit_action)

        # Dock manager
        self.docks = DockManager(self)

        # Default panels
        self.outliner = Outliner()
        self.outliner.set_project(self.project)
        self.docks.add_panel(
            "Outliner",
            self.outliner,
            Qt.DockWidgetArea.LeftDockWidgetArea,
        )
        self.docks.add_panel(
            "Properties",
            make_placeholder("Properties"),
            Qt.DockWidgetArea.RightDockWidgetArea,
        )
        self.explorer = Explorer()
        self.explorer.set_project(self.project)
        self.explorer.script_run_requested.connect(self._on_script_run_requested)
        self.docks.add_panel(
            "Explorer",
            self.explorer,
            Qt.DockWidgetArea.LeftDockWidgetArea,
        )
        self.console = Console()
        self.docks.add_panel(
            "Console",
            self.console,
            Qt.DockWidgetArea.BottomDockWidgetArea,
        )

        # Tab the left panels together
        self.docks.tab_panels("Outliner", "Explorer")

        # View menu to toggle panels
        view_menu = self.menuBar().addMenu("View")
        for panel in self.docks.panels.values():
            view_menu.addAction(panel.toggleViewAction())

        view_menu.addSeparator()
        axis_colors_action = QAction("Axis Colors", self)
        axis_colors_action.setCheckable(True)
        axis_colors_action.setChecked(True)
        axis_colors_action.toggled.connect(self._on_axis_colors_toggled)
        view_menu.addAction(axis_colors_action)

        self._lit_action = QAction("Lit", self)
        self._lit_action.setCheckable(True)
        self._lit_action.setChecked(False)
        self._lit_action.toggled.connect(self._on_lit_toggled)
        view_menu.addAction(self._lit_action)

        # Restore workspace (layout + last project + view flags)
        self.workspace.restore_layout(self)
        self._lit_action.setChecked(self.workspace.lit)
        self._restore_last_project_or_file()
        self._refresh_title()

    # --- Menu helper ---

    def _menu_action(self, label: str, command: str, handler) -> QAction:
        action = QAction(label, self)
        keys = self.input_manager.bindings_for_command(command)
        if keys:
            action.setShortcut(keys[0])
        action.triggered.connect(handler)
        return action

    # --- Project commands ---

    def import_mesh(self):
        start_dir = self.workspace.last_folder or ""
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Mesh", start_dir, self._mesh_filter
        )
        if not path:
            return
        try:
            self.project.append(MeshLoadOp(path=path))
        except Exception as e:
            print(f"Mesh import failed: {e}", file=sys.stderr)
            return
        self.workspace.last_file = path
        self.workspace.last_folder = str(Path(path).parent)
        self.workspace.save()
        self._sync_project_views(reset_camera=True)

    def new_project(self):
        self.project = Project()
        self._sync_project_views(reset_camera=True)

    def open_project(self):
        last = self.workspace.last_project
        start_dir = str(Path(last).parent) if last else (self.workspace.last_folder or "")
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Project", start_dir, PROJECT_FILTER
        )
        if not path:
            return
        try:
            self.project = Project.load(path)
        except Exception as e:
            print(f"Failed to open project: {e}", file=sys.stderr)
            return
        self.workspace.last_project = path
        self.workspace.save()
        self._sync_project_views(reset_camera=True)

    def save_project(self):
        if self.project.path is None:
            self.save_project_as()
            return
        try:
            self.project.save()
        except Exception as e:
            print(f"Failed to save project: {e}", file=sys.stderr)
            return
        self.workspace.last_project = str(self.project.path)
        self.workspace.save()
        self._refresh_title()

    def save_project_as(self):
        start_dir = (
            str(self.project.path.parent) if self.project.path
            else (self.workspace.last_folder or "")
        )
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Project As", start_dir, PROJECT_FILTER
        )
        if not path:
            return
        if not path.endswith(Project.FILE_EXTENSION):
            path += Project.FILE_EXTENSION
        try:
            self.project.save(path)
        except Exception as e:
            print(f"Failed to save project: {e}", file=sys.stderr)
            return
        self.workspace.last_project = path
        self.workspace.save()
        self._refresh_title()

    def undo(self):
        if self.project.undo():
            self._sync_project_views()

    def _on_script_run_requested(self, name: str):
        ref_path = next(
            (s.path for s in self.project.scripts if s.name == name), None
        )
        if ref_path is None:
            print(f"Script not registered: {name!r}", file=sys.stderr)
            return
        try:
            self.project.append(ParametricRunScriptOp(path=ref_path))
        except Exception as e:
            print(f"Script run failed: {e}", file=sys.stderr)
            return
        self._sync_project_views(reset_camera=True)

    def redo(self):
        if self.project.redo():
            self._sync_project_views()

    # --- Internal helpers ---

    def _restore_last_project_or_file(self):
        last_proj = self.workspace.last_project
        if last_proj:
            try:
                self.project = Project.load(last_proj)
                self._sync_project_views(reset_camera=True)
                return
            except Exception as e:
                print(f"Failed to restore last project: {e}", file=sys.stderr)
        last_file = self.workspace.last_file
        if last_file:
            try:
                self.project.append(MeshLoadOp(path=last_file))
                self._sync_project_views(reset_camera=True)
            except Exception:
                pass

    def _sync_project_views(self, reset_camera: bool = False):
        """Push current project state into every panel that mirrors it."""
        self.viewport.set_state(self.project.state, reset_camera=reset_camera)
        self.outliner.set_project(self.project)
        self.explorer.set_project(self.project)
        self._refresh_title()

    def _refresh_title(self):
        name = self.project.path.name if self.project.path else "Untitled"
        dirty = "*" if self.project.is_dirty else ""
        self.setWindowTitle(f"Simple 3D Modeler — {name}{dirty}")

    def _on_axis_colors_toggled(self, checked: bool):
        self.viewport.axis_colors = checked

    def _on_lit_toggled(self, checked: bool):
        self.viewport.lit = checked
        self.workspace.lit = checked
        self.workspace.save()

    def closeEvent(self, event):
        self.workspace.lit = self.viewport.lit
        self.workspace.save_layout(self)
        self.workspace.save()
        self.console.restore_streams()
        super().closeEvent(event)


def main():
    # Windows: tag the process with an explicit AppUserModelID before any
    # window is created so the taskbar groups under our own icon instead of
    # the Python interpreter's.
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except (AttributeError, OSError):
            pass

    app = QApplication(sys.argv)
    icon = _load_app_icon()
    app.setWindowIcon(icon)
    window = MainWindow()
    window.setWindowIcon(icon)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
