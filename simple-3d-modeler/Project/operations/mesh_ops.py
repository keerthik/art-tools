"""Recordable mesh operations.

Each class here corresponds to an entry under the ``mesh`` group in
``assets/defaults/operations.json`` and registers itself with the operation
registry on import.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from FileInterfaces import get_all_supports
from FileInterfaces.base import FileFormatSupport, MeshData
from Project.operations.base import ApplyContext, Operation
from Project.operations.registry import register
from Project.state import SceneState


def _find_support(filepath: str) -> FileFormatSupport | None:
    ext = Path(filepath).suffix.lstrip(".").lower()
    for support in get_all_supports():
        if ext in support.supported_extensions:
            return support
    return None


def _resolve_path(path_str: str, ctx: ApplyContext) -> Path:
    p = Path(path_str)
    if not p.is_absolute() and ctx.project_dir is not None:
        return (ctx.project_dir / p).resolve()
    return p


def _require_mesh(state: SceneState, type_name: str) -> MeshData:
    if state.mesh is None:
        raise RuntimeError(f"{type_name} requires a mesh in the current scene")
    return state.mesh


@register
class MeshLoadOp(Operation):
    type_name = "mesh.load"

    def __init__(self, path: str):
        super().__init__()
        self.path = path

    @classmethod
    def from_params(cls, params: dict) -> "MeshLoadOp":
        return cls(path=str(params["path"]))

    def to_params(self) -> dict:
        return {"path": self.path}

    def apply(self, state: SceneState, ctx: ApplyContext) -> SceneState:
        resolved = _resolve_path(self.path, ctx)
        support = _find_support(str(resolved))
        if support is None:
            raise ValueError(f"No format support for: {resolved}")
        mesh = support.load(str(resolved))
        return state.with_mesh(mesh)

    def describe(self) -> str:
        return f"Load mesh: {self.path}"

    def referenced_paths(self) -> list[str]:
        return [self.path]


@register
class MeshTranslateOp(Operation):
    type_name = "mesh.translate"

    def __init__(self, dx: float, dy: float, dz: float):
        super().__init__()
        self.dx = float(dx)
        self.dy = float(dy)
        self.dz = float(dz)

    @classmethod
    def from_params(cls, params: dict) -> "MeshTranslateOp":
        return cls(dx=params["dx"], dy=params["dy"], dz=params["dz"])

    def to_params(self) -> dict:
        return {"dx": self.dx, "dy": self.dy, "dz": self.dz}

    def apply(self, state: SceneState, ctx: ApplyContext) -> SceneState:
        mesh = _require_mesh(state, self.type_name)
        offset = np.array([self.dx, self.dy, self.dz], dtype=np.float32)
        new_verts = (mesh.vertices + offset).astype(np.float32)
        return state.with_mesh(MeshData(
            vertices=new_verts,
            normals=mesh.normals.copy(),
            faces=mesh.faces.copy(),
        ))

    def describe(self) -> str:
        return f"Translate ({self.dx:g}, {self.dy:g}, {self.dz:g})"


@register
class MeshScaleOp(Operation):
    type_name = "mesh.scale"

    def __init__(self, sx: float, sy: float, sz: float):
        super().__init__()
        self.sx = float(sx)
        self.sy = float(sy)
        self.sz = float(sz)

    @classmethod
    def from_params(cls, params: dict) -> "MeshScaleOp":
        return cls(sx=params["sx"], sy=params["sy"], sz=params["sz"])

    def to_params(self) -> dict:
        return {"sx": self.sx, "sy": self.sy, "sz": self.sz}

    def apply(self, state: SceneState, ctx: ApplyContext) -> SceneState:
        mesh = _require_mesh(state, self.type_name)
        scale = np.array([self.sx, self.sy, self.sz], dtype=np.float32)
        new_verts = (mesh.vertices * scale).astype(np.float32)
        # Correct normal transform under non-uniform scale: n' = normalize(n / s)
        inv = np.where(scale != 0, 1.0 / scale, 0.0).astype(np.float32)
        scaled_normals = mesh.normals * inv
        norms = np.linalg.norm(scaled_normals, axis=1, keepdims=True)
        norms = np.where(norms > 0, norms, 1.0)
        new_normals = (scaled_normals / norms).astype(np.float32)
        return state.with_mesh(MeshData(
            vertices=new_verts,
            normals=new_normals,
            faces=mesh.faces.copy(),
        ))

    def describe(self) -> str:
        return f"Scale ({self.sx:g}, {self.sy:g}, {self.sz:g})"


def _rotation_matrix(axis: tuple[float, float, float], angle_deg: float) -> np.ndarray:
    """Right-handed rotation matrix (3x3, float32) using Rodrigues' formula."""
    ax = np.array(axis, dtype=np.float64)
    n = np.linalg.norm(ax)
    if n == 0:
        raise ValueError("Rotation axis must be non-zero")
    ax = ax / n
    theta = math.radians(angle_deg)
    c, s = math.cos(theta), math.sin(theta)
    x, y, z = ax
    K = np.array([
        [0, -z,  y],
        [z,  0, -x],
        [-y, x,  0],
    ], dtype=np.float64)
    R = np.eye(3, dtype=np.float64) + s * K + (1 - c) * (K @ K)
    return R.astype(np.float32)


@register
class MeshRotateOp(Operation):
    type_name = "mesh.rotate"

    def __init__(self, axis: tuple[float, float, float], angle_deg: float):
        super().__init__()
        self.axis = (float(axis[0]), float(axis[1]), float(axis[2]))
        self.angle_deg = float(angle_deg)

    @classmethod
    def from_params(cls, params: dict) -> "MeshRotateOp":
        ax = params["axis"]
        return cls(axis=(ax[0], ax[1], ax[2]), angle_deg=params["angle_deg"])

    def to_params(self) -> dict:
        return {"axis": list(self.axis), "angle_deg": self.angle_deg}

    def apply(self, state: SceneState, ctx: ApplyContext) -> SceneState:
        mesh = _require_mesh(state, self.type_name)
        R = _rotation_matrix(self.axis, self.angle_deg)
        new_verts = (mesh.vertices @ R.T).astype(np.float32)
        new_normals = (mesh.normals @ R.T).astype(np.float32)
        # Rotation preserves unit length; renormalize defensively
        norms = np.linalg.norm(new_normals, axis=1, keepdims=True)
        norms = np.where(norms > 0, norms, 1.0)
        new_normals = (new_normals / norms).astype(np.float32)
        return state.with_mesh(MeshData(
            vertices=new_verts,
            normals=new_normals,
            faces=mesh.faces.copy(),
        ))

    def describe(self) -> str:
        return f"Rotate {self.angle_deg:g}° around {self.axis}"
