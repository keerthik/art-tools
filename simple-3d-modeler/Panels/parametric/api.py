"""Pythonic API exposed inside ``.blx`` scripts.

The runtime executes a script with ``Mesh``, ``scene``, and ``np`` (numpy)
bound in its namespace. Primitive constructors return :class:`Mesh`
wrappers around :class:`FileInterfaces.base.MeshData`; transform methods
return new wrappers (no in-place mutation), so chains compose left-to-right.

Conventions match the working draft in
``.llm/sample_parametric_script.md``:

- Y-up, right-handed coordinates.
- Cylinders extend along the Y axis, centered at the origin.
- Boxes and cubes are centered at the origin.
- Rotations in degrees by default (pass ``radians=True`` to override).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

import numpy as np

from FileInterfaces.base import MeshData


@dataclass(frozen=True)
class Mesh:
    """Immutable wrapper around :class:`MeshData` with chainable transforms."""

    data: MeshData

    # --- Primitive constructors ---

    @classmethod
    def cube(cls, size: float = 1.0) -> "Mesh":
        if not isinstance(size, (int, float)):
            raise TypeError(
                "Mesh.cube(size=) must be a number; use Mesh.box for non-uniform sizes"
            )
        return cls.box(size=(size, size, size))

    @classmethod
    def box(
        cls,
        size: float | tuple[float, float, float] | list[float] = 1.0,
    ) -> "Mesh":
        if isinstance(size, (int, float)):
            sx = sy = sz = float(size)
        else:
            if len(size) != 3:
                raise ValueError("Mesh.box(size=) tuple must have 3 elements")
            sx, sy, sz = float(size[0]), float(size[1]), float(size[2])
        return cls(_box_geometry(sx, sy, sz))

    @classmethod
    def cylinder(
        cls,
        radius: float = 1.0,
        height: float = 1.0,
        segments: int = 32,
    ) -> "Mesh":
        if segments < 3:
            raise ValueError("Mesh.cylinder requires at least 3 segments")
        return cls(_cylinder_geometry(float(radius), float(height), int(segments)))

    @classmethod
    def merge(cls, *meshes: "Mesh") -> "Mesh":
        if not meshes:
            return cls(_empty_meshdata())
        for i, m in enumerate(meshes):
            if not isinstance(m, Mesh):
                raise TypeError(
                    f"Mesh.merge: argument {i} is {type(m).__name__}, not Mesh"
                )
        verts_parts: list[np.ndarray] = []
        norms_parts: list[np.ndarray] = []
        faces_parts: list[np.ndarray] = []
        offset = 0
        for m in meshes:
            d = m.data
            verts_parts.append(d.vertices)
            norms_parts.append(d.normals)
            faces_parts.append(d.faces + offset)
            offset += len(d.vertices)
        return cls(MeshData(
            vertices=np.concatenate(verts_parts, axis=0).astype(np.float32),
            normals=np.concatenate(norms_parts, axis=0).astype(np.float32),
            faces=np.concatenate(faces_parts, axis=0).astype(np.int32),
        ))

    # --- Transforms ---

    def translate(self, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> "Mesh":
        offset = np.array([x, y, z], dtype=np.float32)
        return Mesh(MeshData(
            vertices=(self.data.vertices + offset).astype(np.float32),
            normals=self.data.normals.copy(),
            faces=self.data.faces.copy(),
        ))

    def rotate(
        self,
        x: float = 0.0,
        y: float = 0.0,
        z: float = 0.0,
        *,
        radians: bool = False,
    ) -> "Mesh":
        if not radians:
            x, y, z = math.radians(x), math.radians(y), math.radians(z)
        # Compose extrinsic X→Y→Z so v' = (R_z @ R_y @ R_x) @ v.
        R = np.eye(3, dtype=np.float32)
        if x != 0.0:
            R = _rotmat_axis((1.0, 0.0, 0.0), x) @ R
        if y != 0.0:
            R = _rotmat_axis((0.0, 1.0, 0.0), y) @ R
        if z != 0.0:
            R = _rotmat_axis((0.0, 0.0, 1.0), z) @ R
        new_verts = (self.data.vertices @ R.T).astype(np.float32)
        rotated_normals = (self.data.normals @ R.T).astype(np.float32)
        norms = np.linalg.norm(rotated_normals, axis=1, keepdims=True)
        norms = np.where(norms > 0, norms, 1.0)
        return Mesh(MeshData(
            vertices=new_verts,
            normals=(rotated_normals / norms).astype(np.float32),
            faces=self.data.faces.copy(),
        ))

    def __repr__(self) -> str:
        d = self.data
        return f"Mesh(vertices={len(d.vertices)}, faces={len(d.faces)})"


class Scene:
    """The ``scene`` object handed to a script.

    A script signals "this is what to render" by calling ``scene.set(mesh)``.
    The runtime captures whatever was last set and surfaces it to the caller.
    """

    def __init__(self, on_set: Callable[[Mesh], None] | None = None) -> None:
        self._on_set = on_set
        self._current: Mesh | None = None

    @property
    def current(self) -> Mesh | None:
        return self._current

    def set(self, mesh: Mesh) -> None:
        if not isinstance(mesh, Mesh):
            raise TypeError(
                f"scene.set expects a Mesh, got {type(mesh).__name__}"
            )
        self._current = mesh
        if self._on_set is not None:
            self._on_set(mesh)


# --- Geometry helpers ---


def _empty_meshdata() -> MeshData:
    return MeshData(
        vertices=np.zeros((0, 3), dtype=np.float32),
        normals=np.zeros((0, 3), dtype=np.float32),
        faces=np.zeros((0, 3), dtype=np.int32),
    )


def _rotmat_axis(axis: tuple[float, float, float], angle_rad: float) -> np.ndarray:
    """Rodrigues rotation matrix (3x3, float32) for an arbitrary axis."""
    ax = np.array(axis, dtype=np.float64)
    n = np.linalg.norm(ax)
    if n == 0:
        raise ValueError("Rotation axis must be non-zero")
    ax = ax / n
    c, s = math.cos(angle_rad), math.sin(angle_rad)
    x, y, z = ax
    K = np.array([
        [0.0, -z,  y],
        [z,  0.0, -x],
        [-y,   x, 0.0],
    ], dtype=np.float64)
    R = np.eye(3, dtype=np.float64) + s * K + (1.0 - c) * (K @ K)
    return R.astype(np.float32)


def _box_geometry(sx: float, sy: float, sz: float) -> MeshData:
    """Axis-aligned box centered at the origin with per-face flat normals."""
    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    corners = np.array([
        [-hx, -hy, -hz], [+hx, -hy, -hz], [+hx, +hy, -hz], [-hx, +hy, -hz],
        [-hx, -hy, +hz], [+hx, -hy, +hz], [+hx, +hy, +hz], [-hx, +hy, +hz],
    ], dtype=np.float32)

    # Each entry: (4 corner indices in CCW order viewed along +normal, normal).
    face_defs = [
        ([0, 3, 2, 1], (0.0, 0.0, -1.0)),  # -Z
        ([4, 5, 6, 7], (0.0, 0.0, +1.0)),  # +Z
        ([0, 1, 5, 4], (0.0, -1.0, 0.0)),  # -Y
        ([2, 3, 7, 6], (0.0, +1.0, 0.0)),  # +Y
        ([1, 2, 6, 5], (+1.0, 0.0, 0.0)),  # +X
        ([3, 0, 4, 7], (-1.0, 0.0, 0.0)),  # -X
    ]
    verts: list[np.ndarray] = []
    norms: list[tuple[float, float, float]] = []
    faces: list[list[int]] = []
    for corner_idxs, normal in face_defs:
        base = len(verts)
        for ci in corner_idxs:
            verts.append(corners[ci])
            norms.append(normal)
        faces.append([base, base + 1, base + 2])
        faces.append([base, base + 2, base + 3])
    return MeshData(
        vertices=np.array(verts, dtype=np.float32),
        normals=np.array(norms, dtype=np.float32),
        faces=np.array(faces, dtype=np.int32),
    )


def _cylinder_geometry(radius: float, height: float, segments: int) -> MeshData:
    """Cylinder along Y, centered at the origin (extent: -h/2..+h/2).

    Side walls use radial smooth normals; top/bottom caps use flat normals
    along ±Y. Side and cap vertices are not shared so the cap edge stays
    crisp under lighting.
    """
    half_h = height / 2.0
    angles = np.linspace(0.0, 2.0 * math.pi, segments, endpoint=False)

    verts: list[list[float]] = []
    norms: list[list[float]] = []
    faces: list[list[int]] = []

    # Side: 2 vertices per segment (bottom + top), smooth radial normals.
    for a in angles:
        cx, cz = math.cos(a), math.sin(a)
        x, z = radius * cx, radius * cz
        verts.append([x, -half_h, z]); norms.append([cx, 0.0, cz])
        verts.append([x, +half_h, z]); norms.append([cx, 0.0, cz])
    for i in range(segments):
        b0 = 2 * i
        t0 = 2 * i + 1
        j = (i + 1) % segments
        b1 = 2 * j
        t1 = 2 * j + 1
        faces.append([b0, b1, t1])
        faces.append([b0, t1, t0])

    # Top cap: separate vertices with normal +Y.
    top_center = len(verts)
    verts.append([0.0, +half_h, 0.0]); norms.append([0.0, 1.0, 0.0])
    top_ring_start = len(verts)
    for a in angles:
        verts.append([radius * math.cos(a), +half_h, radius * math.sin(a)])
        norms.append([0.0, 1.0, 0.0])
    for i in range(segments):
        a = top_ring_start + i
        b = top_ring_start + (i + 1) % segments
        faces.append([top_center, a, b])

    # Bottom cap: separate vertices with normal -Y, reversed winding.
    bot_center = len(verts)
    verts.append([0.0, -half_h, 0.0]); norms.append([0.0, -1.0, 0.0])
    bot_ring_start = len(verts)
    for a in angles:
        verts.append([radius * math.cos(a), -half_h, radius * math.sin(a)])
        norms.append([0.0, -1.0, 0.0])
    for i in range(segments):
        a = bot_ring_start + i
        b = bot_ring_start + (i + 1) % segments
        faces.append([bot_center, b, a])

    return MeshData(
        vertices=np.array(verts, dtype=np.float32),
        normals=np.array(norms, dtype=np.float32),
        faces=np.array(faces, dtype=np.int32),
    )
