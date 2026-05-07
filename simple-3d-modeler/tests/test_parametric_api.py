"""Tests for ``Panels.parametric.api``: primitives, transforms, merge, scene."""

from __future__ import annotations

import math

import numpy as np
import pytest

from Panels.parametric.api import Mesh, Scene


class TestCubeAndBox:
    def test_cube_uniform_size(self):
        m = Mesh.cube(size=2.0)
        verts = m.data.vertices
        assert verts.shape[1] == 3
        # AABB of a 2.0 cube centered at origin: ±1 on every axis.
        assert np.allclose(verts.min(axis=0), [-1.0, -1.0, -1.0])
        assert np.allclose(verts.max(axis=0), [+1.0, +1.0, +1.0])

    def test_cube_default_size_one(self):
        m = Mesh.cube()
        assert np.allclose(m.data.vertices.min(axis=0), [-0.5, -0.5, -0.5])
        assert np.allclose(m.data.vertices.max(axis=0), [+0.5, +0.5, +0.5])

    def test_box_non_uniform_size(self):
        m = Mesh.box(size=(2.0, 0.1, 1.0))
        verts = m.data.vertices
        assert np.allclose(verts.min(axis=0), [-1.0, -0.05, -0.5])
        assert np.allclose(verts.max(axis=0), [+1.0, +0.05, +0.5])

    def test_box_scalar_size_matches_cube(self):
        a = Mesh.cube(size=3.0).data
        b = Mesh.box(size=3.0).data
        assert np.array_equal(a.vertices, b.vertices)
        assert np.array_equal(a.faces, b.faces)

    def test_box_has_per_face_flat_normals(self):
        m = Mesh.box(size=1.0)
        # 6 faces × 4 verts = 24 vertices; 12 triangles.
        assert m.data.vertices.shape == (24, 3)
        assert m.data.faces.shape == (12, 3)
        # Every normal must be a unit axis-aligned vector.
        unique_normals = {tuple(n) for n in m.data.normals.tolist()}
        expected = {
            (0.0, 0.0, -1.0), (0.0, 0.0, 1.0),
            (0.0, -1.0, 0.0), (0.0, 1.0, 0.0),
            (-1.0, 0.0, 0.0), (1.0, 0.0, 0.0),
        }
        assert unique_normals == expected

    def test_cube_rejects_tuple_size(self):
        with pytest.raises(TypeError):
            Mesh.cube(size=(1.0, 2.0, 3.0))  # type: ignore[arg-type]

    def test_box_rejects_wrong_length_tuple(self):
        with pytest.raises(ValueError):
            Mesh.box(size=(1.0, 2.0))  # type: ignore[arg-type]


class TestCylinder:
    def test_cylinder_aabb(self):
        m = Mesh.cylinder(radius=0.5, height=2.0, segments=32)
        verts = m.data.vertices
        # Y extent: ±1 (height/2). X/Z extent: ±0.5 (radius).
        assert math.isclose(verts[:, 1].min(), -1.0, abs_tol=1e-5)
        assert math.isclose(verts[:, 1].max(), +1.0, abs_tol=1e-5)
        assert math.isclose(np.abs(verts[:, 0]).max(), 0.5, abs_tol=1e-5)
        assert math.isclose(np.abs(verts[:, 2]).max(), 0.5, abs_tol=1e-5)

    def test_cylinder_side_vertices_on_radius(self):
        radius = 0.7
        m = Mesh.cylinder(radius=radius, height=1.0, segments=16)
        # Exclude the cap centers (only 2 verts at x=z=0).
        verts = m.data.vertices
        radial = np.sqrt(verts[:, 0] ** 2 + verts[:, 2] ** 2)
        ring = radial[radial > 1e-4]
        assert np.allclose(ring, radius, atol=1e-5)

    def test_cylinder_segment_validation(self):
        with pytest.raises(ValueError):
            Mesh.cylinder(radius=1.0, height=1.0, segments=2)


class TestTranslate:
    def test_translate_shifts_aabb(self):
        m = Mesh.cube(size=1.0).translate(x=10.0, y=-5.0, z=0.5)
        verts = m.data.vertices
        assert np.allclose(verts.min(axis=0), [9.5, -5.5, 0.0])
        assert np.allclose(verts.max(axis=0), [10.5, -4.5, 1.0])

    def test_translate_returns_new_mesh(self):
        a = Mesh.cube(size=1.0)
        b = a.translate(x=1.0)
        assert a is not b
        # Originals are not mutated.
        assert np.allclose(a.data.vertices.min(axis=0), [-0.5, -0.5, -0.5])

    def test_translate_does_not_change_normals(self):
        a = Mesh.cube(size=1.0)
        b = a.translate(x=1.0, y=2.0, z=3.0)
        assert np.array_equal(a.data.normals, b.data.normals)


class TestRotate:
    def test_rotate_z_90_swaps_x_to_y(self):
        # A cylinder is along Y; rotating 90° around Z should put it along X.
        m = Mesh.cylinder(radius=0.1, height=2.0, segments=8).rotate(z=90)
        verts = m.data.vertices
        # The new long axis is X; |X|.max() ≈ height/2; |Y|.max() ≈ radius.
        assert math.isclose(np.abs(verts[:, 0]).max(), 1.0, abs_tol=1e-5)
        assert math.isclose(np.abs(verts[:, 1]).max(), 0.1, abs_tol=1e-5)

    def test_rotate_y_360_is_identity(self):
        a = Mesh.cube(size=1.0)
        b = a.rotate(y=360.0)
        assert np.allclose(a.data.vertices, b.data.vertices, atol=1e-5)

    def test_rotate_radians_flag(self):
        deg = Mesh.cube(size=1.0).rotate(z=90)
        rad = Mesh.cube(size=1.0).rotate(z=math.pi / 2, radians=True)
        assert np.allclose(deg.data.vertices, rad.data.vertices, atol=1e-5)

    def test_rotate_preserves_unit_normals(self):
        m = Mesh.cube(size=1.0).rotate(x=37.0, y=23.0, z=11.0)
        lengths = np.linalg.norm(m.data.normals, axis=1)
        assert np.allclose(lengths, 1.0, atol=1e-5)


class TestMerge:
    def test_merge_concatenates_vertices(self):
        a = Mesh.cube(size=1.0)
        b = Mesh.cube(size=1.0).translate(x=2.0)
        m = Mesh.merge(a, b)
        assert m.data.vertices.shape[0] == a.data.vertices.shape[0] * 2
        assert m.data.faces.shape[0] == a.data.faces.shape[0] * 2

    def test_merge_remaps_face_indices(self):
        a = Mesh.cube(size=1.0)
        b = Mesh.cube(size=1.0).translate(x=2.0)
        m = Mesh.merge(a, b)
        # Second mesh's faces must reference indices ≥ len(a.vertices).
        a_count = a.data.vertices.shape[0]
        second_half_faces = m.data.faces[a.data.faces.shape[0]:]
        assert second_half_faces.min() >= a_count

    def test_merge_empty_returns_empty_mesh(self):
        m = Mesh.merge()
        assert m.data.vertices.shape == (0, 3)
        assert m.data.faces.shape == (0, 3)

    def test_merge_rejects_non_mesh(self):
        with pytest.raises(TypeError, match="not Mesh"):
            Mesh.merge(Mesh.cube(), "oops")  # type: ignore[arg-type]


class TestScene:
    def test_scene_records_last_set(self):
        scene = Scene()
        m = Mesh.cube(size=1.0)
        scene.set(m)
        assert scene.current is m

    def test_scene_calls_callback(self):
        captured: list[Mesh] = []
        scene = Scene(on_set=captured.append)
        m = Mesh.cube(size=1.0)
        scene.set(m)
        assert captured == [m]

    def test_scene_rejects_non_mesh(self):
        scene = Scene()
        with pytest.raises(TypeError):
            scene.set("not a mesh")  # type: ignore[arg-type]
