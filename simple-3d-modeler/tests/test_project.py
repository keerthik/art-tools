"""Tests for the Project class — append, undo/redo, edit, save/load, replay."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from Project import Project
from Project.operations.base import ApplyContext, Operation
from Project.operations.mesh_ops import (
    MeshLoadOp,
    MeshRotateOp,
    MeshScaleOp,
    MeshTranslateOp,
)
from Project.operations.registry import register


FIXTURES = Path(__file__).parent / "fixtures"


def _new_project_with_triangle() -> Project:
    proj = Project()
    proj.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))
    return proj


class TestAppend:
    def test_append_advances_head_and_state(self):
        proj = Project()
        assert proj.head == 0
        assert proj.state.mesh is None
        proj.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))
        assert proj.head == 1
        assert proj.state.mesh is not None
        assert proj.is_dirty

    def test_append_assigns_monotonic_ids(self):
        proj = _new_project_with_triangle()
        proj.append(MeshTranslateOp(dx=1.0, dy=0.0, dz=0.0))
        proj.append(MeshTranslateOp(dx=0.0, dy=1.0, dz=0.0))
        ids = [op.id for op in proj.operations]
        assert ids == ["op_0001", "op_0002", "op_0003"]


class TestUndoRedo:
    def test_undo_decrements_head(self):
        proj = _new_project_with_triangle()
        proj.append(MeshTranslateOp(dx=10.0, dy=0.0, dz=0.0))
        assert proj.head == 2
        assert proj.undo() is True
        assert proj.head == 1
        # State has reverted: triangle vertices back to fixture state
        post_load_x = proj.state.mesh.vertices[:, 0].copy()
        # Re-apply the translate op to confirm it shifts by +10 again
        proj.redo()
        assert proj.head == 2
        assert np.allclose(proj.state.mesh.vertices[:, 0], post_load_x + 10.0)

    def test_undo_at_zero_returns_false(self):
        proj = Project()
        assert proj.undo() is False
        assert proj.head == 0

    def test_redo_at_end_returns_false(self):
        proj = _new_project_with_triangle()
        assert proj.redo() is False

    def test_append_after_undo_truncates_redo_tail(self):
        proj = _new_project_with_triangle()
        proj.append(MeshTranslateOp(dx=1.0, dy=0.0, dz=0.0))  # op_0002
        proj.append(MeshTranslateOp(dx=2.0, dy=0.0, dz=0.0))  # op_0003
        proj.undo()                                            # head -> 2
        proj.undo()                                            # head -> 1
        assert proj.head == 1
        proj.append(MeshScaleOp(sx=2.0, sy=2.0, sz=2.0))       # truncates 2..3
        assert proj.head == 2
        assert len(proj.operations) == 2
        assert proj.operations[1].type_name == "mesh.scale"


class TestReferencedFiles:
    def test_empty_when_no_ops(self):
        proj = Project()
        assert proj.referenced_files() == []

    def test_collects_mesh_load_paths(self):
        proj = _new_project_with_triangle()
        proj.append(MeshTranslateOp(dx=1.0, dy=0.0, dz=0.0))
        files = proj.referenced_files()
        assert files == [str(FIXTURES / "triangle.fbx")]

    def test_dedupes_duplicate_paths(self):
        proj = Project()
        path = str(FIXTURES / "triangle.fbx")
        proj.append(MeshLoadOp(path=path))
        proj.append(MeshTranslateOp(dx=1.0, dy=0.0, dz=0.0))
        proj.append(MeshLoadOp(path=path))
        assert proj.referenced_files() == [path]

    def test_includes_redo_tail(self):
        proj = Project()
        proj.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))
        proj.undo()
        # path is in redo tail, but still part of the project
        assert proj.referenced_files() == [str(FIXTURES / "triangle.fbx")]


class TestEdit:
    def test_edit_changes_op_and_replays(self):
        proj = _new_project_with_triangle()
        proj.append(MeshTranslateOp(dx=5.0, dy=0.0, dz=0.0))
        before = proj.state.mesh.vertices[:, 0].copy()
        proj.edit(1, {"dx": 100.0, "dy": 0.0, "dz": 0.0})
        diff = proj.state.mesh.vertices[:, 0] - before
        assert np.allclose(diff, 95.0)

    def test_edit_preserves_op_id(self):
        proj = _new_project_with_triangle()
        proj.append(MeshTranslateOp(dx=1.0, dy=0.0, dz=0.0))
        original_id = proj.operations[1].id
        proj.edit(1, {"dx": 9.0, "dy": 0.0, "dz": 0.0})
        assert proj.operations[1].id == original_id

    def test_edit_out_of_range_raises(self):
        proj = _new_project_with_triangle()
        with pytest.raises(IndexError):
            proj.edit(5, {"dx": 0.0, "dy": 0.0, "dz": 0.0})


class TestSaveLoad:
    def test_save_writes_expected_schema(self, tmp_path):
        proj = _new_project_with_triangle()
        proj.append(MeshTranslateOp(dx=1.5, dy=0.0, dz=0.0))
        path = tmp_path / "project.blunder"
        proj.save(path)
        with open(path) as f:
            data = json.load(f)
        assert data["version"] == Project.SCHEMA_VERSION
        assert data["head"] == 2
        assert len(data["operations"]) == 2
        assert data["operations"][0]["type"] == "mesh.load"
        assert data["operations"][1]["type"] == "mesh.translate"
        assert data["operations"][1]["params"]["dx"] == 1.5

    def test_save_clears_dirty(self, tmp_path):
        proj = _new_project_with_triangle()
        proj.save(tmp_path / "p.blunder")
        assert proj.is_dirty is False

    def test_save_without_path_raises(self):
        proj = Project()
        with pytest.raises(ValueError, match="no path"):
            proj.save()

    def test_round_trip_state_matches(self, tmp_path):
        proj = _new_project_with_triangle()
        proj.append(MeshTranslateOp(dx=2.0, dy=3.0, dz=-1.0))
        proj.append(MeshScaleOp(sx=2.0, sy=2.0, sz=2.0))
        path = tmp_path / "p.blunder"
        proj.save(path)

        loaded = Project.load(path)
        assert loaded.head == proj.head
        assert len(loaded.operations) == len(proj.operations)
        assert np.allclose(loaded.state.mesh.vertices, proj.state.mesh.vertices)
        assert np.allclose(loaded.state.mesh.normals, proj.state.mesh.normals)
        assert loaded.is_dirty is False

    def test_load_continues_id_counter(self, tmp_path):
        proj = _new_project_with_triangle()
        proj.append(MeshTranslateOp(dx=1.0, dy=0.0, dz=0.0))
        path = tmp_path / "p.blunder"
        proj.save(path)

        loaded = Project.load(path)
        loaded.append(MeshScaleOp(sx=2.0, sy=2.0, sz=2.0))
        assert loaded.operations[-1].id == "op_0003"

    def test_load_resolves_relative_path_against_project_dir(self, tmp_path):
        # Copy fixture into tmp_path so a relative path resolves there.
        fixture_src = FIXTURES / "triangle.fbx"
        local_copy = tmp_path / "triangle.fbx"
        local_copy.write_bytes(fixture_src.read_bytes())

        proj = Project(path=tmp_path / "p.blunder")
        proj.append(MeshLoadOp(path="triangle.fbx"))  # relative
        proj.save()

        loaded = Project.load(tmp_path / "p.blunder")
        assert loaded.state.mesh is not None
        assert loaded.state.mesh.vertices.shape == (3, 3)

    def test_load_rejects_unknown_version(self, tmp_path):
        path = tmp_path / "p.blunder"
        path.write_text(json.dumps({"version": 999, "operations": [], "head": 0}))
        with pytest.raises(ValueError, match="Unsupported project file version"):
            Project.load(path)


# A test-only op that fails on apply, used to verify replay clamping.
@register
class _FailingOp(Operation):
    type_name = "_test.failing"

    def __init__(self):
        super().__init__()

    @classmethod
    def from_params(cls, params):
        return cls()

    def to_params(self):
        return {}

    def apply(self, state, ctx):
        raise RuntimeError("intentional test failure")


class TestReplayFailure:
    def test_failing_op_clamps_head(self, capsys):
        proj = _new_project_with_triangle()
        proj.append(MeshTranslateOp(dx=1.0, dy=0.0, dz=0.0))
        proj.append(MeshScaleOp(sx=2.0, sy=2.0, sz=2.0))
        # Edit op at index 1 to be a failing op type via direct list
        # injection (edit() requires same class). Use the registry path:
        bad = _FailingOp()
        bad._id = proj.operations[1].id
        proj._operations[1] = bad
        # Trigger replay via undo/redo
        proj.undo()
        proj.redo()
        proj.redo()
        # head should clamp to 1 (the failing op halts at index 1)
        assert proj.head == 1
        captured = capsys.readouterr()
        assert "failed during replay" in captured.err
