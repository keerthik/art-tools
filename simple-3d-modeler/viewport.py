"""3D OpenGL viewport with orbit/pan/zoom mouse controls and mesh loading."""

import math
from pathlib import Path

import numpy as np

from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QFileDialog
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtGui import QMouseEvent, QWheelEvent

from OpenGL.GL import (
    glClear, glClearColor, glEnable, glDisable, glViewport,
    glMatrixMode, glLoadIdentity, glOrtho, glMultMatrixf,
    glTranslatef, glRotatef, glScalef, glBegin, glEnd, glVertex3fv, glNormal3fv,
    glColor3f, glColor4f, glLineWidth, glRasterPos2f,
    glGetDoublev, glGetIntegerv,
    glPushAttrib, glPopAttrib, GL_ALL_ATTRIB_BITS,
    GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT, GL_DEPTH_TEST, GL_LIGHTING,
    GL_LIGHT0, GL_TRIANGLES, GL_LINES, GL_MODELVIEW, GL_PROJECTION,
    GL_MODELVIEW_MATRIX, GL_PROJECTION_MATRIX, GL_VIEWPORT,
    GL_COLOR_MATERIAL, GL_NORMALIZE,
    glLightfv, GL_POSITION, GL_AMBIENT, GL_DIFFUSE, GL_SPECULAR,
    glColorMaterial, GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE,
)
from OpenGL.GLU import gluPerspective

from FileInterfaces import get_all_supports, get_supported_extensions
from FileInterfaces.base import FileFormatSupport, MeshData
from Core.input_manager import InputManager, ParsedBinding
from Core.preferences import PreferenceManager
from Panels.panel_base import BlunderMixin
from Project.state import SceneState
from workspace import Workspace


def _quat_mul(a, b):
    """Multiply two quaternions (w, x, y, z)."""
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    )


def _quat_from_axis_angle(axis, angle_deg):
    """Create a quaternion (w, x, y, z) from an axis and angle in degrees."""
    half = math.radians(angle_deg) * 0.5
    s = math.sin(half)
    c = math.cos(half)
    return (c, axis[0] * s, axis[1] * s, axis[2] * s)


def _quat_conjugate(q):
    return (q[0], -q[1], -q[2], -q[3])


def _quat_rotate_vec(q, v):
    """Rotate a 3D vector by a quaternion."""
    qv = (0.0, v[0], v[1], v[2])
    r = _quat_mul(_quat_mul(q, qv), _quat_conjugate(q))
    return (r[1], r[2], r[3])


def _quat_to_matrix4(q):
    """Convert quaternion to a 4x4 rotation matrix (column-major for OpenGL)."""
    w, x, y, z = q
    return [
        1 - 2*(y*y + z*z),  2*(x*y + w*z),      2*(x*z - w*y),      0,
        2*(x*y - w*z),      1 - 2*(x*x + z*z),  2*(y*z + w*x),      0,
        2*(x*z + w*y),      2*(y*z - w*x),      1 - 2*(x*x + y*y),  0,
        0,                  0,                  0,                  1,
    ]


class Camera:
    """Orbit camera with Z-up coordinate system (Unreal Engine convention).

    Uses quaternions internally for orientation to avoid gimbal lock and
    ensure pan/orbit vectors are always correct.

    World axes: X = forward, Y = right, Z = up.
    The grid lies on the XY plane.
    """

    # Z-up to Y-up conversion (rotate -90° around X)
    _ZUP_TO_YUP = _quat_from_axis_angle((1, 0, 0), -90)

    def __init__(self, position=(0.0, 0.0, 0.0), rotation=(45.0, 30.0, 0.0), distance=5.0):
        """Create a camera.

        Args:
            position: Target point (x, y, z) in world Z-up space.
            rotation: Euler angles (yaw, pitch, roll) in degrees.
            distance: Distance from target.
        """
        self.distance = float(distance)
        self.target = np.array(position, dtype=np.float64)

        yaw, pitch, _roll = rotation
        self._orientation = (1.0, 0.0, 0.0, 0.0)  # identity
        self.orbit(yaw * 2, 0)     # yaw (dx * 0.5 = yaw°)
        self.orbit(0, -pitch * 2)  # pitch (dy * 0.5 = pitch°)

    @property
    def yaw(self) -> float:
        """Extract approximate yaw (degrees). 0 = looking along +Y."""
        fwd = _quat_rotate_vec(self._orientation, (0, 1, 0))
        return math.degrees(math.atan2(fwd[0], fwd[1]))

    @property
    def pitch(self) -> float:
        """Extract approximate pitch (degrees). Positive = elevated above horizon."""
        fwd = _quat_rotate_vec(self._orientation, (0, 1, 0))
        horiz = math.sqrt(fwd[0]**2 + fwd[1]**2)
        return math.degrees(math.atan2(-fwd[2], horiz))

    def apply(self):
        # Compose: pull back, then camera orientation, then Z-up→Y-up, then translate to target
        glTranslatef(0, 0, -self.distance)

        # Camera orientation converted to GL Y-up space
        gl_quat = _quat_mul(self._orientation, self._ZUP_TO_YUP)
        # We need the inverse (conjugate) since this is a view matrix
        view_rot = _quat_conjugate(gl_quat)
        glMultMatrixf(_quat_to_matrix4(view_rot))

        glTranslatef(self.target[0], self.target[1], self.target[2])

    def _right(self):
        """Camera-local right vector in world Z-up space."""
        return _quat_rotate_vec(self._orientation, (1, 0, 0))

    def _up(self):
        """Camera-local up vector in world Z-up space."""
        return _quat_rotate_vec(self._orientation, (0, 0, 1))

    def orbit(self, dx: float, dy: float):
        # Yaw: always rotate around world Z (up)
        yaw_q = _quat_from_axis_angle((0, 0, 1), -dx * 0.5)
        self._orientation = _quat_mul(self._orientation, yaw_q)

        # Pitch: rotate around camera-local right axis, clamped
        current_pitch = self.pitch
        pitch_delta = dy * 0.5
        new_pitch = current_pitch - pitch_delta
        if new_pitch > 89.0:
            pitch_delta = current_pitch - 89.0
        elif new_pitch < -89.0:
            pitch_delta = current_pitch + 89.0

        right = self._right()
        pitch_q = _quat_from_axis_angle(right, pitch_delta)
        self._orientation = _quat_mul(pitch_q, self._orientation)

        # Renormalize to prevent drift
        n = math.sqrt(sum(c*c for c in self._orientation))
        self._orientation = tuple(c / n for c in self._orientation)

    def pan(self, dx: float, dy: float):
        speed = self.distance * 0.002
        right = self._right()
        up = self._up()

        self.target[0] += (dx * right[0] + dy * up[0]) * speed
        self.target[1] += (dx * right[1] + dy * up[1]) * speed
        self.target[2] += (dx * right[2] + dy * up[2]) * speed

    def zoom(self, dy: float):
        self.distance *= 1.0 + dy * 0.005
        self.distance = max(0.1, min(500.0, self.distance))

    def turntable(self, dx: float, dy: float):
        """Rotate around world Z axis only, maintaining current pitch/height.

        Decomposes orientation into yaw (around Z) and residual (pitch),
        adjusts only the yaw, then recomposes. This guarantees pitch is
        exactly preserved regardless of the current orientation.
        """
        # Extract current yaw and pitch
        current_yaw = math.radians(self.yaw)
        current_pitch = math.radians(self.pitch)

        # Apply delta to yaw only
        delta_deg = dx * 0.5
        new_yaw = current_yaw + math.radians(delta_deg)

        # Rebuild orientation from scratch: yaw then pitch
        self._orientation = (1.0, 0.0, 0.0, 0.0)
        if new_yaw != 0:
            yaw_q = _quat_from_axis_angle((0, 0, 1), -math.degrees(new_yaw))
            self._orientation = _quat_mul(self._orientation, yaw_q)
        if current_pitch != 0:
            right = self._right()
            pitch_q = _quat_from_axis_angle(right, -math.degrees(current_pitch))
            self._orientation = _quat_mul(pitch_q, self._orientation)

        # Renormalize
        n = math.sqrt(sum(c*c for c in self._orientation))
        self._orientation = tuple(c / n for c in self._orientation)


class Viewport(BlunderMixin, QOpenGLWidget):
    """OpenGL 3D viewport with mouse orbit/pan/zoom and mesh display."""

    blunder_name = "Viewport"

    _GRID_EXTENT = 5

    def __init__(self, input_manager: InputManager | None = None,
                 workspace: Workspace | None = None,
                 prefs: PreferenceManager | None = None, parent=None):
        QOpenGLWidget.__init__(self, parent)
        self.camera = None  # set by _make_camera below
        self._last_mouse_pos = QPoint()
        self._active_binding: ParsedBinding | None = None
        self._mesh_data: MeshData | None = None
        self._axis_colors = True
        self._lit = False
        self._show_turntable_axis = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        # Input, workspace & preferences
        self._input = input_manager or InputManager()
        self._workspace = workspace or Workspace()
        self._prefs = prefs or PreferenceManager()
        self.camera = self._make_camera()

        # Build format support registry
        self._supports: list[FileFormatSupport] = get_all_supports()
        self._supported_extensions: list[str] = get_supported_extensions()
        self._file_filter = self._build_file_filter()

    def _build_file_filter(self) -> str:
        exts = " ".join(f"*.{e}" for e in self._supported_extensions)
        return f"3D Models ({exts});;All Files (*)"

    def _make_camera(self) -> Camera:
        """Create a Camera from the default_camera preference."""
        cfg = self._prefs.default_camera
        return Camera(
            position=cfg.get("position", [0, 0, 0]),
            rotation=cfg.get("rotation", [45, 30, 0]),
            distance=cfg.get("distance", 5.0),
        )

    def reset_camera(self):
        """Reset the camera to the default orientation and position."""
        self.camera = self._make_camera()
        self.update()

    def set_state(self, state: SceneState, reset_camera: bool = False) -> None:
        """Render *state*. Project replay calls this after every mutation."""
        self._mesh_data = state.mesh
        if reset_camera:
            self.camera = self._make_camera()
        self.update()

    # --- Mesh loading ---

    def _find_support(self, filepath: str) -> FileFormatSupport | None:
        ext = Path(filepath).suffix.lstrip(".").lower()
        for support in self._supports:
            if ext in support.supported_extensions:
                return support
        return None

    def load_mesh(self, filepath: str):
        """Load a 3D model file via the matching FileFormatSupport."""
        support = self._find_support(filepath)
        if support is None:
            raise ValueError(f"No format support for: {filepath}")
        self._mesh_data = support.load(filepath)
        self._workspace.last_file = filepath
        self._workspace.last_folder = str(Path(filepath).parent)
        self._workspace.save()
        self.camera = self._make_camera()
        self.update()

    def open_file_dialog(self):
        """Show a file dialog to load a model."""
        start_dir = self._workspace.last_folder or ""
        path, _ = QFileDialog.getOpenFileName(
            self, "Open 3D Model", start_dir, self._file_filter
        )
        if path:
            self.load_mesh(path)

    # --- OpenGL ---

    def initializeGL(self):
        glClearColor(0.18, 0.18, 0.20, 1.0)
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glEnable(GL_COLOR_MATERIAL)
        glEnable(GL_NORMALIZE)
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)

        # Soft lighting: high ambient, moderate diffuse, no specular
        glLightfv(GL_LIGHT0, GL_POSITION, [0.5, 0.5, 1.0, 0.0])
        glLightfv(GL_LIGHT0, GL_AMBIENT, [0.45, 0.45, 0.45, 1.0])
        glLightfv(GL_LIGHT0, GL_DIFFUSE, [0.5, 0.5, 0.5, 1.0])
        glLightfv(GL_LIGHT0, GL_SPECULAR, [0.0, 0.0, 0.0, 1.0])

    def resizeGL(self, w, h):
        glViewport(0, 0, w, h)
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        aspect = w / max(h, 1)
        gluPerspective(45.0, aspect, 0.01, 1000.0)
        glMatrixMode(GL_MODELVIEW)

    def paintGL(self):
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glLoadIdentity()
        self.camera.apply()

        # Capture matrices while modelview reflects the camera, so axis
        # labels can project world positions to screen coords at the end.
        label_matrices = None
        if self._show_turntable_axis:
            label_matrices = (
                glGetDoublev(GL_MODELVIEW_MATRIX),
                glGetDoublev(GL_PROJECTION_MATRIX),
                glGetIntegerv(GL_VIEWPORT),
            )

        self._draw_grid()

        if self._show_turntable_axis:
            self._draw_turntable_axis()

        if self._mesh_data is not None:
            self._draw_mesh()
        else:
            self._draw_supported_formats()

        if label_matrices is not None:
            self._draw_axis_labels(*label_matrices)

    @property
    def axis_colors(self) -> bool:
        return self._axis_colors

    @axis_colors.setter
    def axis_colors(self, value: bool):
        self._axis_colors = value
        self.update()

    @property
    def lit(self) -> bool:
        return self._lit

    @lit.setter
    def lit(self, value: bool):
        self._lit = value
        self.update()

    def _draw_grid(self):
        """Draw a reference grid on the XY plane (Z-up)."""
        glDisable(GL_LIGHTING)
        extent = self._GRID_EXTENT
        glLineWidth(1.0)
        glBegin(GL_LINES)
        for i in range(-extent, extent + 1):
            # Lines parallel to Y axis (X = i)
            if self._axis_colors and (i == -extent or i == extent):
                glColor4f(0.8, 0.2, 0.2, 1.0)  # Red for X-axis edges
            else:
                glColor4f(0.35, 0.35, 0.35, 1.0)
            glVertex3fv([i, -extent, 0])
            glVertex3fv([i, extent, 0])

            # Lines parallel to X axis (Y = i)
            if self._axis_colors and (i == -extent or i == extent):
                glColor4f(0.2, 0.8, 0.2, 1.0)  # Green for Y-axis edges
            else:
                glColor4f(0.35, 0.35, 0.35, 1.0)
            glVertex3fv([-extent, i, 0])
            glVertex3fv([extent, i, 0])
        glEnd()
        glEnable(GL_LIGHTING)

    def _draw_turntable_axis(self):
        """Draw a blue vertical line through the origin along +Z."""
        glDisable(GL_LIGHTING)
        glColor4f(0.3, 0.4, 1.0, 1.0)
        glLineWidth(2.0)
        glBegin(GL_LINES)
        glVertex3fv([0, 0, -50])
        glVertex3fv([0, 0, 50])
        glEnd()
        glLineWidth(1.0)
        glEnable(GL_LIGHTING)

    def _draw_axis_labels(self, modelview, projection, viewport):
        """Render 'X', 'Y', 'Z' labels in axis colors. X tracks the midpoint of a
        red grid edge-line, Y tracks the midpoint of a green grid edge-line, Z
        stays at the window center.
        """
        from PySide6.QtGui import QPainter, QFont, QColor

        red = QColor(204, 51, 51)
        green = QColor(51, 204, 51)
        blue = QColor(102, 128, 255)

        # World-space midpoints of the colored grid edge-lines. The grid sits on
        # z=0, so each midpoint is fully described by its (world x, world y).
        extent = self._GRID_EXTENT
        xx, xy = extent, 0   # red edge at x=+extent, midpoint y=0
        yx, yy = 0, extent   # green edge at y=+extent, midpoint x=0

        # OpenGL stores matrices column-major; reshape with order='F' so
        # numpy multiplication matches the GL convention: clip = P · MV · v.
        mv = np.array(modelview, dtype=np.float64).reshape(4, 4, order="F")
        proj = np.array(projection, dtype=np.float64).reshape(4, 4, order="F")
        vx, vy, vw, vh = viewport

        w = self.width()
        h = self.height()

        def to_screen(wx, wy, wz):
            """Project a world point to widget pixel coords (x right, y down)."""
            clip = proj @ (mv @ np.array([wx, wy, wz, 1.0]))
            cw = clip[3]
            # Standard clip-space frustum depth test: visible iff cw > 0 and
            # -cw <= clip[2] <= cw. Without this, a point at/just past the
            # camera plane produces NDC values that overflow C int32 inside
            # QPainter.drawText.
            if cw <= 0 or clip[2] < -cw or clip[2] > cw:
                return None
            ndc = clip[:3] / cw
            sx = (ndc[0] * 0.5 + 0.5) * vw + vx
            sy = (ndc[1] * 0.5 + 0.5) * vh + vy
            return sx, h - sy  # flip GL bottom-up to widget top-down

        # QPainter on a QOpenGLWidget reconfigures lighting/material/depth
        # state for its 2D backend and doesn't restore it. Bracket with
        # glPushAttrib/glPopAttrib so the next paintGL pass sees the same
        # state we set up in initializeGL — without this, lit-mesh shading
        # breaks the first time Shift is held.
        glPushAttrib(GL_ALL_ATTRIB_BITS)
        painter = QPainter(self)
        try:
            painter.setFont(QFont("Consolas", 14, QFont.Weight.Bold))
            fm = painter.fontMetrics()

            def draw(text, color, cx, cy):
                painter.setPen(color)
                tw = fm.horizontalAdvance(text)
                painter.drawText(int(cx - tw / 2), int(cy + fm.ascent() / 2), text)

            x_screen = to_screen(xx, xy, 0)
            if x_screen is not None:
                draw("X", red, *x_screen)
            y_screen = to_screen(yx, yy, 0)
            if y_screen is not None:
                draw("Y", green, *y_screen)
            draw("Z", blue, w / 2, h / 2)
        finally:
            painter.end()
            glPopAttrib()

    def _draw_mesh(self):
        """Render the loaded mesh, lit or unlit depending on the toggle."""
        md = self._mesh_data
        if self._lit:
            glEnable(GL_LIGHTING)
            glColor3f(0.7, 0.7, 0.75)
            glBegin(GL_TRIANGLES)
            for face in md.faces:
                for idx in face:
                    glNormal3fv(md.normals[idx])
                    glVertex3fv(md.vertices[idx])
            glEnd()
        else:
            glDisable(GL_LIGHTING)
            glColor3f(0.7, 0.7, 0.75)
            glBegin(GL_TRIANGLES)
            for face in md.faces:
                for idx in face:
                    glVertex3fv(md.vertices[idx])
            glEnd()
            glEnable(GL_LIGHTING)

    def _draw_supported_formats(self):
        """Draw supported file format list as 2D text overlay."""
        w, h = self.width(), self.height()

        # Switch to 2D orthographic projection
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        glOrtho(0, w, 0, h, -1, 1)
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()
        glDisable(GL_LIGHTING)
        glDisable(GL_DEPTH_TEST)

        lines = ["Supported file formats:"] + [f"  .{e}" for e in self._supported_extensions]
        x = 16
        y = h - 30
        glColor3f(0.6, 0.6, 0.6)
        for line in lines:
            self._render_text(x, y, line)
            y -= 18

        # Restore 3D state
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_LIGHTING)
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        aspect = w / max(h, 1)
        gluPerspective(45.0, aspect, 0.01, 1000.0)
        glMatrixMode(GL_MODELVIEW)

    def _render_text(self, x: float, y: float, text: str):
        """Render a string using QPainter-based bitmap fallback."""
        from PySide6.QtGui import QPainter, QFont, QColor
        # Same rationale as _draw_axis_labels: QPainter clobbers
        # fixed-function GL state; restore it so later paint passes are
        # unaffected.
        glPushAttrib(GL_ALL_ATTRIB_BITS)
        painter = QPainter(self)
        try:
            painter.setPen(QColor(150, 150, 150))
            painter.setFont(QFont("Consolas", 10))
            # QPainter y-axis is top-down; OpenGL is bottom-up
            painter.drawText(int(x), self.height() - int(y), text)
        finally:
            painter.end()
            glPopAttrib()

    # --- Input handling ---

    _MOUSE_ACTIONS = {
        "viewport.orbit": lambda cam, dx, dy: cam.orbit(dx, dy),
        "viewport.turntable": lambda cam, dx, dy: cam.turntable(dx, dy),
        "viewport.pan": lambda cam, dx, dy: cam.pan(dx, dy),
        "viewport.zoom": lambda cam, dx, dy: cam.zoom(dy),
    }

    _COMMAND_SPEED_PREF = {
        "viewport.orbit": "rotate_speed",
        "viewport.turntable": "rotate_speed",
        "viewport.pan": "pan_speed",
        "viewport.zoom": "zoom_speed",
    }

    def _speed_for(self, command: str) -> float:
        pref_key = self._COMMAND_SPEED_PREF.get(command)
        return float(self._prefs.get(pref_key, 1.0)) if pref_key else 1.0

    def mousePressEvent(self, event: QMouseEvent):
        self._last_mouse_pos = event.position().toPoint()
        self._active_binding = self._input.binding_for_mouse(
            event.button(), event.modifiers()
        )
        if self._active_binding and self._active_binding.command == "viewport.turntable":
            self._show_turntable_axis = True
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._active_binding and self._active_binding.command == "viewport.turntable":
            self._show_turntable_axis = False
            self.update()
        self._active_binding = None

    def mouseMoveEvent(self, event: QMouseEvent):
        pos = event.position().toPoint()
        dx = pos.x() - self._last_mouse_pos.x()
        dy = pos.y() - self._last_mouse_pos.y()
        self._last_mouse_pos = pos

        if self._active_binding is None:
            return

        action = self._MOUSE_ACTIONS.get(self._active_binding.command)
        if action:
            speed = self._speed_for(self._active_binding.command)
            sx = dx * speed if self._active_binding.uses_mouse_x else 0
            sy = dy * speed if self._active_binding.uses_mouse_y else 0
            action(self.camera, sx, sy)
            self.update()

    def wheelEvent(self, event: QWheelEvent):
        binding = self._input.binding_for_scroll(event.modifiers())
        if binding is None:
            return

        action = self._MOUSE_ACTIONS.get(binding.command)
        if action:
            speed = self._speed_for(binding.command)
            delta = event.angleDelta()
            sx = delta.x() / 120.0 * speed if binding.uses_scroll_x else 0
            sy = delta.y() / 120.0 * speed if binding.uses_scroll_y else 0
            action(self.camera, sx, sy)
            self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Shift:
            self._show_turntable_axis = True
            self.update()
        self._input.try_key(Qt.Key(event.key()), event.modifiers())
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key.Key_Shift:
            self._show_turntable_axis = False
            self.update()
        super().keyReleaseEvent(event)
