# Simple 3D Modeler

A lightweight Python GUI tool for simple 3D modeling, aimed at game development workflows.

## Features

- 3D viewport with orbit/pan/zoom mouse controls
- FBX file loading with unlit mesh display
- Dockable panel system (viewport, outliner, properties, tools, console)
- Pluggable file format system — add new formats by dropping a module into `FileInterfaces/`
- Supported formats shown in viewport when no file is loaded

### Planned

- Basic primitive creation (cubes, spheres, cylinders, planes)
- Vertex/edge/face editing
- Simple material/color assignment
- Export to common game-ready formats (OBJ, glTF)
- Lit/shaded rendering modes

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

Open a model via **File > Open** (Ctrl+O). Supported formats are determined at runtime by the `FileInterfaces/` modules (currently: FBX).

### Viewport Controls

- **Left-click drag** — Rotate
- **Right-click drag** — Pan
- **Middle-click drag** — Zoom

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

## Structure

```
simple-3d-modeler/
├── pyproject.toml             # Project metadata and dependencies
├── uv.lock                    # Locked dependency versions
├── .python-version            # Pinned Python version (3.12)
├── dock_system.py             # Dockable panel system (DockPanel, DockManager)
├── main.py                    # Application entry point and default layout
├── viewport.py                # 3D OpenGL viewport with unlit mesh rendering
├── FileInterfaces/
│   ├── __init__.py            # Auto-discovery and extension registry
│   ├── base.py                # FileFormatSupport base class, MeshData
│   └── fbx_support.py         # FBX loading via trimesh
└── tests/
    ├── conftest.py            # Shared test fixtures
    └── test_dock_system.py
```
