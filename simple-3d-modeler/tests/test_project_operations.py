"""Tests for individual recordable operation classes."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from FileInterfaces.base import MeshData
from Project.operations import lookup
from Project.operations.base import ApplyContext
from Project.operations.mesh_ops import (
    MeshLoadOp,
    MeshRotateOp,
    MeshScaleOp,
    MeshTranslateOp,
)
from Project.state import SceneState


FIXTURES = Path(__file__).parent / "fixtures"


def _make_triangle_state() -> SceneState:
    """Build a synthetic single-triangle MeshData for transform tests."""
    vertices = np.array([
        [0.0, 0.0, 0.0],
        [1.0, 0.0, 0.0],
        [0.0, 1.0, 0.0],
    ], dtype=np.float32)
    normals = np.array([
        [0.0, 0.0, 1.0],
        [0.0, 0.0, 1.0],
        [0.0, 0.0, 1.0],
    ], dtype=np.float32)
    faces = np.array([[0, 1, 2]], dtype=np.int32)
    return SceneState(mesh=MeshData(vertices=vertices, normals=normals, faces=faces))


class TestRegistry:
    def test_each_op_resolvable_by_type_name(self):
        for op_cls in (MeshLoadOp, MeshTranslateOp, MeshScaleOp, MeshRotateOp):
            assert lookup(op_cls.type_name) is op_cls


class TestReferencedPaths:
    def test_default_no_references(self):
        op = MeshTranslateOp(dx=1.0, dy=2.0, dz=3.0)
        assert op.referenced_paths() == []

    def test_mesh_load_returns_path(self):
        op = MeshLoadOp(path="assets/cube.fbx")
        assert op.referenced_paths() == ["assets/cube.fbx"]


class TestMeshLoadOp:
    def test_round_trip_params(self):
        op = MeshLoadOp(path="cube.fbx")
        assert op.to_params() == {"path": "cube.fbx"}
        again = MeshLoadOp.from_params(op.to_params())
        assert again.path == "cube.fbx"

    def test_apply_loads_fbx(self):
        op = MeshLoadOp(path=str(FIXTURES / "triangle.fbx"))
        state = op.apply(SceneState.empty(), ApplyContext())
        assert state.mesh is not None
        assert state.mesh.vertices.shape == (3, 3)
        assert state.mesh.faces.shape == (1, 3)

    def test_apply_resolves_relative_to_project_dir(self):
        op = MeshLoadOp(path="triangle.fbx")
        ctx = ApplyContext(project_dir=FIXTURES)
        state = op.apply(SceneState.empty(), ctx)
        assert state.mesh is not None
        assert state.mesh.vertices.shape == (3, 3)

    def test_apply_unknown_format_raises(self):
        op = MeshLoadOp(path="something.xyz")
        with pytest.raises(ValueError, match="No format support"):
            op.apply(SceneState.empty(), ApplyContext())


class TestMeshTranslateOp:
    def test_round_trip_params(self):
        op = MeshTranslateOp(dx=1.0, dy=2.0, dz=3.0)
        assert op.to_params() == {"dx": 1.0, "dy": 2.0, "dz": 3.0}
        again = MeshTranslateOp.from_params(op.to_params())
        assert (again.dx, again.dy, again.dz) == (1.0, 2.0, 3.0)

    def test_apply_offsets_vertices(self):
        state = _make_triangle_state()
        op = MeshTranslateOp(dx=5.0, dy=-1.0, dz=2.0)
        out = op.apply(state, ApplyContext())
        expected = state.mesh.vertices + np.array([5.0, -1.0, 2.0], dtype=np.float32)
        assert np.allclose(out.mesh.vertices, expected)

    def test_apply_leaves_normals_unchanged(self):
        state = _make_triangle_state()
        op = MeshTranslateOp(dx=5.0, dy=-1.0, dz=2.0)
        out = op.apply(state, ApplyContext())
        assert np.allclose(out.mesh.normals, state.mesh.normals)

    def test_apply_requires_mesh(self):
        op = MeshTranslateOp(dx=1.0, dy=0.0, dz=0.0)
        with pytest.raises(RuntimeError, match="requires a mesh"):
            op.apply(SceneState.empty(), ApplyContext())

    def test_does_not_mutate_input_state(self):
        state = _make_triangle_state()
        verts_before = state.mesh.vertices.copy()
        op = MeshTranslateOp(dx=10.0, dy=10.0, dz=10.0)
        op.apply(state, ApplyContext())
        assert np.array_equal(state.mesh.vertices, verts_before)


class TestMeshScaleOp:
    def test_round_trip_params(self):
        op = MeshScaleOp(sx=2.0, sy=0.5, sz=1.0)
        assert op.to_params() == {"sx": 2.0, "sy": 0.5, "sz": 1.0}

    def test_apply_scales_vertices_per_axis(self):
        state = _make_triangle_state()
        op = MeshScaleOp(sx=2.0, sy=3.0, sz=0.5)
        out = op.apply(state, ApplyContext())
        expected = state.mesh.vertices * np.array([2.0, 3.0, 0.5], dtype=np.float32)
        assert np.allclose(out.mesh.vertices, expected)

    def test_uniform_scale_preserves_normals(self):
        state = _make_triangle_state()
        op = MeshScaleOp(sx=4.0, sy=4.0, sz=4.0)
        out = op.apply(state, ApplyContext())
        assert np.allclose(out.mesh.normals, state.mesh.normals)

    def test_non_uniform_scale_renormalizes_normals(self):
        # Normal that points along (1, 1, 0) — non-trivially affected by xy scale
        verts = np.zeros((3, 3), dtype=np.float32)
        normals = np.tile(np.array([[1.0, 1.0, 0.0]], dtype=np.float32) / math.sqrt(2), (3, 1))
        faces = np.array([[0, 1, 2]], dtype=np.int32)
        state = SceneState(mesh=MeshData(vertices=verts, normals=normals, faces=faces))
        op = MeshScaleOp(sx=2.0, sy=1.0, sz=1.0)
        out = op.apply(state, ApplyContext())
        # Output normals must be unit length
        lengths = np.linalg.norm(out.mesh.normals, axis=1)
        assert np.allclose(lengths, 1.0, atol=1e-5)


class TestMeshRotateOp:
    def test_round_trip_params(self):
        op = MeshRotateOp(axis=(0.0, 0.0, 1.0), angle_deg=90.0)
        params = op.to_params()
        assert params == {"axis": [0.0, 0.0, 1.0], "angle_deg": 90.0}
        again = MeshRotateOp.from_params(params)
        assert again.axis == (0.0, 0.0, 1.0)
        assert again.angle_deg == 90.0

    def test_90deg_z_rotation_swaps_xy(self):
        state = _make_triangle_state()
        op = MeshRotateOp(axis=(0.0, 0.0, 1.0), angle_deg=90.0)
        out = op.apply(state, ApplyContext())
        # (1, 0, 0) -> (0, 1, 0) under +90° around Z
        rotated_x = out.mesh.vertices[1]
        assert np.allclose(rotated_x, [0.0, 1.0, 0.0], atol=1e-5)

    def test_rotate_preserves_unit_normals(self):
        state = _make_triangle_state()
        op = MeshRotateOp(axis=(1.0, 0.0, 0.0), angle_deg=37.0)
        out = op.apply(state, ApplyContext())
        lengths = np.linalg.norm(out.mesh.normals, axis=1)
        assert np.allclose(lengths, 1.0, atol=1e-5)

    def test_zero_axis_raises(self):
        state = _make_triangle_state()
        op = MeshRotateOp(axis=(0.0, 0.0, 0.0), angle_deg=45.0)
        with pytest.raises(ValueError, match="non-zero"):
            op.apply(state, ApplyContext())
