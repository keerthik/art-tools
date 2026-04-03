"""3D OpenGL viewport with orbit/pan/zoom mouse controls and mesh loading."""

import math
import numpy as np
import trimesh

from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QFileDialog
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtGui import QMouseEvent, QWheelEvent

from OpenGL.GL import (
    glClear, glClearColor, glEnable, glViewport, glMatrixMode, glLoadIdentity,
    glTranslatef, glRotatef, glScalef, glBegin, glEnd, glVertex3fv, glNormal3fv,
    glColor3f, glColor4f, glLineWidth,
    GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT, GL_DEPTH_TEST, GL_LIGHTING,
    GL_LIGHT0, GL_TRIANGLES, GL_LINES, GL_MODELVIEW, GL_PROJECTION,
    GL_COLOR_MATERIAL, GL_NORMALIZE,
    glLightfv, GL_POSITION, GL_AMBIENT, GL_DIFFUSE, GL_SPECULAR,
    glColorMaterial, GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE,
)
from OpenGL.GLU import gluPerspective


class Camera:
    """Orbit camera controlled by mouse input."""

    def __init__(self):
        self.yaw = 45.0
        self.pitch = 30.0
        self.distance = 5.0
        self.pan_x = 0.0
        self.pan_y = 0.0

    def apply(self):
        glTranslatef(0, 0, -self.distance)
        glRotatef(self.pitch, 1, 0, 0)
        glRotatef(self.yaw, 0, 1, 0)
        glTranslatef(self.pan_x, self.pan_y, 0)

    def orbit(self, dx: float, dy: float):
        self.yaw += dx * 0.5
        self.pitch += dy * 0.5
        self.pitch = max(-90, min(90, self.pitch))

    def pan(self, dx: float, dy: float):
        speed = self.distance * 0.002
        yaw_rad = math.radians(self.yaw)
        self.pan_x += (dx * math.cos(yaw_rad) + dy * math.sin(yaw_rad)) * speed
        self.pan_y += dy * math.cos(yaw_rad) * speed

    def zoom(self, dy: float):
        self.distance *= 1.0 + dy * 0.005
        self.distance = max(0.1, min(500.0, self.distance))


class Viewport(QOpenGLWidget):
    """OpenGL 3D viewport with mouse orbit/pan/zoom and mesh display."""

    SUPPORTED_FORMATS = "3D Models (*.fbx *.obj *.gltf *.glb *.stl *.ply *.dae);;All Files (*)"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.camera = Camera()
        self._last_mouse_pos = QPoint()
        self._active_button = None
        self._mesh_vertices = None
        self._mesh_normals = None
        self._mesh_faces = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    # --- Mesh loading ---

    def load_mesh(self, filepath: str):
        """Load a 3D model file as a static mesh."""
        scene = trimesh.load(filepath, force="scene")
        if isinstance(scene, trimesh.Scene):
            mesh = scene.dump(concatenate=True)
        else:
            mesh = scene

        if not isinstance(mesh, trimesh.Trimesh):
            raise ValueError(f"Could not load a valid mesh from {filepath}")

        # Center and scale to fit viewport
        mesh.apply_translation(-mesh.centroid)
        scale = 2.0 / max(mesh.extents)
        mesh.apply_scale(scale)

        self._mesh_vertices = np.array(mesh.vertices, dtype=np.float32)
        self._mesh_normals = np.array(mesh.vertex_normals, dtype=np.float32)
        self._mesh_faces = np.array(mesh.faces, dtype=np.int32)

        self.camera = Camera()
        self.update()

    def open_file_dialog(self):
        """Show a file dialog to load a model."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Open 3D Model", "", self.SUPPORTED_FORMATS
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
        self._draw_mesh()

    def _draw_grid(self):
        """Draw a reference grid on the XZ plane."""
        glColor4f(0.35, 0.35, 0.35, 1.0)
        glLineWidth(1.0)
        glBegin(GL_LINES)
        extent = 5
        for i in range(-extent, extent + 1):
            glVertex3fv([i, 0, -extent])
            glVertex3fv([i, 0, extent])
            glVertex3fv([-extent, 0, i])
            glVertex3fv([extent, 0, i])
        glEnd()

    def _draw_mesh(self):
        """Render the loaded mesh."""
        if self._mesh_faces is None:
            return
        glColor3f(0.7, 0.7, 0.75)
        glBegin(GL_TRIANGLES)
        for face in self._mesh_faces:
            for idx in face:
                glNormal3fv(self._mesh_normals[idx])
                glVertex3fv(self._mesh_vertices[idx])
        glEnd()

    # --- Mouse controls ---

    def mousePressEvent(self, event: QMouseEvent):
        self._last_mouse_pos = event.position().toPoint()
        self._active_button = event.button()

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._active_button = None

    def mouseMoveEvent(self, event: QMouseEvent):
        pos = event.position().toPoint()
        dx = pos.x() - self._last_mouse_pos.x()
        dy = pos.y() - self._last_mouse_pos.y()
        self._last_mouse_pos = pos

        if self._active_button == Qt.MouseButton.LeftButton:
            self.camera.orbit(dx, dy)
        elif self._active_button == Qt.MouseButton.RightButton:
            self.camera.pan(dx, dy)
        elif self._active_button == Qt.MouseButton.MiddleButton:
            self.camera.zoom(dy)

        self.update()
