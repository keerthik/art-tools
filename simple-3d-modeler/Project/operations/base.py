"""Operation base class and the apply-time context."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from Project.state import SceneState


@dataclass(frozen=True)
class ApplyContext:
    """Side-channel info available to ``Operation.apply``.

    Carries paths and resources that depend on the project's location on
    disk (for relative-path resolution) without polluting ``SceneState``.
    """
    project_dir: Path | None = None


class Operation(ABC):
    """Base class for any operation persisted in the project's history.

    Subclasses must declare a unique ``type_name`` matching an entry in
    ``assets/defaults/operations.json``, register via the ``@register``
    decorator, and implement ``from_params`` / ``to_params`` / ``apply``.
    """

    type_name: str = ""

    def __init__(self) -> None:
        self._id: str | None = None

    @property
    def id(self) -> str | None:
        return self._id

    @classmethod
    @abstractmethod
    def from_params(cls, params: dict) -> "Operation": ...

    @abstractmethod
    def to_params(self) -> dict: ...

    @abstractmethod
    def apply(self, state: SceneState, ctx: ApplyContext) -> SceneState: ...

    def describe(self) -> str:
        return self.type_name

    def referenced_paths(self) -> list[str]:
        """File paths this operation references on disk.

        Subclasses with file-path params (e.g. ``mesh.load``) override this
        so the project can enumerate every external file it depends on
        (used by the Explorer panel). Default: no references.
        """
        return []
