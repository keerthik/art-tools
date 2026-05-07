"""Operation registry, base class, and built-in operations.

Importing this package guarantees that all built-in operation modules are
loaded and have registered their op classes with ``registry``.
"""

from Project.operations.base import ApplyContext, Operation
from Project.operations.registry import all_types, lookup, register

# Importing the op modules triggers their @register decorators.
from Project.operations import mesh_ops  # noqa: F401
from Project.operations import parametric_ops  # noqa: F401

__all__ = [
    "ApplyContext",
    "Operation",
    "all_types",
    "lookup",
    "register",
]
