"""Tests for the Outliner panel — operation history display."""

from __future__ import annotations

from pathlib import Path

import pytest

from Panels.outliner_panel import Outliner
from Project import Project
from Project.operations.mesh_ops import MeshLoadOp, MeshTranslateOp


FIXTURES = Path(__file__).parent / "fixtures"


def _list_items(outliner: Outliner) -> list:
    return [outliner._list.item(i) for i in range(outliner._list.count())]


def test_empty_state_when_no_project(qapp):
    o = Outliner()
    items = _list_items(o)
    assert len(items) == 1
    assert items[0].text() == "(no operations)"


def test_empty_state_when_project_has_no_ops(qapp):
    o = Outliner()
    o.set_project(Project())
    items = _list_items(o)
    assert len(items) == 1
    assert items[0].text() == "(no operations)"


def test_lists_one_row_per_operation(qapp):
    proj = Project()
    proj.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))
    proj.append(MeshTranslateOp(dx=1.0, dy=0.0, dz=0.0))

    o = Outliner()
    o.set_project(proj)
    items = _list_items(o)
    assert len(items) == 2
    assert "op_0001" in items[0].text()
    assert "Load mesh" in items[0].text()
    assert "op_0002" in items[1].text()
    assert "Translate" in items[1].text()


def test_redo_tail_is_dimmed(qapp):
    proj = Project()
    proj.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))
    proj.append(MeshTranslateOp(dx=1.0, dy=0.0, dz=0.0))
    proj.undo()  # head -> 1; op_0002 is in redo tail

    o = Outliner()
    o.set_project(proj)
    items = _list_items(o)
    assert items[0].foreground().color() == Outliner.COLOR_ACTIVE
    assert items[1].foreground().color() == Outliner.COLOR_DIM
    assert items[1].font().italic() is True


def test_refresh_after_append(qapp):
    proj = Project()
    o = Outliner()
    o.set_project(proj)
    assert o._list.count() == 1  # placeholder

    proj.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))
    o.refresh()
    items = _list_items(o)
    assert len(items) == 1
    assert "Load mesh" in items[0].text()


def test_set_project_to_none_shows_placeholder(qapp):
    proj = Project()
    proj.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))

    o = Outliner()
    o.set_project(proj)
    assert o._list.count() == 1
    assert "Load mesh" in o._list.item(0).text()

    o.set_project(None)
    items = _list_items(o)
    assert len(items) == 1
    assert items[0].text() == "(no operations)"
