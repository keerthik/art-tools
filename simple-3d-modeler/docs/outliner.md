# Outliner

Lists every operation in the current project's history stack, top-to-bottom in append order.

## Display

- Active operations (indices `< project.head`) render in foreground text.
- The redo tail (indices `>= head`) is dimmed and italicized so the cursor position is visible at a glance.
- When no project is bound or the project has no operations, a dim `(no operations)` placeholder is shown.

Each row reads `<op_id>  <description>` (e.g. `op_0001  Load mesh: triangle.fbx`).

## Interactions

The panel is read-only in v1. Click-to-seek and per-op param editing are planned for the M3 history panel pass — see `.llm/project_file.md`.
