# Viewport

3D OpenGL viewport with orbit/pan/zoom navigation and mesh display.

## Interactions

Default bindings (customizable via **File > Keybindings**):

- **Right-click drag** — Orbit (scales with mouse.x, mouse.y).
- **Shift+Right-click drag** — Turntable (yaw only, maintains pitch).
- **Middle-click drag** — Pan (scales with mouse.x).
- **Scroll wheel** — Zoom (scales with mouse.scroll_y).
- **Shift (held)** — Show blue Z-axis line plus colored **X / Y / Z** labels at the grid edges and the top of the Z line.
- **R** — Reset the camera to the configured `default_camera` preference (`assets/config/preferences.json`).

All input is routed through `Core/input_manager.py`; mouse axes can be remapped per binding via a `scale` array (see Keybindings section in the project [README](../README.md)).

## Display

- **View > Lit** toggles soft lighting (high ambient, no specular). When off, meshes render unlit with axis colors.
- When no mesh is loaded, the supported import formats are listed in the viewport.
- Y-up, right-handed coordinate system.
