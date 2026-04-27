"""Shared fixtures for simple-3d-modeler tests."""

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication


_FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session", autouse=True)
def _ensure_binary_fbx_fixture():
    """Regenerate ``triangle.fbx`` from ``triangle.fbx.ascii`` if missing
    or stale. The ASCII file is the source of truth for the test triangle;
    the binary is a build artifact (gitignored)."""
    from tools.ascii_fbx_to_binary import convert_file

    ascii_path = _FIXTURES / "triangle.fbx.ascii"
    binary_path = _FIXTURES / "triangle.fbx"
    if (
        not binary_path.exists()
        or binary_path.stat().st_mtime < ascii_path.stat().st_mtime
    ):
        convert_file(ascii_path, binary_path)
    yield


@pytest.fixture(scope="session")
def qapp():
    """Provide a single QApplication instance for the entire test session."""
    app = QApplication.instance() or QApplication([])
    yield app
