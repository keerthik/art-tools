"""Smoke test for the MainWindow launch path after project-file wiring.

Constructs MainWindow under a QApplication and verifies the project-driven
state pipeline is intact (project exists, viewport mirrors project state).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from main import MainWindow
from Project import Project
from Project.operations.mesh_ops import MeshLoadOp


FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def isolated_workspace(tmp_path, monkeypatch):
    """Point Workspace at a tmp dir so tests don't touch real user state."""
    monkeypatch.setattr("workspace._app_support_dir", lambda: tmp_path)
    return tmp_path


def test_main_window_constructs(qapp, isolated_workspace):
    win = MainWindow()
    try:
        assert isinstance(win.project, Project)
        assert win.project.head == 0
        assert win.viewport is not None
    finally:
        win.console.restore_streams()
        win.close()


def test_import_mesh_appends_op_and_updates_viewport(qapp, isolated_workspace):
    win = MainWindow()
    try:
        win.project.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))
        win.viewport.set_state(win.project.state, reset_camera=True)
        assert win.project.head == 1
        assert win.viewport._mesh_data is not None
        assert win.viewport._mesh_data.vertices.shape == (3, 3)
    finally:
        win.console.restore_streams()
        win.close()


def test_undo_redo_round_trip_through_window(qapp, isolated_workspace):
    win = MainWindow()
    try:
        win.project.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))
        win.viewport.set_state(win.project.state, reset_camera=True)
        assert win.viewport._mesh_data is not None

        win.undo()
        assert win.project.head == 0
        assert win.viewport._mesh_data is None

        win.redo()
        assert win.project.head == 1
        assert win.viewport._mesh_data is not None
    finally:
        win.console.restore_streams()
        win.close()


def test_explorer_reflects_project_through_window(qapp, isolated_workspace):
    win = MainWindow()
    try:
        # Empty project -> "(none)" placeholders under both Files and Scripts
        tree = win.explorer._tree
        assert tree.topLevelItemCount() == 2

        # Append a mesh.load + add a script, sync, expect entries to appear
        path = str(FIXTURES / "triangle.fbx")
        win.project.append(MeshLoadOp(path=path))
        win.project.add_script("geom_lib", "scripts/geom_lib.py")
        win._sync_project_views(reset_camera=True)

        files_node = tree.topLevelItem(0)
        scripts_node = tree.topLevelItem(1)
        assert files_node.text(0) == "Files"
        assert scripts_node.text(0) == "Scripts"
        # Each group has a "[new ...]" affordance row at the top.
        assert files_node.child(0).text(0) == "[new file]"
        assert files_node.child(1).text(0) == path
        assert scripts_node.child(0).text(0) == "[new script]"
        assert scripts_node.child(1).text(0) == "geom_lib — scripts/geom_lib.py"
    finally:
        win.console.restore_streams()
        win.close()


def test_outliner_reflects_project_through_window(qapp, isolated_workspace):
    win = MainWindow()
    try:
        # Empty project -> placeholder row
        assert win.outliner._list.count() == 1
        assert win.outliner._list.item(0).text() == "(no operations)"

        # Append via project + sync; outliner shows the op
        win.project.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))
        win._sync_project_views(reset_camera=True)
        assert win.outliner._list.count() == 1
        assert "Load mesh" in win.outliner._list.item(0).text()

        # Undo via the menu handler dims the redo-tail row
        win.undo()
        assert win.outliner._list.count() == 1
        assert win.outliner._list.item(0).foreground().color().name() == "#787878"
    finally:
        win.console.restore_streams()
        win.close()


def test_save_and_reopen_through_window(qapp, isolated_workspace, tmp_path):
    win = MainWindow()
    try:
        win.project.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))
        path = tmp_path / "smoke.blunder"
        win.project.save(path)
        assert path.exists()

        # Reload via Project.load and verify state replays
        loaded = Project.load(path)
        assert loaded.head == 1
        assert loaded.state.mesh is not None
        assert loaded.state.mesh.vertices.shape == (3, 3)
    finally:
        win.console.restore_streams()
        win.close()
