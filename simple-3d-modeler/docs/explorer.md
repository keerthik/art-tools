# Explorer

Lists every external file the project depends on, in two top-level groups:

- **Files** — paths referenced by operations (e.g. `mesh.load`). Collected across the entire op list (active + redo tail) so the display reflects what's actually stored in the project file.
- **Scripts** — Python scripts registered via `Project.add_script`, shown as `name — path`.

When a group has no entries, a dim `(none)` placeholder is shown beneath the `[new ...]` row.

## Interactions

Each group has a dim `[new file]` / `[new script]` row at the top:

- **Click `[new file]`** — Opens a file picker. The chosen file is symlinked into the project directory.
- **Click `[new script]`** — Creates an empty `.blx` file (`script.blx`, `script_1.blx`, ...) next to the project file and registers it as a script. The script's registered name defaults to the file stem.
- **Double-click a script row** — Appends a `parametric.run_script` op to the project, running the script through the parametric runtime; the result becomes the current scene.

Both `[new ...]` actions require the project to have been saved at least once so a project directory exists on disk. Otherwise the action prints an error to the console.

The `[new ...]` row brightens to white when selected and dims back to gray when deselected.
