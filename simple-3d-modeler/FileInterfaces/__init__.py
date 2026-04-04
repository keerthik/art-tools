"""File format support registry.

Automatically discovers FileFormatSupport subclasses in this package and
exposes them via ``get_all_supports()`` and ``get_supported_extensions()``.
"""

import importlib
import pkgutil
from pathlib import Path

from FileInterfaces.base import FileFormatSupport


def _discover_supports() -> list[type[FileFormatSupport]]:
    """Import all modules in this package and collect FileFormatSupport subclasses."""
    package_dir = Path(__file__).parent
    supports: list[type[FileFormatSupport]] = []

    for info in pkgutil.iter_modules([str(package_dir)]):
        if info.name == "base":
            continue
        module = importlib.import_module(f"FileInterfaces.{info.name}")
        for attr in vars(module).values():
            if (
                isinstance(attr, type)
                and issubclass(attr, FileFormatSupport)
                and attr is not FileFormatSupport
                and attr.supported_extensions
            ):
                supports.append(attr)

    return supports


def get_all_supports() -> list[FileFormatSupport]:
    """Return instantiated support objects for every discovered format."""
    return [cls() for cls in _discover_supports()]


def get_supported_extensions() -> list[str]:
    """Return a unified, sorted list of all supported file extensions."""
    exts: set[str] = set()
    for cls in _discover_supports():
        exts.update(cls.supported_extensions)
    return sorted(exts)
