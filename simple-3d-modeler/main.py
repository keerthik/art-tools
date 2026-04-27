"""Simple 3D Modeler – main entry point."""

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMainWindow

from Core.input_manager import InputManager
from Core.preferences import PreferenceManager
from Panels.console_panel import Console
from Panels.dock_system import DockManager, make_placeholder
from viewport import Viewport
from workspace import Workspace


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Simple 3D Modeler")
        self.resize(1280, 800)

        # Shared services
        self.workspace = Workspace()
        self.input_manager = InputManager()
        self.prefs = PreferenceManager()

        # Central 3D viewport
        self.viewport = Viewport(
            input_manager=self.input_manager,
            workspace=self.workspace,
            prefs=self.prefs,
        )
        self.setCentralWidget(self.viewport)

        # Register keyboard commands
        self.input_manager.register("file.open", self.viewport.open_file_dialog)
        self.input_manager.register("file.quit", self.close)
        self.input_manager.register("viewport.reset", self.viewport.reset_camera)

        # File menu
        file_menu = self.menuBar().addMenu("File")

        open_action = QAction("Open Model...", self)
        open_keys = self.input_manager.bindings_for_command("file.open")
        if open_keys:
            open_action.setShortcut(open_keys[0])
        open_action.triggered.connect(self.viewport.open_file_dialog)
        file_menu.addAction(open_action)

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

        quit_action = QAction("Quit", self)
        quit_keys = self.input_manager.bindings_for_command("file.quit")
        if quit_keys:
            quit_action.setShortcut(quit_keys[0])
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        # Dock manager
        self.docks = DockManager(self)

        # Default panels
        self.docks.add_panel(
            "Outliner",
            make_placeholder("Scene Hierarchy"),
            Qt.DockWidgetArea.LeftDockWidgetArea,
        )
        self.docks.add_panel(
            "Properties",
            make_placeholder("Properties"),
            Qt.DockWidgetArea.RightDockWidgetArea,
        )
        self.docks.add_panel(
            "Tools",
            make_placeholder("Tool Options"),
            Qt.DockWidgetArea.LeftDockWidgetArea,
        )
        self.console = Console()
        self.docks.add_panel(
            "Console",
            self.console,
            Qt.DockWidgetArea.BottomDockWidgetArea,
        )

        # Tab the left panels together
        self.docks.tab_panels("Outliner", "Tools")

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

        # Restore workspace (layout + last file + view flags)
        self.workspace.restore_layout(self)
        self._lit_action.setChecked(self.workspace.lit)
        last_file = self.workspace.last_file
        if last_file:
            try:
                self.viewport.load_mesh(last_file)
            except Exception:
                pass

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
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
