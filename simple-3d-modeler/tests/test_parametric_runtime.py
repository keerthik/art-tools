"""Tests for ``ParametricRuntime`` running real .blx samples."""

from __future__ import annotations

from pathlib import Path

import pytest

from Panels.parametric.runtime import ParametricRuntime


SAMPLES_DIR = Path(__file__).parent / "fixtures" / "parametric"


class TestRunSource:
    def test_returns_none_when_scene_never_set(self):
        runtime = ParametricRuntime()
        assert runtime.run_source("x = 1 + 2") is None

    def test_returns_meshdata_after_scene_set(self):
        runtime = ParametricRuntime()
        out = runtime.run_source("scene.set(Mesh.cube(size=1.0))")
        assert out is not None
        assert out.vertices.shape[1] == 3
        assert out.faces.shape[1] == 3

    def test_callback_receives_mesh(self):
        captured = []
        runtime = ParametricRuntime(on_scene_set=captured.append)
        runtime.run_source("scene.set(Mesh.cube(size=1.0))")
        assert len(captured) == 1
        assert captured[0].vertices.shape[1] == 3

    def test_callback_not_called_if_scene_unset(self):
        captured = []
        runtime = ParametricRuntime(on_scene_set=captured.append)
        runtime.run_source("x = 1 + 2")
        assert captured == []

    def test_syntax_error_propagates(self):
        runtime = ParametricRuntime()
        with pytest.raises(SyntaxError):
            runtime.run_source("def !!!:")

    def test_runtime_error_propagates(self):
        runtime = ParametricRuntime()
        with pytest.raises(NameError):
            runtime.run_source("scene.set(undefined_name)")

    def test_namespace_includes_numpy(self):
        runtime = ParametricRuntime()
        out = runtime.run_source(
            "scene.set(Mesh.merge(*[Mesh.cube(size=1.0).translate(x=a) "
            "for a in np.linspace(0.0, 4.0, 3)]))"
        )
        assert out is not None
        # 3 unit cubes' worth of vertices.
        assert out.vertices.shape[0] == 24 * 3


class TestSamples:
    @pytest.mark.parametrize("filename", [
        "sample1_cube.blx",
        "sample2_table.blx",
        "sample3_ladder.blx",
        "sample4_fan.blx",
    ])
    def test_sample_renders_non_empty_mesh(self, filename):
        runtime = ParametricRuntime()
        out = runtime.run_file(SAMPLES_DIR / filename)
        assert out is not None, f"{filename} did not call scene.set"
        assert out.vertices.shape[0] > 0, f"{filename} produced no vertices"
        assert out.faces.shape[0] > 0, f"{filename} produced no faces"

    def test_sample1_aabb_is_two_unit_cube(self):
        runtime = ParametricRuntime()
        out = runtime.run_file(SAMPLES_DIR / "sample1_cube.blx")
        assert out is not None
        mn = out.vertices.min(axis=0)
        mx = out.vertices.max(axis=0)
        assert (mn == -1.0).all()
        assert (mx == +1.0).all()

    def test_sample2_table_has_top_above_legs(self):
        runtime = ParametricRuntime()
        out = runtime.run_file(SAMPLES_DIR / "sample2_table.blx")
        assert out is not None
        # Top is centered at y=0.75, thickness 0.1 → y ∈ [0.7, 0.8].
        # Legs are centered at y=0 with height 0.75 → y ∈ [-0.375, 0.375].
        assert out.vertices[:, 1].max() > 0.79
        assert out.vertices[:, 1].min() < -0.37
