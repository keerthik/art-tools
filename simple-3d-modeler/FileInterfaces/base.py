"""Base class for file format support."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import numpy as np


@dataclass
class MeshData:
    """Intermediate representation of a loaded static mesh."""
    vertices: np.ndarray   # (N, 3) float32
    normals: np.ndarray    # (N, 3) float32
    faces: np.ndarray      # (M, 3) int32


class FileFormatSupport(ABC):
    """Base class that all file format loaders must extend."""

    supported_extensions: list[str] = []

    @abstractmethod
    def load(self, filepath: str) -> MeshData:
        """Load the file at *filepath* and return mesh data for display."""
        ...
