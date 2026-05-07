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
    assert _node_children_text(nodes["Files"]) == ["[new file]", "(none)"]
    assert _node_children_text(nodes["Scripts"]) == ["[new script]", "(none)"]


def test_empty_state_with_empty_project(qapp):
    e = Explorer()
    e.set_project(Project())
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Files"]) == ["[new file]", "(none)"]
    assert _node_children_text(nodes["Scripts"]) == ["[new script]", "(none)"]


def test_lists_mesh_load_paths(qapp):
    proj = Project()
    proj.append(MeshLoadOp(path=str(FIXTURES / "triangle.fbx")))

    e = Explorer()
    e.set_project(proj)
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Files"]) == [
        "[new file]",
        str(FIXTURES / "triangle.fbx"),
    ]


def test_lists_scripts(qapp):
    proj = Project()
    proj.add_script("geom_lib", "scripts/geom_lib.py")
    proj.add_script("fasteners", "scripts/fasteners.py")

    e = Explorer()
    e.set_project(proj)
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Scripts"]) == [
        "[new script]",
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
    assert _node_children_text(nodes["Files"]) == ["[new file]", path]


def test_files_only_shows_files_not_scripts(qapp):
    path = str(FIXTURES / "triangle.fbx")
    proj = Project()
    proj.append(MeshLoadOp(path=path))
    proj.add_script("geom", "geom.py")

    e = Explorer()
    e.set_project(proj)
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Files"]) == ["[new file]", path]
    assert _node_children_text(nodes["Scripts"]) == [
        "[new script]",
        "geom — geom.py",
    ]


def test_set_project_to_none_resets(qapp):
    path = str(FIXTURES / "triangle.fbx")
    proj = Project()
    proj.append(MeshLoadOp(path=path))

    e = Explorer()
    e.set_project(proj)
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Files"]) == ["[new file]", path]

    e.set_project(None)
    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Files"]) == ["[new file]", "(none)"]
    assert _node_children_text(nodes["Scripts"]) == ["[new script]", "(none)"]


# --- New rows: appearance + click behavior ---

def _new_file_item(e: Explorer):
    return _top_nodes(e)["Files"].child(0)


def _new_script_item(e: Explorer):
    return _top_nodes(e)["Scripts"].child(0)


def test_new_rows_are_dim_grey_by_default(qapp):
    e = Explorer()
    e.set_project(Project())
    assert _new_file_item(e).foreground(0).color() == Explorer.COLOR_NEW
    assert _new_script_item(e).foreground(0).color() == Explorer.COLOR_NEW


def test_new_rows_turn_white_when_selected(qapp):
    e = Explorer()
    e.set_project(Project())

    new_file = _new_file_item(e)
    new_file.setSelected(True)
    e._update_new_item_colors()
    assert new_file.foreground(0).color() == Explorer.COLOR_NEW_HIGHLIGHT

    new_file.setSelected(False)
    e._update_new_item_colors()
    assert new_file.foreground(0).color() == Explorer.COLOR_NEW


def test_clicking_new_file_creates_symlink_in_project_dir(
    qapp, tmp_path, monkeypatch
):
    project_path = tmp_path / "proj.blunder"
    proj = Project(path=project_path)
    proj.save()

    source_dir = tmp_path / "external"
    source_dir.mkdir()
    source = source_dir / "asset.fbx"
    source.write_bytes(b"placeholder")

    e = Explorer()
    e.set_project(proj)
    monkeypatch.setattr(e, "_prompt_file", lambda *a, **k: str(source))

    e._on_item_clicked(_new_file_item(e), 0)

    link = tmp_path / "asset.fbx"
    assert link.is_symlink()
    assert link.resolve() == source.resolve()


def test_clicking_new_script_creates_blx_file_and_registers(qapp, tmp_path):
    project_path = tmp_path / "proj.blunder"
    proj = Project(path=project_path)
    proj.save()

    e = Explorer()
    e.set_project(proj)

    e._on_item_clicked(_new_script_item(e), 0)

    script_path = tmp_path / "script.blx"
    assert script_path.exists()
    assert not script_path.is_symlink()
    assert proj.has_script("script")
    assert proj.scripts[0].path == "script.blx"

    nodes = _top_nodes(e)
    assert _node_children_text(nodes["Scripts"]) == [
        "[new script]",
        "script — script.blx",
    ]


def test_clicking_new_script_increments_when_taken(qapp, tmp_path):
    project_path = tmp_path / "proj.blunder"
    proj = Project(path=project_path)
    proj.save()

    e = Explorer()
    e.set_project(proj)

    e._on_item_clicked(_new_script_item(e), 0)
    e._on_item_clicked(_new_script_item(e), 0)
    e._on_item_clicked(_new_script_item(e), 0)

    assert (tmp_path / "script.blx").exists()
    assert (tmp_path / "script_1.blx").exists()
    assert (tmp_path / "script_2.blx").exists()
    assert [s.name for s in proj.scripts] == ["script", "script_1", "script_2"]


def test_clicking_new_script_skipped_when_no_project_path(qapp, tmp_path):
    proj = Project()  # no path on disk

    e = Explorer()
    e.set_project(proj)
    e._on_item_clicked(_new_script_item(e), 0)

    assert proj.scripts == ()
    assert list(tmp_path.iterdir()) == []


def test_cancelling_new_file_dialog_is_a_noop(qapp, tmp_path, monkeypatch):
    project_path = tmp_path / "proj.blunder"
    proj = Project(path=project_path)
    proj.save()

    e = Explorer()
    e.set_project(proj)
    monkeypatch.setattr(e, "_prompt_file", lambda *a, **k: "")

    e._on_item_clicked(_new_file_item(e), 0)

    assert sorted(p.name for p in tmp_path.iterdir()) == ["proj.blunder"]


def test_no_symlink_when_project_has_no_path(
    qapp, tmp_path, monkeypatch, capsys
):
    proj = Project()  # no path on disk
    source = tmp_path / "asset.fbx"
    source.write_bytes(b"x")

    e = Explorer()
    e.set_project(proj)
    monkeypatch.setattr(e, "_prompt_file", lambda *a, **k: str(source))

    e._on_item_clicked(_new_file_item(e), 0)
    # No crash; no file linked anywhere we can check, but tmp_path
    # should still only contain the original source.
    assert sorted(p.name for p in tmp_path.iterdir()) == ["asset.fbx"]


def test_existing_target_with_same_link_is_reused(
    qapp, tmp_path, monkeypatch
):
    project_path = tmp_path / "proj.blunder"
    proj = Project(path=project_path)
    proj.save()

    source_dir = tmp_path / "external"
    source_dir.mkdir()
    source = source_dir / "asset.fbx"
    source.write_bytes(b"x")

    e = Explorer()
    e.set_project(proj)
    monkeypatch.setattr(e, "_prompt_file", lambda *a, **k: str(source))

    e._on_item_clicked(_new_file_item(e), 0)
    e._on_item_clicked(_new_file_item(e), 0)  # second time should be no-op

    link = tmp_path / "asset.fbx"
    assert link.is_symlink()


def test_existing_target_with_different_target_is_refused(
    qapp, tmp_path, monkeypatch, capsys
):
    project_path = tmp_path / "proj.blunder"
    proj = Project(path=project_path)
    proj.save()

    # Pre-existing regular file with the same name as the source
    (tmp_path / "asset.fbx").write_bytes(b"existing")

    other = tmp_path / "external" / "asset.fbx"
    other.parent.mkdir()
    other.write_bytes(b"other")

    e = Explorer()
    e.set_project(proj)
    monkeypatch.setattr(e, "_prompt_file", lambda *a, **k: str(other))

    e._on_item_clicked(_new_file_item(e), 0)

    # The pre-existing file should be untouched (not a symlink, original bytes)
    target = tmp_path / "asset.fbx"
    assert not target.is_symlink()
    assert target.read_bytes() == b"existing"


# --- Script run trigger ---

def _script_item(e: Explorer, name: str):
    scripts_node = _top_nodes(e)["Scripts"]
    for i in range(scripts_node.childCount()):
        child = scripts_node.child(i)
        if child.data(0, Explorer._ROLE_NAME) == name:
            return child
    return None


def test_script_rows_carry_kind_and_name(qapp):
    proj = Project()
    proj.add_script("geom_lib", "scripts/geom_lib.py")
    e = Explorer()
    e.set_project(proj)
    item = _script_item(e, "geom_lib")
    assert item is not None
    assert item.data(0, Explorer._ROLE_KIND) == Explorer._KIND_SCRIPT_ENTRY
    assert item.data(0, Explorer._ROLE_NAME) == "geom_lib"


def test_double_click_on_script_emits_run_request(qapp):
    proj = Project()
    proj.add_script("geom_lib", "scripts/geom_lib.py")
    e = Explorer()
    e.set_project(proj)

    captured: list[str] = []
    e.script_run_requested.connect(captured.append)
    e._on_item_double_clicked(_script_item(e, "geom_lib"), 0)
    assert captured == ["geom_lib"]


def test_double_click_on_new_script_does_not_emit(qapp):
    e = Explorer()
    e.set_project(Project())

    captured: list[str] = []
    e.script_run_requested.connect(captured.append)
    e._on_item_double_clicked(_new_script_item(e), 0)
    assert captured == []


def test_double_click_on_file_row_does_not_emit(qapp, tmp_path):
    path = str(FIXTURES / "triangle.fbx")
    proj = Project()
    proj.append(MeshLoadOp(path=path))
    e = Explorer()
    e.set_project(proj)

    files_node = _top_nodes(e)["Files"]
    file_item = files_node.child(1)  # 0 is [new file]

    captured: list[str] = []
    e.script_run_requested.connect(captured.append)
    e._on_item_double_clicked(file_item, 0)
    assert captured == []
