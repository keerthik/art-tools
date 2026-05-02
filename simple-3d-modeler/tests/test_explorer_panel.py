"""Tests for the Explorer panel — referenced files + scripts display."""

from __future__ import annotations

from pathlib import Path

import pytest

from Panels.explorer_panel import Explorer
from Project import Project
from Project.operations.mesh_ops import MeshLoadOp, MeshTranslateOp


FIXTURES = Path(__file__).parent / "fixtures"


def _node_children_text(node) -> list[str]:
    return [node.child(i).text(0) for i in range(node.childCount())]


def _top_nodes(explorer: Explorer) -> dict[str, object]:
    tree = explorer._tree
    return {tree.topLevelItem(i).text(0): tree.topLevelItem(i)
            for i in range(tree.topLevelItemCount())}


def test_empty_state_with_no_project(qapp):
    e = Explorer()
    nodes = _top_nodes(e)
    assert "Files" in nodes
    assert "Scripts" in nodes
    assert _node_children_text(nodes["Files"]) == ["(none)"]
    assert _node_children_text(nodes["Scripts"]) == ["(none)"]


def test_empty_state_with_empty_project(qapp):
    e = Explorer()
    e.set_project(Project())
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Files"]) == ["(none)"]
    assert _node_children_text(nodes["Scripts"]) == ["(none)"]


def test_lists_mesh_load_paths(qapp):
    proj = Project()
    proj.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))

    e = Explorer()
    e.set_project(proj)
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Files"]) == [str(FIXTURES / "triangle.fbx")]


def test_lists_scripts(qapp):
    proj = Project()
    proj.add_script("geom_lib", "scripts/geom_lib.py")
    proj.add_script("fasteners", "scripts/fasteners.py")

    e = Explorer()
    e.set_project(proj)
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Scripts"]) == [
        "geom_lib — scripts/geom_lib.py",
        "fasteners — scripts/fasteners.py",
    ]


def test_dedupes_repeated_paths(qapp):
    proj = Project()
    path = str(FIXTURES / "triangle.fbx")
    proj.append(MeshLoadOp(path=path))
    proj.append(MeshTranslateOp(dx=1.0, dy=0.0, dz=0.0))
    proj.append(MeshLoadOp(path=path))

    e = Explorer()
    e.set_project(proj)
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Files"]) == [path]


def test_files_only_shows_files_not_scripts(qapp):
    path = str(FIXTURES / "triangle.fbx")
    proj = Project()
    proj.append(MeshLoadOp(path=path))
    proj.add_script("geom", "geom.py")

    e = Explorer()
    e.set_project(proj)
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Files"]) == [path]
    assert _node_children_text(nodes["Scripts"]) == ["geom — geom.py"]


def test_set_project_to_none_resets(qapp):
    path = str(FIXTURES / "triangle.fbx")
    proj = Project()
    proj.append(MeshLoadOp(path=path))

    e = Explorer()
    e.set_project(proj)
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Files"]) == [path]

    e.set_project(None)
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Files"]) == ["(none)"]
    assert _node_children_text(nodes["Scripts"]) == ["(none)"]
