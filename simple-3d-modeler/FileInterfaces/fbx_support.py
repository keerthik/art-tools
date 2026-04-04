"""FBX file format support."""

import numpy as np
import trimesh

from FileInterfaces.base import FileFormatSupport, MeshData


class FbxSupport(FileFormatSupport):
    supported_extensions = ["fbx"]

    def load(self, filepath: str) -> MeshData:
        scene = trimesh.load(filepath, force="scene")
        if isinstance(scene, trimesh.Scene):
            mesh = scene.dump(concatenate=True)
        else:
            mesh = scene

        if not isinstance(mesh, trimesh.Trimesh):
            raise ValueError(f"Could not load a valid mesh from {filepath}")

        # Center and normalize scale
        mesh.apply_translation(-mesh.centroid)
        scale = 2.0 / max(mesh.extents)
        mesh.apply_scale(scale)

        return MeshData(
            vertices=np.array(mesh.vertices, dtype=np.float32),
            normals=np.array(mesh.vertex_normals, dtype=np.float32),
            faces=np.array(mesh.faces, dtype=np.int32),
        )
