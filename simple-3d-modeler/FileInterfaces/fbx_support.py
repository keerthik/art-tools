"""FBX file format support.

Uses trimesh (with the assimp or pyfbx backend when available) to parse
FBX binary/ASCII files and extract triangulated mesh geometry.
"""

import numpy as np
import trimesh

from FileInterfaces.base import FileFormatSupport, MeshData


class FbxSupport(FileFormatSupport):
    supported_extensions = ["fbx"]

    def load(self, filepath: str) -> MeshData:
        raw = trimesh.load(filepath)

        # Collapse multi-mesh scenes into a single mesh
        if isinstance(raw, trimesh.Scene):
            meshes = [g for g in raw.geometry.values() if isinstance(g, trimesh.Trimesh)]
            if not meshes:
                raise ValueError(f"No triangle geometry found in {filepath}")
            mesh = trimesh.util.concatenate(meshes)
        elif isinstance(raw, trimesh.Trimesh):
            mesh = raw
        else:
            raise ValueError(f"Could not extract mesh data from {filepath}")

        # Ensure all faces are triangles
        if hasattr(mesh, "faces") and mesh.faces.shape[1] != 3:
            mesh = mesh.subdivide_to_size(max_edge=float("inf"))

        # Center at origin and normalize into a 2-unit bounding cube
        mesh.apply_translation(-mesh.centroid)
        max_extent = max(mesh.extents)
        if max_extent > 0:
            mesh.apply_scale(2.0 / max_extent)

        # Compute per-vertex normals if missing
        if mesh.vertex_normals is None or len(mesh.vertex_normals) == 0:
            mesh.fix_normals()

        return MeshData(
            vertices=np.array(mesh.vertices, dtype=np.float32),
            normals=np.array(mesh.vertex_normals, dtype=np.float32),
            faces=np.array(mesh.faces, dtype=np.int32),
        )
