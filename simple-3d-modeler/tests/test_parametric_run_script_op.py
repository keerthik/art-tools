"""Tests for ``parametric.run_script`` — the op that replays a .blx file."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from Project import Project
from Project.operations import lookup
from Project.operations.base import ApplyContext
from Project.operations.parametric_ops import ParametricRunScriptOp
from Project.state import SceneState


SAMPLES_DIR = Path(__file__).parent / "fixtures" / "parametric"


class TestRegistryAndParams:
    def test_registered_under_type_name(self):
        assert lookup("parametric.run_script") is ParametricRunScriptOp

    def test_round_trip_params(self):
        op = ParametricRunScriptOp(path="script.blx")
        assert op.to_params() == {"path": "script.blx"}
        again = ParametricRunScriptOp.from_params(op.to_params())
        assert again.path == "script.blx"

    def test_referenced_paths(self):
        op = ParametricRunScriptOp(path="script.blx")
        assert op.referenced_paths() == ["script.blx"]

    def test_describe(self):
        op = ParametricRunScriptOp(path="my/script.blx")
        assert "my/script.blx" in op.describe()


class TestApply:
    def test_apply_runs_sample_and_sets_mesh(self):
        op = ParametricRunScriptOp(path=str(SAMPLES_DIR / "sample1_cube.blx"))
        state = op.apply(SceneState.empty(), ApplyContext())
        assert state.mesh is not None
        assert state.mesh.vertices.shape[0] > 0

    def test_apply_resolves_relative_to_project_dir(self):
        op = ParametricRunScriptOp(path="sample1_cube.blx")
        ctx = ApplyContext(project_dir=SAMPLES_DIR)
        state = op.apply(SceneState.empty(), ctx)
        assert state.mesh is not None
        # Sample 1 is a 2.0 cube centered at origin.
        assert state.mesh.vertices.min() == -1.0
        assert state.mesh.vertices.max() == +1.0

    def test_apply_missing_file_raises(self, tmp_path):
        op = ParametricRunScriptOp(path=str(tmp_path / "does_not_exist.blx"))
        with pytest.raises(FileNotFoundError):
            op.apply(SceneState.empty(), ApplyContext())

    def test_apply_script_without_scene_set_raises(self, tmp_path):
        path = tmp_path / "noop.blx"
        path.write_text("x = 1 + 2\n")
        op = ParametricRunScriptOp(path=str(path))
        with pytest.raises(RuntimeError, match="did not call scene.set"):
            op.apply(SceneState.empty(), ApplyContext())

    def test_apply_propagates_script_errors(self, tmp_path):
        path = tmp_path / "broken.blx"
        path.write_text("scene.set(undefined_thing)\n")
        op = ParametricRunScriptOp(path=str(path))
        with pytest.raises(NameError):
            op.apply(SceneState.empty(), ApplyContext())


class TestProjectIntegration:
    def test_append_replays_to_state_with_mesh(self, tmp_path):
        proj_path = tmp_path / "p.blunder"
        # Drop a sample script next to the project file so the relative
        # path resolves through ApplyContext.project_dir.
        script_src = (SAMPLES_DIR / "sample1_cube.blx").read_text()
        (tmp_path / "cube.blx").write_text(script_src)

        proj = Project(path=proj_path)
        proj.add_script("cube", "cube.blx")
        proj.append(ParametricRunScriptOp(path="cube.blx"))

        assert proj.state.mesh is not None
        assert proj.state.mesh.vertices.shape[0] > 0

    def test_save_and_reload_replays_script(self, tmp_path):
        proj_path = tmp_path / "p.blunder"
        script_src = (SAMPLES_DIR / "sample1_cube.blx").read_text()
        (tmp_path / "cube.blx").write_text(script_src)

        proj = Project(path=proj_path)
        proj.add_script("cube", "cube.blx")
        proj.append(ParametricRunScriptOp(path="cube.blx"))
        proj.save()

        # The saved JSON carries the op verbatim.
        with open(proj_path) as f:
            data = json.load(f)
        ops = data["operations"]
        assert len(ops) == 1
        assert ops[0]["type"] == "parametric.run_script"
        assert ops[0]["params"] == {"path": "cube.blx"}

        # Reloading replays and reproduces the mesh.
        loaded = Project.load(proj_path)
        assert loaded.state.mesh is not None
        assert loaded.state.mesh.vertices.shape[0] > 0

    def test_edit_blx_on_disk_propagates_on_replay(self, tmp_path):
        proj_path = tmp_path / "p.blunder"
        blx_path = tmp_path / "shape.blx"
        blx_path.write_text("scene.set(Mesh.cube(size=2.0))\n")

        proj = Project(path=proj_path)
        proj.append(ParametricRunScriptOp(path="shape.blx"))
        small_max = proj.state.mesh.vertices.max()
        assert small_max == 1.0  # half of 2.0

        # Edit the .blx, then force a replay via undo+redo.
        blx_path.write_text("scene.set(Mesh.cube(size=4.0))\n")
        proj.undo()
        proj.redo()
        big_max = proj.state.mesh.vertices.max()
        assert big_max == 2.0  # half of 4.0
