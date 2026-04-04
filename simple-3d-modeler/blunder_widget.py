"""Base widget class for all Blunder application panels."""

from PySide6.QtWidgets import QWidget


class BlunderWidget(QWidget):
    """Common base class for Blunder UI panels.

    Provides a shared identity and extension point for functionality
    common to all Blunder views (viewport, console, outliner, etc.).
    """

    blunder_name: str = "BlunderWidget"

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
