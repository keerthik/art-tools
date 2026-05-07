"""Parametric operations: replay a ``.blx`` script through ``ParametricRuntime``.

``parametric.run_script`` references a script file by path (resolved
against the project directory like ``mesh.load`` does). Replay reads the
file fresh on every apply, so editing the ``.blx`` on disk takes effect
on the next replay without bumping the project file.
"""

from __future__ import annotations

from pathlib import Path

from Panels.parametric.runtime import ParametricRuntime
from Project.operations.base import ApplyContext, Operation
from Project.operations.registry import register
from Project.state import SceneState


def _resolve_path(path_str: str, ctx: ApplyContext) -> Path:
    p = Path(path_str)
    if not p.is_absolute() and ctx.project_dir is not None:
        return (ctx.project_dir / p).resolve()
    return p


@register
class ParametricRunScriptOp(Operation):
    type_name = "parametric.run_script"

    def __init__(self, path: str):
        super().__init__()
        self.path = path

    @classmethod
    def from_params(cls, params: dict) -> "ParametricRunScriptOp":
        return cls(path=str(params["path"]))

    def to_params(self) -> dict:
        return {"path": self.path}

    def apply(self, state: SceneState, ctx: ApplyContext) -> SceneState:
        resolved = _resolve_path(self.path, ctx)
        if not resolved.is_file():
            raise FileNotFoundError(f"Parametric script not found: {resolved}")
        runtime = ParametricRuntime()
        mesh = runtime.run_file(resolved)
        if mesh is None:
            raise RuntimeError(
                f"Parametric script {self.path!r} did not call scene.set"
            )
        return state.with_mesh(mesh)

    def describe(self) -> str:
        return f"Run script: {self.path}"

    def referenced_paths(self) -> list[str]:
        return [self.path]
