"""FBX file format support.

Uses pyassimp (Open Asset Import Library) to parse FBX binary/ASCII files
and extract triangulated mesh geometry.
"""

import numpy as np
import pyassimp
import pyassimp.postprocess

from FileInterfaces.base import FileFormatSupport, MeshData


class FbxSupport(FileFormatSupport):
    supported_extensions = ["fbx"]

    def load(self, filepath: str) -> MeshData:
        scene = pyassimp.load(
            filepath,
            processing=(
                pyassimp.postprocess.aiProcess_Triangulate
                | pyassimp.postprocess.aiProcess_GenNormals
                | pyassimp.postprocess.aiProcess_JoinIdenticalVertices
            ),
        )

        try:
            if not scene.meshes:
                raise ValueError(f"No meshes found in {filepath}")

            all_verts = []
            all_normals = []
            all_faces = []
            vert_offset = 0

            for mesh in scene.meshes:
                verts = np.array(mesh.vertices, dtype=np.float32)
                normals = np.array(mesh.normals, dtype=np.float32)
                faces = np.array(mesh.faces, dtype=np.int32) + vert_offset

                all_verts.append(verts)
                all_normals.append(normals)
                all_faces.append(faces)
                vert_offset += len(verts)

            vertices = np.concatenate(all_verts)
            normals = np.concatenate(all_normals)
            faces = np.concatenate(all_faces)

            # Center at origin and normalize into a 2-unit bounding cube
            centroid = (vertices.max(axis=0) + vertices.min(axis=0)) / 2
            vertices -= centroid
            max_extent = (vertices.max(axis=0) - vertices.min(axis=0)).max()
            if max_extent > 0:
                vertices *= 2.0 / max_extent

        finally:
            pyassimp.release(scene)

        return MeshData(vertices=vertices, normals=normals, faces=faces)
