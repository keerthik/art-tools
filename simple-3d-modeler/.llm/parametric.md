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
