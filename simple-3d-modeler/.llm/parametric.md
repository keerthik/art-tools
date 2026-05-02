# Parametric Panel — Feature Roadmap

A new dockable panel, `parametric_panel`, that exposes a Python-syntax code
editor where the user defines meshes and performs scene operations in code.
The panel turns the modeler into a parametric / scripted environment: edits
to the script re-evaluate and update the viewport.

> **Language design lives in [`sample_parametric_script.md`](sample_parametric_script.md).**
> That file is the working document for the surface syntax/semantics of `.blx`
> scripts (the file format consumed by this panel). Iterate on syntax,
> conventions, and primitive naming there first; promote stable decisions
> into this roadmap and into the runtime/api implementation.

## Goal

A `Parametric` panel (a `BlunderWidget`) sitting alongside `Console`,
`Outliner`, `Properties`, and `Tools` in the dock system, providing:

- A multi-line text editor with monospace font.
- Python syntax highlighting (keywords, builtins, strings, numbers, comments,
  decorators, function/class names).
- An execute action (run the buffer) that evaluates the script in a sandbox-ish
  namespace and pushes resulting meshes into the viewport's `Workspace`.
- Inline error reporting via the existing `Console` (stdout/stderr capture
  already routes there).
- Persistence of the script buffer across sessions via `Workspace`.

## Non-goals (initial scope)

- Full IDE features: autocompletion, go-to-definition, linting, multi-file
  projects, diagnostics gutter.
- Live re-evaluation on every keystroke (start with explicit run; consider
  debounced auto-run later as a preference).
- Undo across script + direct viewport edits as a unified history. Direct
  viewport mesh editing isn't a feature yet, so this isn't pressing.
- Sandboxing for untrusted code. The script runs with full `Workspace` access.

## Architecture

### File layout

```
Panels/
  parametric_panel.py         # Parametric(BlunderWidget) — top-level panel
  parametric/
    __init__.py
    editor.py                 # QPlainTextEdit subclass + line numbers
    highlighter.py            # QSyntaxHighlighter for Python
    runtime.py                # script execution + API exposure
    api.py                    # the user-facing pythonic API (Mesh, scene, ...)
```

Splitting into a subpackage keeps `parametric_panel.py` thin and lets the
runtime / API be unit-tested without instantiating Qt widgets.

### Integration points

- **`main.py`** — instantiate `Parametric(workspace=..., console=...)` and
  register it with `DockManager`. Default dock area: right side, tabbed with
  `Properties`. Add to the View menu (auto-handled by current loop over
  `self.docks.panels`).
- **`Workspace`** — add `parametric_script` (str) get/set so the buffer
  persists across sessions in `.3dworkspace.json`. Pattern matches the
  existing `last_file` / `lit` properties.
- **`Console`** — script `print()` calls already route to the console because
  `Console` swaps `sys.stdout` globally. Tracebacks from script execution
  should be formatted via `traceback.format_exc()` and written to `stderr`
  so the existing colorizer kicks in.
- **`viewport`** — the runtime needs a way to push generated `MeshData` into
  the viewport. Easiest: extend `Viewport` with a `set_mesh(mesh_data)` /
  `add_mesh(mesh_data, name=...)` method that bypasses the file loader.
  Currently `Viewport.load_mesh` is path-driven; factor out the data path.
- **`input_manager`** — execute action goes through `InputManager` per the
  project rule. Command name: `parametric.run`. Default binding (added to
  `assets/config/keybindings.json` and `assets/defaults/keybindings.json`):
  `ctrl+enter` (only fires while the parametric editor has focus — `when`
  clause once context support exists; until then, the panel can intercept
  the shortcut locally).

### Preferences

Encode the following as preferences (per project rule for hardcoded state):

- `parametric.font_family` (default `"Consolas"`).
- `parametric.font_size` (default `11`).
- `parametric.tab_width` (default `4`).
- `parametric.auto_run` (default `false`) — reserved; not implemented in M1.
- `parametric.theme` (default `"dark"`) — reserved; one theme to start.

These go into `Core/preferences.py`'s `DEFAULTS` dict and
`assets/config/preferences.json` + `assets/defaults/preferences.json`.

## User-facing API (initial)

> The shape of this API — naming, transform style, scene model — is being
> iterated in [`sample_parametric_script.md`](sample_parametric_script.md).
> The snippet below is the M1 baseline; treat the sample-script doc as the
> source of truth for in-flight language decisions.

The runtime executes the buffer with a namespace seeded from `api.py`:

```python
# numpy is exposed as np for vertex/face arrays
import numpy as np

# A mesh object that wraps MeshData
cube = Mesh.cube(size=2.0)
plane = Mesh.plane(size=5.0, subdivisions=10)

# Primitive constructors return Mesh objects
sphere = Mesh.sphere(radius=1.0, segments=32)

# Scene assignment — what the viewport renders
scene.set(cube)              # replaces current mesh
# scene.add(sphere, name="s") # multi-mesh — deferred until viewport supports it
```

`Mesh` is a thin wrapper around `FileInterfaces.base.MeshData` that adds
constructor classmethods (`cube`, `plane`, `sphere`, `cylinder`, etc.) and
basic ops (translate, scale, rotate, merge). Implementations live in
`Panels/parametric/api.py`; they produce numpy arrays compatible with the
existing `MeshData(vertices, normals, faces)` shape.

`scene` is a small object handed to the script with a reference to the
`Viewport` and `Workspace`. Calling `scene.set(mesh)` triggers the
viewport's data-driven update path.

## Syntax highlighting

`QSyntaxHighlighter` subclass with rule-based regex highlighting:

- Keywords: `import`, `from`, `def`, `class`, `if`, `elif`, `else`, `for`,
  `while`, `return`, `yield`, `with`, `as`, `try`, `except`, `finally`,
  `raise`, `pass`, `break`, `continue`, `lambda`, `None`, `True`, `False`,
  `and`, `or`, `not`, `in`, `is`, `global`, `nonlocal`.
- Builtins: `print`, `len`, `range`, `list`, `dict`, `set`, `tuple`, `int`,
  `float`, `str`, `bool`, `enumerate`, `zip`, `map`, `filter`.
- API names: `Mesh`, `scene`, `np` (highlighted as a distinct "api" group).
- Strings: single-quoted, double-quoted, triple-quoted (multi-line state).
- Numbers: int, float, hex, scientific.
- Comments: `# ...` to end of line.
- Decorators: `@name`.
- Function/class def names: capture group on `def NAME` / `class NAME`.

Color palette matches the Console's dark theme (`#1e1e1e` background) so the
two panels read as a unified scripting surface.

## Editor widget

`QPlainTextEdit` (not `QTextEdit`) for performance and easier line-based
operations:

- Line number area painted in `paintEvent`.
- Current-line highlight.
- Tab inserts spaces (width from preference).
- Auto-indent on Enter (match leading whitespace of previous line; add one
  indent after lines ending in `:`).
- `Ctrl+/` toggles `# ` line comment on selection.
- Bracket matching highlight (defer to M2).

Built-in QSyntaxHighlighter attaches to the document.

## Execution model

`runtime.py`:

```python
class ParametricRuntime:
    def __init__(self, viewport, workspace, console):
        self._viewport = viewport
        self._workspace = workspace
        self._console = console

    def run(self, source: str) -> bool:
        """Compile and execute *source*. Returns True on success."""
        ns = self._make_namespace()
        try:
            code = compile(source, "<parametric>", "exec")
            exec(code, ns, ns)
        except SyntaxError:
            traceback.print_exc()  # routed to Console via stderr
            return False
        except Exception:
            traceback.print_exc()
            return False
        return True

    def _make_namespace(self) -> dict:
        # Seed with numpy, Mesh, scene; isolate per run
        ...
```

Execution runs on the main thread (Qt). Long-running scripts will block the
UI; M1 accepts this. Threaded execution with cancel is a follow-up.

## Persistence

`Workspace` gains:

- `parametric_script: str` (default `""`).
- Optional `parametric_cursor: int` (caret position) — nice-to-have.

The panel reads on init, writes on edit (debounced) or on `closeEvent` /
`save_layout`.

## Tests

Per the global memory rule (verify via tests, not inline scripts), and the
"prefer general utilities" rule, structure tests around the runtime and
API rather than the Qt panel:

- `tests/test_parametric_runtime.py` — `ParametricRuntime.run` with valid
  scripts, syntax errors, runtime errors, scene assignment side effects
  (using a fake viewport that records `set_mesh` calls).
- `tests/test_parametric_api.py` — `Mesh.cube`, `Mesh.plane`, `Mesh.sphere`
  produce `MeshData` with correct shapes and types; transforms compose
  correctly.
- `tests/test_parametric_highlighter.py` — given a source string and the
  highlighter, assert the produced format ranges (instantiate a
  `QSyntaxHighlighter` against a `QTextDocument`; no panel needed).
- `tests/test_parametric_panel.py` — smoke test that the panel constructs,
  registers via `DockManager`, and round-trips a script through `Workspace`
  (mirrors `test_dock_system.py`).

## Milestones

### M1 — Static scripting (MVP)
1. `Parametric` panel with `QPlainTextEdit`, dark theme, monospace.
2. `PythonHighlighter` with keywords / strings / numbers / comments.
3. `ParametricRuntime` with `Mesh.cube` and `scene.set` only.
4. `Viewport.set_mesh(mesh_data)` data-path entry point.
5. `parametric.run` command + `ctrl+enter` binding via `input_manager`.
6. Persist script buffer in `Workspace`.
7. Tests for runtime + cube primitive + workspace round-trip.

### M2 — Usable parametric workflow
1. Line numbers, current-line highlight, auto-indent, comment toggle.
2. Expanded `Mesh` library: `plane`, `sphere`, `cylinder`, `cone`, `torus`.
3. Mesh ops: `translate`, `scale`, `rotate`, `merge`.
4. Preferences (`parametric.font_family`, `font_size`, `tab_width`).
5. Highlighter coverage: triple-quoted strings, decorators, def/class names,
   API name group.

### M3 — Polish
1. Bracket matching, find/replace within the editor.
2. Optional auto-run on idle (`parametric.auto_run` preference).
3. Threaded execution with a "running…" indicator and cancel.
4. Multi-mesh scene + named entries (requires viewport multi-mesh support).
5. Snippet menu / template insert (e.g. starter scripts).

## Open questions

- Multi-mesh scene: the current `Viewport` holds a single `MeshData`. Do we
  extend it now (impacts M1's `scene.set` shape) or constrain `scene.set`
  to single-mesh until viewport supports more? **Default assumption:** start
  single-mesh in M1; introduce `scene.add` / named entries in M3.
- Should the panel default to tabbed-with-Console (bottom) or
  tabbed-with-Properties (right)? Right side gives more vertical room for
  code; bottom keeps it close to console output. **Default assumption:**
  right-side, tabbed with `Properties`.
- Auto-import policy: do we want `from math import *` in the script
  namespace, or keep it explicit? **Default assumption:** explicit; only
  `np`, `Mesh`, `scene` are pre-bound.

## Prior art

This space is well-trodden. The design below has been informed by these
tools and standards, prioritized by overlap with the project's stated focus:
hard-surface modeling and game/animation pipelines.

### Code-based hard-surface / CAD

- **OpenSCAD** (`.scad`) — declarative CSG, the canonical "code-as-model"
  tool. Custom DSL. Strength: simplicity, ubiquity in maker / 3D-printing.
  Weakness: no first-class data, awkward scoping, slow legacy boolean engine.
- **CadQuery** (Python) — fluent, immutable API on top of OpenCascade
  (B-rep). `Workplane().box(1,1,1).edges("|Z").fillet(0.1)`. Strong in
  mechanical CAD. Closest match to the chaining style we're heading toward
  in `sample_parametric_script.md`.
- **build123d** (Python) — modern CadQuery-adjacent rewrite, more pythonic
  context-manager flow (`with BuildPart(): Box(1,1,1)`). Same OCCT backend.
- **JSCAD / OpenJSCAD** (JS) — CSG library + browser editor. Functional
  primitives + transforms, mesh-based (not B-rep). Closer in spirit to
  what we'll initially ship since we are mesh-only.
- **Replicad** (TS) — OCCT compiled to WASM with a CadQuery-style API in
  the browser. Proves B-rep CAD can ship inside a small editor.
- **SolidPython / SolidPython2** — Python that emits OpenSCAD source.
  Useful reference for "Python as the surface language" decisions.
- **FreeCAD** — full Python-scriptable CAD with a parametric feature tree
  and constraint sketcher. Heavier than what we want, but its sketcher is
  the reference for parametric-with-constraints.
- **ImplicitCAD** (Haskell) — implicit/SDF-based CSG. Reference for "what
  does a script-only modeler look like when geometry is a function?"

### Implicit / SDF / functional

- **libfive** + **Curv** — Curv is a small functional language
  (`union(box(1) sphere(0.5))`) compiled to a libfive SDF and meshed.
  Strongest case for SDF as the underlying representation; produces
  organic and hard-surface forms uniformly.
- **Manifold** — modern, Apache-2.0, robust mesh boolean engine (used by
  JSCAD, OpenSCAD 2.0, Onshape). The default recommendation when CSG lands.
- **Inigo Quilez SDF primitives** — de-facto reference for SDF math
  (rounded boxes, smooth-min unions, etc.); widely copied into other tools.

### Game / animation pipelines (procedural scripting)

- **Blender `bpy`** — full Python API over Blender's scene/mesh/modifier
  graph. Imperative, side-effect heavy. The most widely used "DCC +
  scripting" combo in indie game dev.
- **Blender Geometry Nodes** — node-based procedural geometry, Python-
  bindable. Modular by design (node groups = reusable components). The
  best reference for "parametric component" semantics.
- **Houdini (VEX / Python / HDK)** — node graph + per-node code; HDAs
  (Houdini Digital Assets) are the gold standard for shippable parametric
  components. Houdini Engine embeds HDAs into Unreal / Unity at runtime.
- **Maya (Python / MEL)** — scriptable DCC, rigging/animation focused.
- **3ds Max (MAXScript / Python)** — long history of procedural-building
  scripts (city generators, Greeble, etc.) for hard-surface game art.
- **Unreal Engine** — Blueprints (visual) + C++ + editor-only Python +
  **Verse** (new declarative language for UEFN). PCG (Procedural Content
  Generation) framework is the in-engine analogue of Geometry Nodes.
- **Unity** — C#, ProBuilder (in-editor hard-surface), Houdini Engine for
  parametric content.
- **Roblox Luau** — Lua dialect for in-engine geometry/behavior scripting.

### Scene-description / interchange standards

- **OpenUSD (`.usda` / `.usdc` / `.usdz`)** — Pixar's open scene-description
  standard; the de-facto interchange format for film + game pipelines
  (NVIDIA Omniverse, Apple RealityKit, Unreal, Unity). Hierarchical,
  composable (layers, references, variants). USDA is human-readable text.
- **glTF 2.0 (`.gltf` / `.glb`)** — Khronos runtime delivery format; the
  "JPEG of 3D". Y-up, meters, PBR materials, skinned animation. First-class
  for web and game-engine import.
- **FBX** — Autodesk's interchange format (already supported via ufbx).
  Animation/skinning workhorse despite being closed.
- **Alembic (`.abc`)** — open animation-cache format; baked geometry over
  time.
- **MaterialX** — open standard for material/shader graph interchange,
  adopted by USD, Maya, Houdini, Unreal.
- **OpenVDB** — volumetric data standard (smoke / fluid caches).
- **STEP / IGES** — precision CAD interchange (B-rep). Out of scope for a
  mesh-based tool but worth knowing if we ever add OCCT.

### Honourable mention

- **POV-Ray SDL** — text scene description (1990s); the original
  "scene as code".
- **RenderMan RIB** — scene description for film rendering; superseded
  in many pipelines by USD.
- **Collada (`.dae`)** — XML interchange; largely supplanted by glTF.

## Recommendations: what to support for modular scripting

Pulling from the above, the recommendations the design should converge on:

### API style — borrow from CadQuery / build123d

- **Fluent, immutable transforms** (`Mesh.cube().translate(...).rotate(...)`).
  Already the direction in `sample_parametric_script.md`. Matches CadQuery /
  build123d / JSCAD; reads well, no ambient state.
- **No global "current object"** (avoid OpenSCAD's modifier-stack pitfall).
  `scene.set(...)` is the only place implicit state exists.
- **Python-syntax compatible** while we use `exec`. Defer a custom parser /
  Curv-style DSL to a later milestone — the cost/benefit isn't there yet.

### Geometry backend — adopt Manifold for CSG

- When boolean ops land (Sample 5 in the language doc), **use Manifold**
  (`pip install manifold3d`). Modern consensus engine: Apache-2.0, robust,
  fast, used by JSCAD / OpenSCAD 2.0 / Onshape. Avoids the fragility of
  older CSG libraries.
- Stay mesh-based for now. Adopting OCCT (B-rep) is a major commitment and
  duplicates what CadQuery/build123d already do well — pick that fight only
  if precision CAD becomes an explicit goal.

### Coordinate / unit conventions — match glTF

- **Y-up, right-handed, meters** — already the viewport convention, and
  matches glTF / Three.js / Unity. Best fit for the stated game-dev focus.
  (Blender / Houdini are Z-up; we trade interop with them for interop with
  runtime engines.)
- Bare numbers = meters; offer `mm()` / `cm()` / `inch()` helpers as in
  CadQuery for scripts that prefer mechanical units.

### Modularity — borrow from Geometry Nodes / HDAs

The most important question for "modular scripting" is: how does one
`.blx` file consume another? Recommendation:

- **`.blx` files are importable as components.** A script that ends with
  `scene.set(...)` runs as a top-level scene; a script that defines a
  callable (e.g. `def build(**params): ...` or a `@component` decorator)
  can be imported by another `.blx` and called with parameters.
- **Top-level constants are the public parameters** (already noted in
  Sample 3 of the language doc). When a `.blx` is imported, its constants
  become the keyword arguments of `build()`. This is the Geometry-Nodes /
  HDA pattern in Python clothing.
- Defer cross-script imports to **M3+**. M1/M2 ship single-file scripts.

### Standards to interop with

In priority order for a game-dev-focused mesh modeler:

1. **glTF 2.0 export (and import)** — highest ROI. Drop a mesh straight
   into Three.js / Unity / Unreal / Godot. Use `pygltflib` (or write the
   binary path directly — it is a small spec). PBR materials when materials
   land.
2. **USD export** — pipeline-grade interop for users in larger teams /
   Omniverse / Apple workflows. Use the official `usd-core` Python wheel.
   Even USDA-only export covers most needs.
3. **STL / OBJ export** — trivial to add, useful for 3D printing and as
   the lowest-common-denominator. STL ASCII can be one screen of code.
4. **FBX import already exists** (via ufbx); FBX export has no good open
   writer — punt unless a user explicitly asks.

### Where this lands in the milestones

- **M2** — adopt Manifold for booleans; add `mm/cm/inch` unit helpers; ship
  a `gltf_export(mesh, path)` API (one-mesh case is trivial).
- **M3** — `.blx`-as-component import (Geometry Nodes / HDA-style); USD
  export; MaterialX-aware material objects when materials are introduced.
- **Future** — a node-graph view over a `.blx` (the Houdini / Geometry
  Nodes equivalent: same data, two views), and/or a Curv-style implicit
  layer for organic forms. Both are large efforts; revisit only if user
  scripts start hitting walls of mesh-based CSG.
