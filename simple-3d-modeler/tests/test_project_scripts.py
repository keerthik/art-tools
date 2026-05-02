"""Tests for Project's referenced-scripts API and serialization."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from Project import Project, ScriptRef


class TestAddRemove:
    def test_initially_empty(self):
        proj = Project()
        assert proj.scripts == ()

    def test_add_script_returns_ref_and_marks_dirty(self):
        proj = Project()
        ref = proj.add_script("geom_lib", "scripts/geom_lib.py")
        assert isinstance(ref, ScriptRef)
        assert ref.name == "geom_lib"
        assert ref.path == "scripts/geom_lib.py"
        assert proj.scripts == (ref,)
        assert proj.is_dirty

    def test_add_script_rejects_duplicate_name(self):
        proj = Project()
        proj.add_script("a", "a.py")
        with pytest.raises(ValueError, match="already registered"):
            proj.add_script("a", "different.py")

    def test_add_script_rejects_empty_name(self):
        proj = Project()
        with pytest.raises(ValueError, match="non-empty"):
            proj.add_script("", "a.py")

    def test_remove_script(self):
        proj = Project()
        proj.add_script("a", "a.py")
        proj.add_script("b", "b.py")
        proj.remove_script("a")
        assert [s.name for s in proj.scripts] == ["b"]
        assert proj.is_dirty

    def test_remove_unknown_raises(self):
        proj = Project()
        with pytest.raises(KeyError):
            proj.remove_script("missing")

    def test_has_script(self):
        proj = Project()
        proj.add_script("a", "a.py")
        assert proj.has_script("a") is True
        assert proj.has_script("b") is False


class TestPathResolution:
    def test_relative_path_stored_relative(self, tmp_path):
        proj = Project(path=tmp_path / "p.blunder")
        ref = proj.add_script("a", "scripts/a.py")
        assert ref.path == "scripts/a.py"

    def test_absolute_under_project_dir_stored_relative(self, tmp_path):
        proj = Project(path=tmp_path / "p.blunder")
        abs_path = tmp_path / "scripts" / "a.py"
        abs_path.parent.mkdir(parents=True)
        abs_path.write_text("# script")
        ref = proj.add_script("a", abs_path)
        assert ref.path == "scripts/a.py"

    def test_absolute_outside_project_dir_kept_absolute(self, tmp_path):
        proj_dir = tmp_path / "proj"
        proj_dir.mkdir()
        outside = tmp_path / "shared" / "lib.py"
        outside.parent.mkdir()
        outside.write_text("# lib")
        proj = Project(path=proj_dir / "p.blunder")
        ref = proj.add_script("lib", outside)
        assert Path(ref.path).is_absolute()
        assert Path(ref.path).resolve() == outside.resolve()

    def test_script_path_resolves_relative_against_project_dir(self, tmp_path):
        proj = Project(path=tmp_path / "p.blunder")
        proj.add_script("a", "scripts/a.py")
        resolved = proj.script_path("a")
        assert resolved == (tmp_path / "scripts" / "a.py").resolve()

    def test_script_path_unknown_returns_none(self, tmp_path):
        proj = Project(path=tmp_path / "p.blunder")
        assert proj.script_path("missing") is None


class TestSerialization:
    def test_save_writes_scripts_block(self, tmp_path):
        proj = Project(path=tmp_path / "p.blunder")
        proj.add_script("a", "scripts/a.py")
        proj.add_script("b", "scripts/b.py")
        proj.save()
        with open(tmp_path / "p.blunder") as f:
            data = json.load(f)
        assert data["scripts"] == [
            {"name": "a", "path": "scripts/a.py"},
            {"name": "b", "path": "scripts/b.py"},
        ]

    def test_round_trip_preserves_scripts(self, tmp_path):
        path = tmp_path / "p.blunder"
        proj = Project(path=path)
        proj.add_script("a", "scripts/a.py")
        proj.add_script("b", "scripts/b.py")
        proj.save()

        loaded = Project.load(path)
        assert [s.name for s in loaded.scripts] == ["a", "b"]
        assert [s.path for s in loaded.scripts] == ["scripts/a.py", "scripts/b.py"]
        assert loaded.is_dirty is False

    def test_load_handles_missing_scripts_key(self, tmp_path):
        path = tmp_path / "p.blunder"
        path.write_text(json.dumps({
            "version": Project.SCHEMA_VERSION,
            "operations": [],
            "head": 0,
        }))
        loaded = Project.load(path)
        assert loaded.scripts == ()

    def test_load_skips_duplicate_names(self, tmp_path, capsys):
        path = tmp_path / "p.blunder"
        path.write_text(json.dumps({
            "version": Project.SCHEMA_VERSION,
            "scripts": [
                {"name": "a", "path": "first.py"},
                {"name": "a", "path": "second.py"},
            ],
            "operations": [],
            "head": 0,
        }))
        loaded = Project.load(path)
        assert len(loaded.scripts) == 1
        assert loaded.scripts[0].path == "first.py"
        assert "Duplicate script name" in capsys.readouterr().err
