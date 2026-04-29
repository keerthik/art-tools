"""Tests for viewport logic (Camera, format registry, mesh loading)."""

from pathlib import Path
from unittest.mock import patch, MagicMock, PropertyMock

import numpy as np
import pytest

from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtTest import QTest

from viewport import Camera, Viewport, _quat_rotate_vec
from Core.input_manager import InputManager
from FileInterfaces.base import MeshData

FIXTURES = Path(__file__).parent / "fixtures"


class TestCamera:
    def test_initial_state(self):
        cam = Camera()
        assert abs(cam.yaw - 45.0) < 5.0
        assert abs(cam.pitch - 30.0) < 5.0
        assert cam.distance == 5.0
        assert np.allclose(cam.target, 0.0)

    def test_orbit_changes_yaw(self):
        cam = Camera()
        initial_yaw = cam.yaw
        cam.orbit(20, 0)
        assert cam.yaw != initial_yaw

    def test_orbit_changes_pitch(self):
        cam = Camera()
        initial_pitch = cam.pitch
        cam.orbit(0, 10)
        assert cam.pitch != initial_pitch

    def test_orbit_clamps_pitch(self):
        cam = Camera()
        cam.orbit(0, -500)
        assert cam.pitch <= 90.0
        cam2 = Camera()
        cam2.orbit(0, 500)
        assert cam2.pitch >= -90.0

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
        assert not np.allclose(cam.target, 0.0)

    def test_pan_right_is_perpendicular_to_forward(self):
        """Pan right should move along the camera's right vector, not forward."""
        cam = Camera()
        cam.pan(10, 0)
        # The right vector should be perpendicular to the forward direction
        right = cam._right()
        fwd = _quat_rotate_vec(cam._orientation, (0, 1, 0))
        dot = right[0]*fwd[0] + right[1]*fwd[1] + right[2]*fwd[2]
        assert abs(dot) < 1e-5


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
        default_dist = vp.camera.distance
        vp.camera.orbit(50, 50)
        vp.camera.zoom(100)
        vp.load_mesh(str(FIXTURES / "triangle.fbx"))
        assert vp.camera.distance == default_dist
        assert np.allclose(vp.camera.target, 0.0)

    def test_load_mesh_unsupported_raises(self, qapp):
        vp = Viewport()
        with pytest.raises(ValueError, match="No format support"):
            vp.load_mesh("model.xyz")

    def test_set_state_updates_mesh_data(self, qapp):
        from Project.state import SceneState
        verts = np.zeros((3, 3), dtype=np.float32)
        normals = np.zeros((3, 3), dtype=np.float32)
        normals[:, 2] = 1.0
        faces = np.array([[0, 1, 2]], dtype=np.int32)
        state = SceneState(mesh=MeshData(vertices=verts, normals=normals, faces=faces))

        vp = Viewport()
        vp.set_state(state)
        assert vp._mesh_data is state.mesh

    def test_set_state_clears_mesh_when_empty(self, qapp):
        from Project.state import SceneState
        vp = Viewport()
        vp.load_mesh(str(FIXTURES / "triangle.fbx"))
        assert vp._mesh_data is not None
        vp.set_state(SceneState.empty())
        assert vp._mesh_data is None

    def test_set_state_reset_camera_flag(self, qapp):
        from Project.state import SceneState
        vp = Viewport()
        default_dist = vp.camera.distance
        vp.camera.zoom(100)
        assert vp.camera.distance != default_dist
        vp.set_state(SceneState.empty(), reset_camera=True)
        assert vp.camera.distance == default_dist


class TestCameraTurntable:
    def test_turntable_preserves_pitch(self):
        cam = Camera()
        initial_pitch = cam.pitch
        cam.turntable(100, 0)
        assert abs(cam.pitch - initial_pitch) < 0.01

    def test_turntable_changes_yaw(self):
        cam = Camera()
        initial_yaw = cam.yaw
        cam.turntable(100, 0)
        assert abs(cam.yaw - initial_yaw) > 1.0

    def test_turntable_same_direction_as_orbit(self):
        c1 = Camera()
        c2 = Camera()
        c1.orbit(50, 0)
        c2.turntable(50, 0)
        # Both should increase yaw from 45
        assert c1.yaw > 45.0
        assert c2.yaw > 45.0


class TestKeybindingActions:
    """Verify that each keybinding correctly reaches its camera action
    by simulating mouse/key events on the Viewport widget."""

    def _make_mouse_event(self, event_type, pos, button, modifiers):
        """Create a QMouseEvent."""
        return QMouseEvent(
            event_type,
            QPointF(pos[0], pos[1]),
            button,
            button,
            modifiers,
        )

    def test_orbit_binding_moves_camera(self, qapp):
        """Right-click drag should trigger orbit (change yaw/pitch)."""
        vp = Viewport()
        initial_yaw = vp.camera.yaw
        initial_pitch = vp.camera.pitch

        # Simulate right-click press at (100, 100)
        press = self._make_mouse_event(
            QMouseEvent.Type.MouseButtonPress, (100, 100),
            Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier,
        )
        vp.mousePressEvent(press)
        assert vp._active_binding is not None
        assert vp._active_binding.command == "viewport.orbit"

        # Simulate drag to (150, 120)
        move = self._make_mouse_event(
            QMouseEvent.Type.MouseMove, (150, 120),
            Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier,
        )
        vp.mouseMoveEvent(move)

        assert vp.camera.yaw != initial_yaw or vp.camera.pitch != initial_pitch

    def test_turntable_binding_moves_camera(self, qapp):
        """Shift+Right-click drag should trigger turntable (yaw changes, pitch stays)."""
        vp = Viewport()
        initial_yaw = vp.camera.yaw
        initial_pitch = vp.camera.pitch

        press = self._make_mouse_event(
            QMouseEvent.Type.MouseButtonPress, (100, 100),
            Qt.MouseButton.RightButton, Qt.KeyboardModifier.ShiftModifier,
        )
        vp.mousePressEvent(press)
        assert vp._active_binding is not None
        assert vp._active_binding.command == "viewport.turntable"

        move = self._make_mouse_event(
            QMouseEvent.Type.MouseMove, (200, 100),
            Qt.MouseButton.RightButton, Qt.KeyboardModifier.ShiftModifier,
        )
        vp.mouseMoveEvent(move)

        assert abs(vp.camera.yaw - initial_yaw) > 1.0
        assert abs(vp.camera.pitch - initial_pitch) < 0.01

    def test_pan_binding_moves_target(self, qapp):
        """Middle-click drag should trigger pan (move camera target)."""
        vp = Viewport()

        press = self._make_mouse_event(
            QMouseEvent.Type.MouseButtonPress, (100, 100),
            Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier,
        )
        vp.mousePressEvent(press)
        assert vp._active_binding is not None
        assert vp._active_binding.command == "viewport.pan"

        move = self._make_mouse_event(
            QMouseEvent.Type.MouseMove, (150, 100),
            Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier,
        )
        vp.mouseMoveEvent(move)

        assert not np.allclose(vp.camera.target, 0.0)

    def test_zoom_binding_changes_distance(self, qapp):
        """Scroll wheel should trigger zoom (change distance)."""
        vp = Viewport()
        initial_dist = vp.camera.distance

        wheel = QWheelEvent(
            QPointF(100, 100),
            QPointF(100, 100),
            QPoint(0, 120),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        vp.wheelEvent(wheel)

        assert vp.camera.distance != initial_dist

    def test_reset_binding_resets_camera(self, qapp):
        """'R' key should reset camera to defaults via InputManager callback."""
        vp = Viewport()
        im = vp._input
        default_dist = vp.camera.distance

        # Register the reset callback as main.py does
        im.register("viewport.reset", vp.reset_camera)

        # Move camera away from default
        vp.camera.orbit(100, 50)
        vp.camera.zoom(50)

        # Fire the reset command
        im.fire("viewport.reset")

        assert abs(vp.camera.yaw - 45.0) < 5.0
        assert abs(vp.camera.pitch - 30.0) < 5.0
        assert vp.camera.distance == default_dist
