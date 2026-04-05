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
    glMatrixMode, glLoadIdentity, glOrtho,
    glTranslatef, glRotatef, glScalef, glBegin, glEnd, glVertex3fv, glNormal3fv,
    glColor3f, glColor4f, glLineWidth, glRasterPos2f,
    GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT, GL_DEPTH_TEST, GL_LIGHTING,
    GL_LIGHT0, GL_TRIANGLES, GL_LINES, GL_MODELVIEW, GL_PROJECTION,
    GL_COLOR_MATERIAL, GL_NORMALIZE,
    glLightfv, GL_POSITION, GL_AMBIENT, GL_DIFFUSE, GL_SPECULAR,
    glColorMaterial, GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE,
)
from OpenGL.GLU import gluPerspective

from FileInterfaces import get_all_supports, get_supported_extensions
from FileInterfaces.base import FileFormatSupport, MeshData
from blunder_widget import BlunderMixin
from input_manager import InputManager, ParsedBinding
from preferences import PreferenceManager
from workspace import Workspace


class Camera:
    """Orbit camera with Z-up coordinate system (Unreal Engine convention).

    World axes: X = right/forward, Y = left/right, Z = up.
    The grid lies on the XY plane. Yaw orbits around Z.
    """

    def __init__(self):
        self.yaw = 45.0
        self.pitch = 30.0
        self.distance = 5.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.pan_z = 0.0

    def apply(self):
        glTranslatef(0, 0, -self.distance)
        glRotatef(self.pitch, 1, 0, 0)
        glRotatef(self.yaw, 0, 1, 0)
        glRotatef(-90, 1, 0, 0)  # Z-up world -> Y-up OpenGL
        glTranslatef(self.pan_x, self.pan_y, self.pan_z)

    def orbit(self, dx: float, dy: float):
        self.yaw += dx * 0.5
        self.pitch += dy * 0.5
        self.pitch = max(-90, min(90, self.pitch))

    def pan(self, dx: float, dy: float):
        speed = self.distance * 0.002
        yaw_rad = math.radians(self.yaw)
        pitch_rad = math.radians(self.pitch)

        # Camera-local right vector (screen horizontal -> world Z-up)
        right_x = -math.sin(yaw_rad)
        right_y = math.cos(yaw_rad)

        # Camera-local up vector (screen vertical -> world Z-up)
        up_x = -math.sin(pitch_rad) * math.cos(yaw_rad)
        up_y = -math.sin(pitch_rad) * math.sin(yaw_rad)
        up_z = math.cos(pitch_rad)

        self.pan_x += (dx * right_x + dy * up_x) * speed
        self.pan_y += (dx * right_y + dy * up_y) * speed
        self.pan_z += (dy * up_z) * speed

    def zoom(self, dy: float):
        self.distance *= 1.0 + dy * 0.005
        self.distance = max(0.1, min(500.0, self.distance))


class Viewport(BlunderMixin, QOpenGLWidget):
    """OpenGL 3D viewport with mouse orbit/pan/zoom and mesh display."""

    blunder_name = "Viewport"

    def __init__(self, input_manager: InputManager | None = None,
                 workspace: Workspace | None = None,
                 prefs: PreferenceManager | None = None, parent=None):
        QOpenGLWidget.__init__(self, parent)
        self.camera = Camera()
        self._last_mouse_pos = QPoint()
        self._active_binding: ParsedBinding | None = None
        self._mesh_data: MeshData | None = None
        self._axis_colors = True
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        # Input, workspace & preferences
        self._input = input_manager or InputManager()
        self._workspace = workspace or Workspace()
        self._prefs = prefs or PreferenceManager()

        # Build format support registry
        self._supports: list[FileFormatSupport] = get_all_supports()
        self._supported_extensions: list[str] = get_supported_extensions()
        self._file_filter = self._build_file_filter()

    def _build_file_filter(self) -> str:
        exts = " ".join(f"*.{e}" for e in self._supported_extensions)
        return f"3D Models ({exts});;All Files (*)"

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
        self.camera = Camera()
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

        glLightfv(GL_LIGHT0, GL_POSITION, [1.0, 2.0, 3.0, 0.0])
        glLightfv(GL_LIGHT0, GL_AMBIENT, [0.2, 0.2, 0.2, 1.0])
        glLightfv(GL_LIGHT0, GL_DIFFUSE, [0.8, 0.8, 0.8, 1.0])
        glLightfv(GL_LIGHT0, GL_SPECULAR, [0.3, 0.3, 0.3, 1.0])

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
        self._draw_grid()

        if self._mesh_data is not None:
            self._draw_mesh()
        else:
            self._draw_supported_formats()

    @property
    def axis_colors(self) -> bool:
        return self._axis_colors

    @axis_colors.setter
    def axis_colors(self, value: bool):
        self._axis_colors = value
        self.update()

    def _draw_grid(self):
        """Draw a reference grid on the XY plane (Z-up)."""
        glDisable(GL_LIGHTING)
        extent = 5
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

    def _draw_mesh(self):
        """Render the loaded mesh as an unlit solid."""
        md = self._mesh_data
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
        painter = QPainter(self)
        painter.setPen(QColor(150, 150, 150))
        painter.setFont(QFont("Consolas", 10))
        # QPainter y-axis is top-down; OpenGL is bottom-up
        painter.drawText(int(x), self.height() - int(y), text)
        painter.end()

    # --- Input handling ---

    _MOUSE_ACTIONS = {
        "viewport.orbit": lambda cam, dx, dy: cam.orbit(dx, dy),
        "viewport.pan": lambda cam, dx, dy: cam.pan(dx, dy),
        "viewport.zoom": lambda cam, dx, dy: cam.zoom(dy),
    }

    _COMMAND_SPEED_PREF = {
        "viewport.orbit": "rotate_speed",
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

    def mouseReleaseEvent(self, event: QMouseEvent):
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
        self._input.try_key(Qt.Key(event.key()), event.modifiers())
        super().keyPressEvent(event)
