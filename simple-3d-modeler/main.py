"""Simple 3D Modeler – main entry point."""

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QLabel

from dock_system import DockManager, make_placeholder


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Simple 3D Modeler")
        self.resize(1280, 800)

        # Central viewport
        viewport = make_placeholder("3D Viewport")
        self.setCentralWidget(viewport)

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
        self.docks.add_panel(
            "Console",
            make_placeholder("Console"),
            Qt.DockWidgetArea.BottomDockWidgetArea,
        )

        # Tab the left panels together
        self.docks.tab_panels("Outliner", "Tools")

        # View menu to toggle panels
        view_menu = self.menuBar().addMenu("View")
        for panel in self.docks.panels.values():
            view_menu.addAction(panel.toggleViewAction())


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
