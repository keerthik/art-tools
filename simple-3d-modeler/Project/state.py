"""Scene state — the value threaded through operation replay.

Operations consume a ``SceneState`` and return a new one; the project never
mutates state in place. v1 holds a single optional ``MeshData``; future
extensions may add named multi-mesh entries, materials, etc.
"""

from __future__ import annotations

from dataclasses import dataclass

from FileInterfaces.base import MeshData


@dataclass(frozen=True)
class SceneState:
    mesh: MeshData | None = None

    @classmethod
    def empty(cls) -> "SceneState":
        return cls(mesh=None)

    def with_mesh(self, mesh: MeshData | None) -> "SceneState":
        return SceneState(mesh=mesh)
