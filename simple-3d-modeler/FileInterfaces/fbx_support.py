"""FBX file format support.

Uses ufbx to parse FBX binary/ASCII files and extract triangulated
mesh geometry. ufbx bundles the native library — no external DLL needed.
"""

import numpy as np
import ufbx

from FileInterfaces.base import FileFormatSupport, MeshData


class FbxSupport(FileFormatSupport):
    supported_extensions = ["fbx"]

    def load(self, filepath: str) -> MeshData:
        scene = ufbx.load_file(filepath)

        if not scene.meshes:
            raise ValueError(f"No meshes found in {filepath}")

        all_verts = []
        all_faces = []
        vert_offset = 0

        for mesh in scene.meshes:
            # Build lookup: index -> Vec3 position
            pos_values = mesh.vertex_position.values
            pos_indices = mesh.vertex_position.indices

            num_tris = sum(face.num_indices - 2 for face in mesh.faces)
            tri_indices = np.zeros(num_tris * 3, dtype=np.int32)
            idx = 0

            # Triangulate each face using a fan from vertex 0
            for face in mesh.faces:
                for t in range(face.num_indices - 2):
                    tri_indices[idx] = face.index_begin
                    tri_indices[idx + 1] = face.index_begin + t + 1
                    tri_indices[idx + 2] = face.index_begin + t + 2
                    idx += 3

            # Resolve positions through the indirection table
            positions = np.array(
                [[pos_values[pos_indices[i]].x,
                  pos_values[pos_indices[i]].y,
                  pos_values[pos_indices[i]].z]
                 for i in tri_indices],
                dtype=np.float32,
            )

            num_tri_verts = len(positions)
            faces = np.arange(num_tri_verts, dtype=np.int32).reshape(-1, 3) + vert_offset

            all_verts.append(positions)
            all_faces.append(faces)
            vert_offset += num_tri_verts

        vertices = np.concatenate(all_verts)
        faces = np.concatenate(all_faces)

        # Compute per-face normals (flat shading for unlit display)
        v0 = vertices[faces[:, 0]]
        v1 = vertices[faces[:, 1]]
        v2 = vertices[faces[:, 2]]
        face_normals = np.cross(v1 - v0, v2 - v0)
        norms = np.linalg.norm(face_normals, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        face_normals /= norms

        # Expand face normals to per-vertex
        normals = np.zeros_like(vertices)
        for i, face in enumerate(faces):
            normals[face] = face_normals[i]

        # Center and normalize into a 2-unit bounding cube
        centroid = (vertices.max(axis=0) + vertices.min(axis=0)) / 2
        vertices -= centroid
        max_extent = (vertices.max(axis=0) - vertices.min(axis=0)).max()
        if max_extent > 0:
            vertices *= 2.0 / max_extent

        return MeshData(vertices=vertices, normals=normals, faces=faces)
