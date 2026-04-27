"""FBX file format support.

Uses Blender's standalone FBX parser (vendored under
``FileInterfaces/_blender_fbx/``, GPL-2.0-or-later) to walk the FBX
binary tree and extract triangulated mesh geometry. Only binary FBX is
supported — Blender's importer does not handle ASCII FBX either.
"""

import numpy as np

from FileInterfaces.base import FileFormatSupport, MeshData
from FileInterfaces._blender_fbx import parse_fbx


class FbxSupport(FileFormatSupport):
    supported_extensions = ["fbx"]

    def load(self, filepath: str) -> MeshData:
        try:
            root, _version = parse_fbx.parse(filepath)
        except IOError as e:
            raise ValueError(f"Failed to parse FBX file {filepath}: {e}") from e

        objects = self._find_child(root, b"Objects")
        if objects is None:
            raise ValueError(f"No Objects section in {filepath}")

        all_verts = []
        all_faces = []
        vert_offset = 0

        for geom in objects.elems:
            if geom is None or geom.id != b"Geometry":
                continue
            verts, faces = self._extract_geometry(geom)
            if verts is None:
                continue
            all_verts.append(verts)
            all_faces.append(faces + vert_offset)
            vert_offset += len(verts)

        if not all_verts:
            raise ValueError(f"No mesh geometry found in {filepath}")

        vertices = np.concatenate(all_verts).astype(np.float32)
        faces = np.concatenate(all_faces).astype(np.int32)

        # Per-face flat normals expanded to per-vertex
        v0 = vertices[faces[:, 0]]
        v1 = vertices[faces[:, 1]]
        v2 = vertices[faces[:, 2]]
        face_normals = np.cross(v1 - v0, v2 - v0)
        norms = np.linalg.norm(face_normals, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        face_normals /= norms

        normals = np.zeros_like(vertices)
        for i, face in enumerate(faces):
            normals[face] = face_normals[i]

        # Center on origin and normalize the longest axis to a 2-unit cube
        centroid = (vertices.max(axis=0) + vertices.min(axis=0)) / 2
        vertices -= centroid
        max_extent = (vertices.max(axis=0) - vertices.min(axis=0)).max()
        if max_extent > 0:
            vertices *= 2.0 / max_extent

        return MeshData(vertices=vertices, normals=normals, faces=faces)

    @staticmethod
    def _find_child(elem, name: bytes):
        for child in elem.elems:
            if child is not None and child.id == name:
                return child
        return None

    @staticmethod
    def _extract_geometry(geom):
        """Pull Vertices + PolygonVertexIndex out of a Geometry element and
        triangulate via fan-from-first-vertex of each polygon.

        FBX encodes the last index of each polygon as ``~i`` (bitwise NOT),
        so a triangle ``[0, 1, 2]`` is stored as ``[0, 1, -3]``.
        """
        verts_elem = FbxSupport._find_child(geom, b"Vertices")
        idx_elem = FbxSupport._find_child(geom, b"PolygonVertexIndex")
        if verts_elem is None or idx_elem is None:
            return None, None

        verts_flat = np.asarray(verts_elem.props[0], dtype=np.float32)
        if verts_flat.size == 0 or verts_flat.size % 3 != 0:
            return None, None
        vertices = verts_flat.reshape(-1, 3)

        raw_indices = np.asarray(idx_elem.props[0], dtype=np.int64)
        tris = []
        face = []
        for raw in raw_indices:
            if raw < 0:
                face.append(int(~raw))
                for t in range(len(face) - 2):
                    tris.append((face[0], face[t + 1], face[t + 2]))
                face = []
            else:
                face.append(int(raw))

        if not tris:
            return None, None
        return vertices, np.asarray(tris, dtype=np.int32)
