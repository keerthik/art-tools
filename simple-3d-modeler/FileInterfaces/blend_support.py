"""Blender .blend file format support.

Uses blender-asset-tracer (official Blender Foundation library) to parse
.blend files and extract mesh geometry from the DNA structure.
"""

import struct
from pathlib import Path

import numpy as np
from blender_asset_tracer.blendfile import BlendFile

from FileInterfaces.base import FileFormatSupport, MeshData


class BlendSupport(FileFormatSupport):
    supported_extensions = ["blend"]

    def load(self, filepath: str) -> MeshData:
        with BlendFile(Path(filepath)) as bf:
            all_verts = []
            all_faces = []
            vert_offset = 0

            for block in bf.find_blocks_from_code(b"ME"):
                verts, faces = self._extract_mesh(bf, block)
                if verts is None:
                    continue

                faces = faces + vert_offset
                all_verts.append(verts)
                all_faces.append(faces)
                vert_offset += len(verts)

        if not all_verts:
            raise ValueError(f"No mesh geometry found in {filepath}")

        vertices = np.concatenate(all_verts).astype(np.float32)
        faces = np.concatenate(all_faces).astype(np.int32)

        # Compute flat normals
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

        # Center and normalize
        centroid = (vertices.max(axis=0) + vertices.min(axis=0)) / 2
        vertices -= centroid
        max_extent = (vertices.max(axis=0) - vertices.min(axis=0)).max()
        if max_extent > 0:
            vertices *= 2.0 / max_extent

        return MeshData(vertices=vertices, normals=normals, faces=faces)

    def _extract_mesh(self, bf: BlendFile, mesh_block):
        """Extract vertices and triangulated faces from a Mesh DNA block."""
        try:
            return self._extract_mesh_modern(bf, mesh_block)
        except (KeyError, struct.error):
            pass
        try:
            return self._extract_mesh_legacy(bf, mesh_block)
        except (KeyError, struct.error):
            pass
        return None, None

    def _extract_mesh_modern(self, bf: BlendFile, mesh_block):
        """Extract from Blender 3.x+ format using position attributes."""
        totvert = mesh_block.get(b"totvert")
        totloop = mesh_block.get(b"totpoly")

        if totvert == 0:
            return None, None

        # Read vertices from MVert array
        vert_block = mesh_block.get_pointer(b"mvert")
        vertices = np.zeros((totvert, 3), dtype=np.float32)
        for i in range(totvert):
            vert_block.file_offset = vert_block.abs_offset + i * vert_block.dna_type.size
            co = vert_block.get(b"co")
            vertices[i] = co

        # Read faces (MLoop + MPoly)
        loop_block = mesh_block.get_pointer(b"mloop")
        poly_block = mesh_block.get_pointer(b"mpoly")

        totpoly = mesh_block.get(b"totpoly")
        loop_size = loop_block.dna_type.size
        poly_size = poly_block.dna_type.size

        all_tris = []
        for p in range(totpoly):
            poly_block.file_offset = poly_block.abs_offset + p * poly_size
            loopstart = poly_block.get(b"loopstart")
            totloop_face = poly_block.get(b"totloop")

            loop_indices = []
            for li in range(totloop_face):
                loop_block.file_offset = loop_block.abs_offset + (loopstart + li) * loop_size
                v = loop_block.get(b"v")
                loop_indices.append(v)

            # Fan triangulation
            for t in range(len(loop_indices) - 2):
                all_tris.append([loop_indices[0], loop_indices[t + 1], loop_indices[t + 2]])

        if not all_tris:
            return None, None

        faces = np.array(all_tris, dtype=np.int32)
        return vertices, faces

    def _extract_mesh_legacy(self, bf: BlendFile, mesh_block):
        """Fallback for older Blender file formats using MFace."""
        totvert = mesh_block.get(b"totvert")
        totface = mesh_block.get(b"totface")

        if totvert == 0 or totface == 0:
            return None, None

        vert_block = mesh_block.get_pointer(b"mvert")
        face_block = mesh_block.get_pointer(b"mface")

        vertices = np.zeros((totvert, 3), dtype=np.float32)
        for i in range(totvert):
            vert_block.file_offset = vert_block.abs_offset + i * vert_block.dna_type.size
            co = vert_block.get(b"co")
            vertices[i] = co

        face_size = face_block.dna_type.size
        all_tris = []
        for f in range(totface):
            face_block.file_offset = face_block.abs_offset + f * face_size
            v1 = face_block.get(b"v1")
            v2 = face_block.get(b"v2")
            v3 = face_block.get(b"v3")
            v4 = face_block.get(b"v4")

            all_tris.append([v1, v2, v3])
            if v4 != 0:
                all_tris.append([v1, v3, v4])

        faces = np.array(all_tris, dtype=np.int32)
        return vertices, faces
