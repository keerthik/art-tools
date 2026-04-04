"""Blender .blend file format support.

Uses blender-asset-tracer (official Blender Foundation library) to parse
.blend files and extract mesh geometry from the DNA structure.

Supports three Blender eras:
- Blender 4.x+: vert_positions, corner_verts, face_offsets
- Blender 2.8-3.x: mvert, mloop, mpoly pointers
- Blender 2.7x and older: mvert, mface pointers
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
        """Extract vertices and triangulated faces from a Mesh DNA block.

        Tries each Blender era format in order from newest to oldest.
        """
        extractors = [
            self._extract_v4,      # Blender 4.x+
            self._extract_mpoly,   # Blender 2.8-3.x
            self._extract_mface,   # Blender 2.7x and older
        ]
        for extractor in extractors:
            try:
                result = extractor(bf, mesh_block)
                if result[0] is not None:
                    return result
            except (KeyError, AttributeError, struct.error, TypeError):
                continue
        return None, None

    def _read_verts_from_mvert(self, mesh_block, totvert):
        """Read vertex positions from the mvert pointer (Blender <= 3.x)."""
        vert_block = mesh_block.get_pointer(b"mvert")
        if vert_block is None:
            return None
        vertices = np.zeros((totvert, 3), dtype=np.float32)
        stride = vert_block.dna_type.size
        base = vert_block.abs_offset
        for i in range(totvert):
            vert_block.file_offset = base + i * stride
            vertices[i] = vert_block.get(b"co")
        return vertices

    def _read_verts_from_positions(self, bf: BlendFile, mesh_block, totvert):
        """Read vertex positions from vert_positions pointer (Blender 4.x+).

        vert_positions points to a raw float[3] array, not a DNA struct.
        """
        ptr_block = mesh_block.get_pointer(b"vert_positions")
        if ptr_block is None:
            return None
        # The block's raw data is totvert * 3 floats
        data = ptr_block.raw_data()
        vertices = np.frombuffer(data, dtype="<f4", count=totvert * 3)
        return vertices.reshape((totvert, 3)).copy()

    def _extract_v4(self, bf: BlendFile, mesh_block):
        """Blender 4.x+: vert_positions, corner_verts, face_offsets."""
        totvert = mesh_block.get(b"totvert")
        totpoly = mesh_block.get(b"faces_num") if mesh_block.has_field(b"faces_num") else mesh_block.get(b"totpoly")
        totloop = mesh_block.get(b"totloop")

        if totvert == 0 or totpoly == 0:
            return None, None

        vertices = self._read_verts_from_positions(bf, mesh_block, totvert)
        if vertices is None:
            raise KeyError("vert_positions")

        # corner_verts: int array of length totloop
        corner_block = mesh_block.get_pointer(b"corner_verts")
        if corner_block is None:
            raise KeyError("corner_verts")
        corner_data = corner_block.raw_data()
        corner_verts = np.frombuffer(corner_data, dtype="<i4", count=totloop)

        # face_offsets: int array of length totpoly (start index into corner_verts)
        # In Blender 4.x this is poly_offset_indices or face_offset_indices
        offsets_block = None
        for field_name in (b"face_offset_indices", b"poly_offset_indices", b"poly_offsets"):
            if mesh_block.has_field(field_name):
                offsets_block = mesh_block.get_pointer(field_name)
                if offsets_block is not None:
                    break

        if offsets_block is not None:
            offsets_data = offsets_block.raw_data()
            offsets = np.frombuffer(offsets_data, dtype="<i4", count=totpoly)
            # Append totloop as sentinel for the last face
            offsets = np.append(offsets, totloop)
        else:
            # Fallback: try reading poly_start from mpoly-like struct
            raise KeyError("face_offset_indices")

        all_tris = []
        for p in range(totpoly):
            start = offsets[p]
            end = offsets[p + 1]
            face_verts = corner_verts[start:end]
            for t in range(len(face_verts) - 2):
                all_tris.append([face_verts[0], face_verts[t + 1], face_verts[t + 2]])

        if not all_tris:
            return None, None

        return vertices.astype(np.float32), np.array(all_tris, dtype=np.int32)

    def _extract_mpoly(self, bf: BlendFile, mesh_block):
        """Blender 2.8-3.x: mvert + mloop + mpoly."""
        totvert = mesh_block.get(b"totvert")
        totpoly = mesh_block.get(b"totpoly")

        if totvert == 0 or totpoly == 0:
            return None, None

        vertices = self._read_verts_from_mvert(mesh_block, totvert)
        if vertices is None:
            raise KeyError("mvert")

        loop_block = mesh_block.get_pointer(b"mloop")
        poly_block = mesh_block.get_pointer(b"mpoly")
        if loop_block is None or poly_block is None:
            raise KeyError("mloop/mpoly")

        loop_stride = loop_block.dna_type.size
        poly_stride = poly_block.dna_type.size
        loop_base = loop_block.abs_offset
        poly_base = poly_block.abs_offset

        all_tris = []
        for p in range(totpoly):
            poly_block.file_offset = poly_base + p * poly_stride
            loopstart = poly_block.get(b"loopstart")
            totloop_face = poly_block.get(b"totloop")

            face_verts = []
            for li in range(totloop_face):
                loop_block.file_offset = loop_base + (loopstart + li) * loop_stride
                face_verts.append(loop_block.get(b"v"))

            for t in range(len(face_verts) - 2):
                all_tris.append([face_verts[0], face_verts[t + 1], face_verts[t + 2]])

        if not all_tris:
            return None, None

        return vertices, np.array(all_tris, dtype=np.int32)

    def _extract_mface(self, bf: BlendFile, mesh_block):
        """Blender 2.7x and older: mvert + mface."""
        totvert = mesh_block.get(b"totvert")
        totface = mesh_block.get(b"totface")

        if totvert == 0 or totface == 0:
            return None, None

        vertices = self._read_verts_from_mvert(mesh_block, totvert)
        if vertices is None:
            raise KeyError("mvert")

        face_block = mesh_block.get_pointer(b"mface")
        if face_block is None:
            raise KeyError("mface")

        face_stride = face_block.dna_type.size
        face_base = face_block.abs_offset

        all_tris = []
        for f in range(totface):
            face_block.file_offset = face_base + f * face_stride
            v1 = face_block.get(b"v1")
            v2 = face_block.get(b"v2")
            v3 = face_block.get(b"v3")
            v4 = face_block.get(b"v4")

            all_tris.append([v1, v2, v3])
            if v4 != 0:
                all_tris.append([v1, v3, v4])

        return vertices, np.array(all_tris, dtype=np.int32)
