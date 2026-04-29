"""Operation type registry.

Maps the dotted op type name (e.g. ``mesh.load``) to the class that knows
how to deserialize and apply it. Op classes register themselves via the
``@register`` decorator at import time. ``Project/operations/__init__.py``
imports the modules that define ops so the registry is populated by the
time anyone calls ``lookup``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from Project.operations.base import Operation


_REGISTRY: dict[str, type["Operation"]] = {}


def register(cls: type["Operation"]) -> type["Operation"]:
    if not getattr(cls, "type_name", None):
        raise TypeError(f"{cls.__name__} must define a non-empty type_name")
    if cls.type_name in _REGISTRY and _REGISTRY[cls.type_name] is not cls:
        raise ValueError(
            f"Operation type {cls.type_name!r} already registered to "
            f"{_REGISTRY[cls.type_name].__name__}"
        )
    _REGISTRY[cls.type_name] = cls
    return cls


def lookup(type_name: str) -> type["Operation"]:
    cls = _REGISTRY.get(type_name)
    if cls is None:
        raise KeyError(f"Unknown operation type: {type_name!r}")
    return cls


def all_types() -> list[str]:
    return sorted(_REGISTRY.keys())
