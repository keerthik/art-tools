"""Shared fixtures for simple-3d-modeler tests."""

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp():
    """Provide a single QApplication instance for the entire test session."""
    app = QApplication.instance() or QApplication([])
    yield app
