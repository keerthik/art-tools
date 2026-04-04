# Simple 3D Modeler

A lightweight Python GUI tool for simple 3D modeling, aimed at game development workflows.

## Features (Planned)

- Basic primitive creation (cubes, spheres, cylinders, planes)
- Vertex/edge/face editing
- Simple material/color assignment
- Export to common game-ready formats (OBJ, glTF)
- Dockable panel system (viewport, outliner, properties, tools, console)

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

Open a model via **File > Open** (Ctrl+O). Supported formats: FBX, OBJ, glTF, GLB, STL, PLY, DAE.

### Viewport Controls

- **Left-click drag** — Rotate
- **Right-click drag** — Pan
- **Middle-click drag** — Zoom

## Tests

```bash
uv run pytest
```

## Structure

```
simple-3d-modeler/
├── pyproject.toml         # Project metadata and dependencies
├── uv.lock                # Locked dependency versions
├── .python-version        # Pinned Python version (3.12)
├── dock_system.py         # Dockable panel system (DockPanel, DockManager)
├── main.py                # Application entry point and default layout
├── viewport.py            # 3D OpenGL viewport with mesh loading
└── tests/
    ├── conftest.py        # Shared test fixtures
    └── test_dock_system.py
```
