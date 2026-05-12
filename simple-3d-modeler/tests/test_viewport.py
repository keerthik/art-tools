"""Tests for viewport logic (Camera, format registry, mesh loading)."""

from pathlib import Path
from unittest.mock import patch, MagicMock, PropertyMock

import numpy as np
import pytest

from PySide6.QtCore import Qt, QPoint, QPointF, QEvent
from PySide6.QtGui import QMouseEvent, QWheelEvent, QKeyEvent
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


class TestShiftHeldAxis:
    """Holding Shift in the viewport should reveal the blue Z line plus the
    X / Y / Z labels. The on-screen visual is hard to assert without a real
    GL context, so these tests pin the underlying `_show_turntable_axis`
    flag — paintGL gates both the Z-line draw and the label draw on it."""

    def _key(self, event_type, key, modifiers=Qt.KeyboardModifier.NoModifier):
        return QKeyEvent(event_type, key, modifiers)

    def _mouse(self, event_type, pos, button, modifiers):
        return QMouseEvent(
            event_type, QPointF(pos[0], pos[1]), button, button, modifiers,
        )

    def test_axis_initially_hidden(self, qapp):
        vp = Viewport()
        assert vp._show_turntable_axis is False

    def test_shift_press_shows_axis(self, qapp):
        vp = Viewport()
        vp.keyPressEvent(self._key(
            QEvent.Type.KeyPress, Qt.Key.Key_Shift, Qt.KeyboardModifier.ShiftModifier,
        ))
        assert vp._show_turntable_axis is True

    def test_shift_release_hides_axis(self, qapp):
        vp = Viewport()
        vp.keyPressEvent(self._key(
            QEvent.Type.KeyPress, Qt.Key.Key_Shift, Qt.KeyboardModifier.ShiftModifier,
        ))
        vp.keyReleaseEvent(self._key(
            QEvent.Type.KeyRelease, Qt.Key.Key_Shift, Qt.KeyboardModifier.NoModifier,
        ))
        assert vp._show_turntable_axis is False

    def test_non_shift_key_does_not_show_axis(self, qapp):
        vp = Viewport()
        vp.keyPressEvent(self._key(QEvent.Type.KeyPress, Qt.Key.Key_A))
        assert vp._show_turntable_axis is False

    def test_turntable_drag_toggles_axis(self, qapp):
        """Shift+Right-click drag also reveals the axis (same flag, different trigger)."""
        vp = Viewport()
        press = self._mouse(
            QMouseEvent.Type.MouseButtonPress, (100, 100),
            Qt.MouseButton.RightButton, Qt.KeyboardModifier.ShiftModifier,
        )
        vp.mousePressEvent(press)
        assert vp._show_turntable_axis is True

        release = self._mouse(
            QMouseEvent.Type.MouseButtonRelease, (100, 100),
            Qt.MouseButton.RightButton, Qt.KeyboardModifier.ShiftModifier,
        )
        vp.mouseReleaseEvent(release)
        assert vp._show_turntable_axis is False

    def test_orbit_drag_does_not_show_axis(self, qapp):
        """Plain right-click drag (no Shift) is orbit, not turntable — axis stays hidden."""
        vp = Viewport()
        press = self._mouse(
            QMouseEvent.Type.MouseButtonPress, (100, 100),
            Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier,
        )
        vp.mousePressEvent(press)
        assert vp._show_turntable_axis is False

    def test_axis_labels_use_grid_extent(self, qapp):
        """The label code shares `_GRID_EXTENT` with the grid so changing the
        grid size moves the X/Y label anchors with it. Verified by reading the
        viewport source — both `_draw_grid` and `_draw_axis_labels` reference
        `self._GRID_EXTENT` rather than a private literal."""
        from pathlib import Path
        src = Path(__file__).resolve().parent.parent / "viewport.py"
        text = src.read_text()
        # _draw_grid line and _draw_axis_labels line should both pull from _GRID_EXTENT
        grid_block = text.split("def _draw_grid", 1)[1].split("def _draw_turntable_axis", 1)[0]
        labels_block = text.split("def _draw_axis_labels", 1)[1].split("def _draw_mesh", 1)[0]
        assert "self._GRID_EXTENT" in grid_block
        assert "self._GRID_EXTENT" in labels_block

    def test_paintgl_renders_when_shift_held(self, qapp):
        """When the axis flag is on, paintGL should hit `_draw_turntable_axis`
        and `_draw_axis_labels`. We mock both plus the GL state-getters so the
        method runs without a real context."""
        from unittest.mock import patch
        vp = Viewport()
        vp._show_turntable_axis = True

        with patch.object(vp, "_draw_turntable_axis") as draw_axis, \
             patch.object(vp, "_draw_axis_labels") as draw_labels, \
             patch.object(vp, "_draw_grid"), \
             patch.object(vp, "_draw_supported_formats"), \
             patch("viewport.glClear"), \
             patch("viewport.glLoadIdentity"), \
             patch("viewport.glGetDoublev", return_value=[0.0] * 16), \
             patch("viewport.glGetIntegerv", return_value=[0, 0, 100, 100]), \
             patch.object(vp.camera, "apply"):
            vp.paintGL()

        draw_axis.assert_called_once()
        draw_labels.assert_called_once()

    def test_paintgl_skips_axis_when_shift_not_held(self, qapp):
        """Without Shift, neither the Z line nor the labels should draw."""
        from unittest.mock import patch
        vp = Viewport()
        vp._show_turntable_axis = False

        with patch.object(vp, "_draw_turntable_axis") as draw_axis, \
             patch.object(vp, "_draw_axis_labels") as draw_labels, \
             patch.object(vp, "_draw_grid"), \
             patch.object(vp, "_draw_supported_formats"), \
             patch("viewport.glClear"), \
             patch("viewport.glLoadIdentity"), \
             patch.object(vp.camera, "apply"):
            vp.paintGL()

        draw_axis.assert_not_called()
        draw_labels.assert_not_called()

    def _recording_painter_class(self, captured):
        """Return a stand-in QPainter that records drawText args.

        Used to drive `_draw_axis_labels` without a live paint device. The
        real `_draw_axis_labels` does `from PySide6.QtGui import QPainter`
        inside the function, so we patch `PySide6.QtGui.QPainter` to this.
        """
        class _RecordingPainter:
            def __init__(self, *_a, **_kw):
                pass

            def setFont(self, _font):
                pass

            def setPen(self, _color):
                pass

            def fontMetrics(self):
                class _FM:
                    def horizontalAdvance(self, _text):
                        return 10

                    def ascent(self):
                        return 10
                return _FM()

            def drawText(self, x, y, text):
                captured.append((x, y, text))

            def end(self):
                pass

        return _RecordingPainter

    def test_axis_labels_overflow_when_clip_w_is_tiny(self, qapp):
        """Reproduces the runtime overflow seen on bare Shift press.

        Symptom in the app:
            viewport.py:443: RuntimeWarning: libshiboken: Overflow: Value
            1669843964486703382528 exceeds limits of type [signed] "i" (4 bytes).
                painter.drawText(int(cx - tw / 2), int(cy + fm.ascent() / 2), text)

        Cause: `to_screen()` only rejects clip[3] == 0.0 exactly. When clip[3]
        is tiny-but-nonzero (a label anchor sitting almost on the camera
        plane), NDC = clip[:3] / clip[3] balloons to ~1e21, the resulting
        pixel coordinate exceeds C int32, and shiboken refuses to pass it to
        QPainter.drawText.

        Why the existing `test_paintgl_renders_when_shift_held` misses it:
        it mocks `glGetDoublev` to all-zeros, so clip[3] == 0 and the early
        return in `to_screen` short-circuits before `drawText` is ever called.
        That hides the missing guard against tiny clip[3].
        """
        import math as _math

        vp = Viewport()

        # Modelview that places world (5, 0, 0) at eye_z = -1e-20 (just barely
        # in front of the camera). Stored column-major, the way glGetDoublev
        # delivers GL matrices.
        mv = [
            1.0, 0.0, 0.0, 0.0,        # col 0
            0.0, 1.0, 0.0, 0.0,        # col 1
            0.0, 0.0, 1.0, 0.0,        # col 2
            0.0, 0.0, -1e-20, 1.0,     # col 3 (translation)
        ]
        # Standard gluPerspective(45, 1, 0.01, 1000.0) projection, column-major.
        f = 1.0 / _math.tan(_math.radians(22.5))
        near, far = 0.01, 1000.0
        proj = [
            f, 0.0, 0.0, 0.0,                                  # col 0
            0.0, f, 0.0, 0.0,                                  # col 1
            0.0, 0.0, (far + near) / (near - far), -1.0,       # col 2
            0.0, 0.0, 2 * far * near / (near - far), 0.0,      # col 3
        ]
        viewport_dims = [0, 0, 800, 600]

        captured: list = []
        with patch("PySide6.QtGui.QPainter", self._recording_painter_class(captured)):
            vp._draw_axis_labels(mv, proj, viewport_dims)

        INT32_MAX = 2**31 - 1
        overflowed = [
            (x, y, t) for x, y, t in captured
            if abs(int(x)) > INT32_MAX or abs(int(y)) > INT32_MAX
        ]
        assert not overflowed, (
            "drawText received int32-overflow coords — shiboken will reject "
            "these at the C boundary (`Overflow: Value ... exceeds limits of "
            f"type [signed] \"i\"`). Offending calls: {overflowed}"
        )

    def test_paintgl_overflow_reaches_drawtext_on_shift(self, qapp):
        """End-to-end: paintGL with `_show_turntable_axis=True` and matrices
        that produce tiny clip[3] should propagate into a drawText call with
        int32-overflow args. This pins the full path keyPressEvent →
        update() → paintGL → _draw_axis_labels → painter.drawText.
        """
        import math as _math

        vp = Viewport()
        vp._show_turntable_axis = True

        f = 1.0 / _math.tan(_math.radians(22.5))
        near, far = 0.01, 1000.0
        mv = [
            1.0, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            0.0, 0.0, -1e-20, 1.0,
        ]
        proj = [
            f, 0.0, 0.0, 0.0,
            0.0, f, 0.0, 0.0,
            0.0, 0.0, (far + near) / (near - far), -1.0,
            0.0, 0.0, 2 * far * near / (near - far), 0.0,
        ]
        viewport_dims = [0, 0, 800, 600]

        captured: list = []
        with patch("PySide6.QtGui.QPainter", self._recording_painter_class(captured)), \
             patch.object(vp, "_draw_grid"), \
             patch.object(vp, "_draw_supported_formats"), \
             patch.object(vp, "_draw_turntable_axis"), \
             patch("viewport.glClear"), \
             patch("viewport.glLoadIdentity"), \
             patch("viewport.glGetDoublev", side_effect=[mv, proj]), \
             patch("viewport.glGetIntegerv", return_value=viewport_dims), \
             patch.object(vp.camera, "apply"):
            vp.paintGL()

        INT32_MAX = 2**31 - 1
        overflowed = [
            (x, y, t) for x, y, t in captured
            if abs(int(x)) > INT32_MAX or abs(int(y)) > INT32_MAX
        ]
        assert not overflowed, (
            "paintGL → _draw_axis_labels → drawText received int32-overflow "
            "coords. shiboken rejects this at the C boundary, leaving QPainter "
            "un-`end()`-ed (\"Cannot destroy paint device that is being "
            f"painted\"). Offending calls: {overflowed}"
        )

    def test_axis_labels_bracket_painter_with_pushpop_attrib(self, qapp):
        """QPainter on a QOpenGLWidget reconfigures GL state (lighting,
        material, depth) for its own 2D backend and does not restore it.

        Without bracketing, the lit-mesh path on subsequent paintGL calls
        runs against whatever QPainter left behind — manifesting as
        incorrect backface shading in lit mode after Shift was first held.
        The fix: wrap the painter use with
        ``glPushAttrib(GL_ALL_ATTRIB_BITS)`` / ``glPopAttrib()`` so all
        server-side enables/lighting/material/blend state get restored
        after ``painter.end()``.
        """
        vp = Viewport()

        # Identity modelview + a simple projection; chosen so to_screen
        # produces well-formed (non-overflow) coordinates and the painter
        # path actually runs to completion.
        mv = [1.0, 0.0, 0.0, 0.0,
              0.0, 1.0, 0.0, 0.0,
              0.0, 0.0, 1.0, 0.0,
              0.0, 0.0, -20.0, 1.0]
        proj = [1.0, 0.0, 0.0, 0.0,
                0.0, 1.0, 0.0, 0.0,
                0.0, 0.0, -1.0, -1.0,
                0.0, 0.0, -0.02, 0.0]
        viewport_dims = [0, 0, 800, 600]

        captured: list = []
        with patch("PySide6.QtGui.QPainter", self._recording_painter_class(captured)), \
             patch("viewport.glPushAttrib") as push, \
             patch("viewport.glPopAttrib") as pop:
            vp._draw_axis_labels(mv, proj, viewport_dims)

        from viewport import GL_ALL_ATTRIB_BITS
        push.assert_called_once_with(GL_ALL_ATTRIB_BITS)
        pop.assert_called_once_with()
