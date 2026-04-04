"""Tests for FBX file format loading via FbxSupport."""

from pathlib import Path

import numpy as np
import pytest

from FileInterfaces.fbx_support import FbxSupport
from FileInterfaces.base import MeshData

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fbx_support():
    return FbxSupport()


class TestFbxSupport:
    def test_supported_extensions(self):
        assert FbxSupport.supported_extensions == ["fbx"]

    def test_load_returns_mesh_data(self, fbx_support):
        result = fbx_support.load(str(FIXTURES / "triangle.fbx"))
        assert isinstance(result, MeshData)

    def test_load_triangle_vertex_count(self, fbx_support):
        result = fbx_support.load(str(FIXTURES / "triangle.fbx"))
        assert result.vertices.shape == (3, 3)

    def test_load_triangle_face_count(self, fbx_support):
        result = fbx_support.load(str(FIXTURES / "triangle.fbx"))
        assert result.faces.shape == (1, 3)

    def test_load_triangle_normals_shape(self, fbx_support):
        result = fbx_support.load(str(FIXTURES / "triangle.fbx"))
        assert result.normals.shape == result.vertices.shape

    def test_load_triangle_normals_unit_length(self, fbx_support):
        result = fbx_support.load(str(FIXTURES / "triangle.fbx"))
        for face in result.faces:
            normal = result.normals[face[0]]
            length = np.linalg.norm(normal)
            assert abs(length - 1.0) < 1e-5

    def test_load_centered(self, fbx_support):
        result = fbx_support.load(str(FIXTURES / "triangle.fbx"))
        centroid = (result.vertices.max(axis=0) + result.vertices.min(axis=0)) / 2
        assert np.allclose(centroid, 0.0, atol=1e-5)

    def test_load_normalized_scale(self, fbx_support):
        result = fbx_support.load(str(FIXTURES / "triangle.fbx"))
        extent = result.vertices.max(axis=0) - result.vertices.min(axis=0)
        assert abs(extent.max() - 2.0) < 1e-5

    def test_load_dtypes(self, fbx_support):
        result = fbx_support.load(str(FIXTURES / "triangle.fbx"))
        assert result.vertices.dtype == np.float32
        assert result.normals.dtype == np.float32
        assert result.faces.dtype == np.int32

    def test_load_nonexistent_file(self, fbx_support):
        with pytest.raises(Exception):
            fbx_support.load("nonexistent.fbx")
