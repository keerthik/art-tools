"""Tests for viewport logic (Camera, format registry, mesh loading)."""

from pathlib import Path
from unittest.mock import patch, MagicMock

import numpy as np
import pytest

from viewport import Camera, Viewport
from FileInterfaces.base import MeshData

FIXTURES = Path(__file__).parent / "fixtures"


class TestCamera:
    def test_initial_state(self):
        cam = Camera()
        assert cam.yaw == 45.0
        assert cam.pitch == 30.0
        assert cam.distance == 5.0
        assert cam.pan_x == 0.0
        assert cam.pan_y == 0.0

    def test_orbit(self):
        cam = Camera()
        cam.orbit(20, 10)
        assert cam.yaw == 55.0
        assert cam.pitch == 35.0

    def test_orbit_clamps_pitch(self):
        cam = Camera()
        cam.orbit(0, 200)
        assert cam.pitch == 90.0
        cam.orbit(0, -400)
        assert cam.pitch == -90.0

    def test_zoom_in(self):
        cam = Camera()
        initial = cam.distance
        cam.zoom(-100)
        assert cam.distance < initial

    def test_zoom_out(self):
        cam = Camera()
        initial = cam.distance
        cam.zoom(100)
        assert cam.distance > initial

    def test_zoom_clamp_min(self):
        cam = Camera()
        cam.zoom(-100000)
        assert cam.distance >= 0.1

    def test_zoom_clamp_max(self):
        cam = Camera()
        cam.zoom(100000)
        assert cam.distance <= 500.0

    def test_pan(self):
        cam = Camera()
        cam.pan(10, 10)
        assert cam.pan_x != 0.0 or cam.pan_y != 0.0


class TestViewport:
    def test_creation(self, qapp):
        vp = Viewport()
        assert vp._mesh_data is None
        assert vp.camera is not None

    def test_supported_extensions_populated(self, qapp):
        vp = Viewport()
        assert "fbx" in vp._supported_extensions

    def test_file_filter_contains_fbx(self, qapp):
        vp = Viewport()
        assert "*.fbx" in vp._file_filter

    def test_find_support_fbx(self, qapp):
        vp = Viewport()
        support = vp._find_support("model.fbx")
        assert support is not None
        assert "fbx" in support.supported_extensions

    def test_find_support_unknown(self, qapp):
        vp = Viewport()
        assert vp._find_support("file.xyz") is None

    def test_load_mesh_sets_data(self, qapp):
        vp = Viewport()
        vp.load_mesh(str(FIXTURES / "triangle.fbx"))
        assert vp._mesh_data is not None
        assert vp._mesh_data.vertices.shape[0] > 0

    def test_load_mesh_resets_camera(self, qapp):
        vp = Viewport()
        vp.camera.orbit(50, 50)
        vp.load_mesh(str(FIXTURES / "triangle.fbx"))
        assert vp.camera.yaw == 45.0
        assert vp.camera.pitch == 30.0

    def test_load_mesh_unsupported_raises(self, qapp):
        vp = Viewport()
        with pytest.raises(ValueError, match="No format support"):
            vp.load_mesh("model.xyz")
