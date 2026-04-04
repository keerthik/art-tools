"""Base widget class for all Blunder application panels."""

from PySide6.QtWidgets import QWidget


class BlunderWidget(QWidget):
    """Common base class for Blunder UI panels.

    Provides a shared identity and extension point for functionality
    common to all Blunder views (console, outliner, etc.).

    For panels that must inherit from a specialized QWidget subclass
    (e.g. QOpenGLWidget), use BlunderMixin instead.
    """

    blunder_name: str = "BlunderWidget"

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)


class BlunderMixin:
    """Mixin variant of BlunderWidget for classes that already inherit
    from a QWidget subclass (e.g. QOpenGLWidget).

    Usage::

        class Viewport(BlunderMixin, QOpenGLWidget):
            blunder_name = "Viewport"
    """

    blunder_name: str = "BlunderWidget"
