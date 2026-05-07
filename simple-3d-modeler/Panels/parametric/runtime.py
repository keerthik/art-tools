"""Compile and execute ``.blx`` parametric scripts.

The runtime is intentionally small: it compiles the source, runs it with
``Mesh``, ``scene``, and ``np`` bound in the namespace, and returns the
:class:`MeshData` (if any) that the script handed to ``scene.set``.

The runtime does not catch script exceptions — callers (the future
parametric panel, the ``parametric.run_script`` operation, tests) decide
how to surface errors.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import numpy as np

from FileInterfaces.base import MeshData
from Panels.parametric.api import Mesh, Scene


class ParametricRuntime:
    """Run a ``.blx`` script and surface its scene output."""

    def __init__(
        self,
        on_scene_set: Callable[[MeshData], None] | None = None,
    ) -> None:
        self._on_scene_set = on_scene_set

    def run_source(
        self,
        source: str,
        filename: str = "<parametric>",
    ) -> MeshData | None:
        """Compile and execute *source*. Returns the last mesh handed to
        ``scene.set`` as a :class:`MeshData`, or ``None`` if the script
        never set the scene.
        """
        scene = Scene()
        namespace = {
            "Mesh": Mesh,
            "scene": scene,
            "np": np,
            "__name__": "__parametric__",
            "__builtins__": __builtins__,
        }
        code = compile(source, filename, "exec")
        exec(code, namespace, namespace)
        if scene.current is None:
            return None
        mesh_data = scene.current.data
        if self._on_scene_set is not None:
            self._on_scene_set(mesh_data)
        return mesh_data

    def run_file(self, path: Path | str) -> MeshData | None:
        """Read a ``.blx`` file and execute its contents."""
        path = Path(path)
        source = path.read_text()
        return self.run_source(source, filename=str(path))
