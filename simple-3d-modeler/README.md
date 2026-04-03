# Simple 3D Modeler

A lightweight Python GUI tool for simple 3D modeling, aimed at game development workflows.

## Features (Planned)

- Basic primitive creation (cubes, spheres, cylinders, planes)
- Vertex/edge/face editing
- Simple material/color assignment
- Export to common game-ready formats (OBJ, glTF)
- Dockable panel system (viewport, outliner, properties, tools, console)

## Requirements

- Python 3.10+
- PySide6

## Usage

```bash
pip install PySide6
python main.py
```

## Tests

```bash
pip install pytest
pytest
```

## Structure

```
simple-3d-modeler/
├── dock_system.py     # Dockable panel system (DockPanel, DockManager)
├── main.py            # Application entry point and default layout
└── tests/
    ├── conftest.py        # Shared test fixtures
    └── test_dock_system.py
```
