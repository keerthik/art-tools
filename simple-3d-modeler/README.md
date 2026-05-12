# Blunder

A lightweight Python GUI tool for simple 3D modeling, aimed at game development workflows.

## Features

- 3D viewport with orbit/pan/zoom mouse controls
- FBX (binary) and Blender `.blend` file loading with unlit/lit mesh display
- Project files (`.blunder`) — operation history with undo/redo and editable past ops; replay regenerates the scene. May reference Python scripts holding parametric definitions.
- Parametric `.blx` scripts — Python-syntax scripts that build meshes via a small `Mesh` API (`cube`, `box`, `cylinder`, `translate`, `rotate`, `merge`) and hand the result to `scene.set(...)`. Double-click a registered script in the Explorer to append a `parametric.run_script` op; the file is re-read on every replay so on-disk edits propagate.
- Dockable panel system (viewport, outliner, explorer, properties, console). The Outliner panel lists the current project's operation stack with the redo tail dimmed; the Explorer panel lists every external file (referenced by `mesh.load` ops) and registered script in the project. Each Explorer group has a dim `[new file]` / `[new script]` row at the top: `[new file]` opens a file picker and symlinks the chosen file into the project directory; `[new script]` creates an empty `.blx` file (`script.blx`, `script_1.blx`, ...) next to the project file and registers it as a script. Double-clicking an existing script row runs it through the parametric runtime.
- Console panel with colored Python traceback output and captured stdout/stderr; right-click for a context menu with **Clear** to empty the log
- Pluggable file format system — add new formats by dropping a module into `FileInterfaces/`
- Supported formats shown in viewport when no file is loaded
- VS Code-style keybindings via `assets/config/keybindings.json` with per-axis scale factors
- Operation catalog (`assets/defaults/operations.json`) groups all tool operations by category and flags which ones are recorded in the project file
- User preferences (`assets/config/preferences.json`) for zoom/pan/rotate speed and default camera
- **View > Lit** toggle for soft lighting (high ambient, no specular)
- **R** key resets viewport to configurable default camera
- Workspace persistence (last project, last imported file, last folder, window/dock layout)

### Planned

- Vertex/edge/face editing
- Simple material/color assignment
- Export to common game-ready formats (OBJ, glTF)
- Parametric panel — code editor with syntax highlighting that drives the same `parametric.run_script` flow currently triggered from Explorer.

## Requirements

- [uv](https://docs.astral.sh/uv/) (Python 3.12 is pinned and managed by uv)

## Setup

```bash
uv sync
```

## Usage

```bash
uv run python main.py
```

**Projects** (`.blunder` files) record an ordered history of mesh operations:

- **File > New Project** (Ctrl+N) — start an empty project
- **File > Open Project...** (Ctrl+Shift+O) — load a `.blunder` file; the scene is rebuilt by replaying its operations
- **File > Save Project** (Ctrl+S) / **Save Project As...** (Ctrl+Shift+S)
- **File > Import Mesh...** (Ctrl+O) — import an FBX/blend; appends a `mesh.load` op to the current project
- **File > Undo** (Ctrl+Z) / **Redo** (Ctrl+Shift+Z) — move through the project's operation history

Supported import formats are determined at runtime by the `FileInterfaces/` modules (currently: FBX (binary), Blender). The last opened project is reopened automatically on launch.

### Parametric scripts (`.blx`)

A `.blx` file is a Python-syntax script evaluated against a small mesh API. The runtime exposes:

- `Mesh.cube(size)`, `Mesh.box(size)` — axis-aligned primitives centered at origin (`size` is a scalar or `(x, y, z)` tuple).
- `Mesh.cylinder(radius, height, segments=32)` — Y-axis cylinder centered at origin.
- `mesh.translate(x, y, z)`, `mesh.rotate(x, y, z, radians=False)` — chainable, return new `Mesh`.
- `Mesh.merge(*meshes)` — concatenate meshes into one.
- `scene.set(mesh)` — declare the result for rendering.
- `np` — numpy, pre-bound for `np.linspace` and friends.

Y-up, right-handed; rotations in degrees by default.

Workflow:

1. Save a project (Explorer's `[new script]` row needs the project path on disk).
2. Click `[new script]` in the Explorer's Scripts group — creates `script.blx` (or `script_N.blx`) next to the project file and registers it.
3. Edit the script in your editor of choice. Sample bodies live in `tests/fixtures/parametric/sample{1..4}_*.blx`.
4. Double-click the script row to run it. The result becomes the current scene and the run is recorded as a `parametric.run_script` op in the project's history (so undo/redo and save/reload work).

Reference: `.llm/sample_parametric_script.md` (language draft) and `.llm/parametric.md` (panel + runtime roadmap).

ASCII FBX files are not supported by the FBX loader. To convert an ASCII FBX to binary, use:

```bash
python -m tools.ascii_fbx_to_binary input.fbx.ascii output.fbx
```

### Viewport Controls

Default bindings (customizable via **File > Keybindings**):

- **Right-click drag** — Rotate (scales with mouse.x, mouse.y)
- **Shift (held)** — Show blue Z-axis line plus colored **X/Y/Z** labels at the grid edges and the top of the Z line
- **Shift+Right-click drag** — Turntable (yaw only, maintains pitch)
- **Middle-click drag** — Pan (scales with mouse.x)
- **Scroll wheel** — Zoom (scales with mouse.scroll_y)

### Configuration model

Both keybindings and preferences use a two-tier scheme:

- `assets/defaults/` — canonical defaults shipped with the build.
- `assets/config/` — user override file. Anything you put here wins; keys you omit fall through to `defaults/`. Editing via **File > Keybindings** / **File > Preferences** always opens the user file (never the defaults), creating an empty `[]` / `{}` if it doesn't yet exist.

For keybindings, an override entry whose `key` matches a default replaces that default; entries with new `key` values are added on top.

### Keybindings

Edit `assets/config/keybindings.json` (or via **File > Keybindings**). Bindings support a `scale` array to map mouse axes to the action:

```json
{ "key": "mouse.left", "command": "viewport.orbit", "scale": ["mouse.x", "mouse.y"] }
```

See `assets/defaults/key_names.json` for all valid key/axis names.

### Preferences

Edit `assets/config/preferences.json` (or via **File > Preferences**) to adjust navigation speeds and default camera:

```json
{
    "zoom_speed": 1.0, "pan_speed": 1.0, "rotate_speed": 1.0,
    "default_camera": {
        "position": [0.0, 0.0, 0.0],
        "rotation": [45.0, 30.0, 0.0],
        "distance": 5.0
    }
}
```

The `default_camera` controls what pressing **R** (viewport.reset) resets to. `rotation` is `[yaw, pitch, roll]` in degrees.

## Development

After making changes, re-sync dependencies and re-lock if `pyproject.toml` was modified:

```bash
uv lock
uv sync
```

### Tests

```bash
uv run pytest
```

### Adding a new file format

1. Create a new module in `FileInterfaces/` (e.g. `obj_support.py`)
2. Subclass `FileFormatSupport` from `FileInterfaces.base`
3. Set `supported_extensions = ["obj"]`
4. Implement the `load()` method returning a `MeshData`

The format is auto-discovered at startup — no registration needed.

### License note

`FileInterfaces/_blender_fbx/` vendors `parse_fbx.py` and `data_types.py` from
Blender's `io_scene_fbx` addon (GPL-2.0-or-later). Including this code makes the
combined project GPL-2.0-or-later as well. See `FileInterfaces/_blender_fbx/LICENSE.txt`
for details.

## Structure

```
simple-3d-modeler/
├── pyproject.toml             # Project metadata and dependencies
├── uv.lock                    # Locked dependency versions
├── .python-version            # Pinned Python version (3.12)
├── main.py                    # Application entry point and default layout
├── viewport.py                # 3D OpenGL viewport with unlit mesh rendering
├── workspace.py               # Workspace persistence (file, folder, layout)
├── Core/
│   ├── input_manager.py       # VS Code-style keybinding system
│   └── preferences.py         # PreferenceManager for user settings
├── Panels/
│   ├── panel_base.py          # BlunderWidget base class and BlunderMixin
│   ├── dock_system.py         # Dockable panel system (DockPanel, DockManager)
│   ├── console_panel.py       # Console panel (colored tracebacks, stdout capture)
│   ├── outliner_panel.py      # Outliner panel (project op stack with redo dimming)
│   ├── explorer_panel.py      # Explorer panel (referenced files + registered scripts; dbl-click runs script)
│   └── parametric/            # .blx runtime + Mesh/scene API (Qt-free; future panel)
│       ├── api.py             # Mesh primitives, transforms, merge; Scene proxy
│       └── runtime.py         # ParametricRuntime — compile + exec .blx
├── assets/
│   ├── icon.svg               # App icon (taskbar/dock, set at startup)
│   ├── config/
│   │   ├── keybindings.json   # User-editable keybindings with scale axes
│   │   └── preferences.json   # Navigation speed and user preferences
│   └── defaults/              # Canonical defaults shipped with the tool
│       ├── keybindings.json   # Default keybindings (mirrors config/)
│       ├── preferences.json   # Default preferences (mirrors config/)
│       ├── key_names.json     # Reference of valid key/axis names
│       └── operations.json    # Catalog of all tool operations (grouped)
├── FileInterfaces/
│   ├── __init__.py            # Auto-discovery and extension registry
│   ├── base.py                # FileFormatSupport base class, MeshData
│   ├── fbx_support.py         # Binary FBX loading via vendored Blender parser
│   ├── blend_support.py       # Blender .blend loading via blender-asset-tracer
│   └── _blender_fbx/          # Vendored Blender FBX parser (GPL-2.0-or-later)
├── Project/                   # Project file model (operation history, undo/redo)
│   ├── project.py             # Project: append/undo/redo/edit/save/load
│   ├── state.py               # SceneState (immutable, threaded through replay)
│   └── operations/            # Operation ABC + registry + built-in ops (mesh + parametric)
├── tools/
│   └── ascii_fbx_to_binary.py # ASCII FBX → binary FBX converter (CLI + API)
└── tests/
    ├── conftest.py                  # Shared fixtures (regenerates binary FBX from ASCII)
    ├── fixtures/triangle.fbx.ascii  # ASCII source for the test triangle
    ├── test_ascii_fbx_to_binary.py
    ├── test_core_config.py
    ├── test_dock_system.py
    ├── test_fbx_support.py
    ├── test_project.py
    ├── test_project_operations.py
    └── test_viewport.py
```
