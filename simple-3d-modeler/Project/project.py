"""Project — the in-memory model for a ``.blunder`` file.

Holds an ordered list of operations plus a ``head`` cursor; replays them
to produce the current ``SceneState``. Supports append / undo / redo /
edit-in-place / save / load, all on the operation domain. UI integration
lives elsewhere; this class is intentionally Qt-free.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from Project.operations import lookup as lookup_op_class
from Project.operations.base import ApplyContext, Operation
from Project.state import SceneState


class Project:
    SCHEMA_VERSION = 1
    FILE_EXTENSION = ".blunder"

    def __init__(self, path: Path | str | None = None):
        self._path: Path | None = Path(path) if path else None
        self._operations: list[Operation] = []
        self._head: int = 0
        self._state: SceneState = SceneState.empty()
        self._dirty: bool = False
        self._next_op_id: int = 1

    # --- Properties ---

    @property
    def path(self) -> Path | None:
        return self._path

    @property
    def state(self) -> SceneState:
        return self._state

    @property
    def head(self) -> int:
        return self._head

    @property
    def operations(self) -> tuple[Operation, ...]:
        return tuple(self._operations)

    @property
    def is_dirty(self) -> bool:
        return self._dirty

    # --- Mutation ---

    def append(self, op: Operation) -> None:
        """Append *op*, truncating any redo tail. Applies incrementally."""
        del self._operations[self._head:]
        op._id = self._make_id()
        self._state = op.apply(self._state, self._ctx())
        self._operations.append(op)
        self._head = len(self._operations)
        self._dirty = True

    def undo(self) -> bool:
        if self._head == 0:
            return False
        self._head -= 1
        self._state = self._replay_to_head()
        self._dirty = True
        return True

    def redo(self) -> bool:
        if self._head >= len(self._operations):
            return False
        self._head += 1
        self._state = self._replay_to_head()
        self._dirty = True
        return True

    def edit(self, index: int, new_params: dict) -> None:
        """Replace the params on operation *index* and replay ``0..head``."""
        if not (0 <= index < len(self._operations)):
            raise IndexError(f"Operation index out of range: {index}")
        old = self._operations[index]
        new = type(old).from_params(new_params)
        new._id = old._id
        self._operations[index] = new
        self._state = self._replay_to_head()
        self._dirty = True

    # --- Persistence ---

    def save(self, path: Path | str | None = None) -> None:
        if path is not None:
            self._path = Path(path)
        if self._path is None:
            raise ValueError("Project has no path; pass one to save()")
        data = {
            "version": self.SCHEMA_VERSION,
            "operations": [
                {
                    "id": op._id,
                    "type": op.type_name,
                    "params": op.to_params(),
                }
                for op in self._operations
            ],
            "head": self._head,
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w") as f:
            json.dump(data, f, indent=4)
        self._dirty = False

    @classmethod
    def load(cls, path: Path | str) -> "Project":
        path = Path(path)
        with open(path, "r") as f:
            data = json.load(f)
        version = data.get("version")
        if version != cls.SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported project file version: {version!r} "
                f"(this build supports {cls.SCHEMA_VERSION})"
            )
        proj = cls(path=path)
        max_id = 0
        for entry in data.get("operations", []):
            op_class = lookup_op_class(entry["type"])
            op = op_class.from_params(entry.get("params", {}))
            op._id = entry.get("id")
            proj._operations.append(op)
            if op._id and op._id.startswith("op_"):
                try:
                    max_id = max(max_id, int(op._id[3:]))
                except ValueError:
                    pass
        proj._next_op_id = max_id + 1
        proj._head = int(data.get("head", len(proj._operations)))
        proj._head = max(0, min(proj._head, len(proj._operations)))
        proj._state = proj._replay_to_head()
        proj._dirty = False
        return proj

    # --- Internal ---

    def _replay_to_head(self) -> SceneState:
        state = SceneState.empty()
        ctx = self._ctx()
        for i in range(self._head):
            op = self._operations[i]
            try:
                state = op.apply(state, ctx)
            except Exception as e:
                print(
                    f"Operation {op._id or '?'} ({op.type_name}) failed "
                    f"during replay: {e}",
                    file=sys.stderr,
                )
                self._head = i
                break
        return state

    def _ctx(self) -> ApplyContext:
        project_dir = self._path.parent if self._path else None
        return ApplyContext(project_dir=project_dir)

    def _make_id(self) -> str:
        op_id = f"op_{self._next_op_id:04d}"
        self._next_op_id += 1
        return op_id
