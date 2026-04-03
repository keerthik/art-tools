"""Docked view system built on QDockWidget."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDockWidget, QMainWindow, QWidget, QVBoxLayout, QLabel


class DockPanel(QDockWidget):
    """A dockable panel that can be dragged, floated, tabbed, and split."""

    def __init__(self, title: str, parent: QMainWindow, widget: QWidget | None = None):
        super().__init__(title, parent)
        self.setObjectName(title.replace(" ", "_").lower())
        self.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea
            | Qt.DockWidgetArea.RightDockWidgetArea
            | Qt.DockWidgetArea.TopDockWidgetArea
            | Qt.DockWidgetArea.BottomDockWidgetArea
        )
        self.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
            | QDockWidget.DockWidgetFeature.DockWidgetClosable
        )
        if widget:
            self.setWidget(widget)


class DockManager:
    """Manages creation and layout of dockable panels within a QMainWindow."""

    def __init__(self, main_window: QMainWindow):
        self._window = main_window
        self._panels: dict[str, DockPanel] = {}

    def add_panel(
        self,
        name: str,
        widget: QWidget,
        area: Qt.DockWidgetArea = Qt.DockWidgetArea.RightDockWidgetArea,
    ) -> DockPanel:
        panel = DockPanel(name, self._window, widget)
        self._panels[name] = panel
        self._window.addDockWidget(area, panel)
        return panel

    def tab_panels(self, first: str, second: str):
        """Stack two panels as tabs in the same dock area."""
        a, b = self._panels.get(first), self._panels.get(second)
        if a and b:
            self._window.tabifyDockWidget(a, b)
            a.raise_()

    def split_panels(self, first: str, second: str, orientation: Qt.Orientation):
        """Place two panels side-by-side with a given orientation."""
        a, b = self._panels.get(first), self._panels.get(second)
        if a and b:
            self._window.splitDockWidget(a, b, orientation)

    def get_panel(self, name: str) -> DockPanel | None:
        return self._panels.get(name)

    @property
    def panels(self) -> dict[str, DockPanel]:
        return dict(self._panels)


def make_placeholder(label_text: str) -> QWidget:
    """Create a simple placeholder widget with a centered label."""
    w = QWidget()
    layout = QVBoxLayout(w)
    lbl = QLabel(label_text)
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(lbl)
    return w
