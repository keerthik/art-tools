# Project File — Concept & Plan

A **project file** is a per-project, on-disk artifact that records the
sequence of operations needed to reproduce the current scene from a known
starting state. It is the canonical source of truth for "what the user
made", whereas `Workspace` (`~/.../blunder/.3dworkspace.json`) remains the
app-level state (window layout, last folder, view flags).

The project file enables two concrete features:

1. **Undo / redo** — move a cursor through the operation list.
2. **Non-destructive editing** — modify the parameters of any past operation
   and replay forward to regenerate the current mesh state.

This is the "timeline" / "history stack" pattern used by Fusion 360,
Houdini, and Blender's geometry nodes — applied here to a much smaller
operation surface.

## Goals

- Record only **specified operations** (a curated, registered set), not
  every UI interaction. Camera moves, panel toggles, and file-browser state
  do **not** belong in the project file.
- Deterministic replay: applying ops `0..N` to the initial state always
  yields the same result as the user's edit history.
- Editable in two ways:
  - **Linear history** — append, undo, redo.
  - **Random-access edit** — change the parameters of op `K` and replay
    `0..head` to refresh the scene.
- Portable: a project file plus its referenced assets (relative paths) can
  be moved between machines.
- Human-readable on disk (JSON), so it diffs cleanly in git.

## Non-goals (initial scope)

- Branching history / non-linear timelines. Linear only.
- Snapshot caching for fast replay. Always replay from scratch in v1; add
  caching when replay times become noticeable.
- Operation merging or auto-coalescing (e.g., collapsing 10 small drags
  into one translate). User-recorded UI ops will already be coarse-grained.
- Cross-project references / linked assets.
- Multi-user collaboration / merge conflict resolution beyond what plain
  text JSON gives you.

## File format

Extension: `.blunder` (matches `APP_NAME = "blunder"` in `workspace.py`).
Alternative considered: `.b3d`, `.3dproj` — pick one before shipping.

Encoding: UTF-8 JSON, indented for diff-friendliness.

```jsonc
{
    "version": 1,
    "metadata": {
        "created":  "2026-04-29T12:00:00Z",
        "modified": "2026-04-29T12:00:00Z",
        "app":      "blunder",
        "app_version": "0.x"
    },
    "scripts": [
        { "name": "geom_lib",  "path": "scripts/geom_lib.py"  },
        { "name": "fasteners", "path": "../shared/fasteners.py" }
    ],
    "operations": [
        {
            "id":     "op_0001",
            "type":   "mesh.load",
            "params": { "path": "assets/cube.fbx" }
        },
        {
            "id":     "op_0002",
            "type":   "mesh.translate",
            "params": { "dx": 1.0, "dy": 0.0, "dz": 0.5 }
        },
        {
            "id":     "op_0003",
            "type":   "parametric.script",
            "params": {
                "source": "scene.set(geom_lib.bracket(width=10))"
            }
        }
    ],
    "head": 3
}
```

Field semantics:

- `version` — schema version. Bump on breaking changes; loader migrates
  older versions forward.
- `scripts` — list of referenced Python script files. Each entry is
  `{ name, path }`. Names are unique within the project and identify a
  script for use from `parametric.script` ops (e.g. functions in
  `geom_lib.py` are exposed under the `geom_lib` namespace at runtime).
  Paths are stored relative to the project file's directory when the
  script lives inside the project tree, absolute otherwise. The file is
  **referenced**, not embedded — moving a project requires bringing the
  scripts along (or absolute paths). Missing scripts are reported but
  don't fail load; ops that depend on them will fail at apply time.
- `operations` — ordered list. **Stored as the full undo+redo span.** The
  `head` cursor decides how many are *active*.
- `head` — count of operations currently applied (`0..len(operations)`).
  Operations at indices `>= head` are the **redo tail** — undone but kept
  so redo works. A new operation appended while `head < len` truncates the
  redo tail (standard linear-history semantics).
- `id` — stable identifier per op, useful when a UI references an op
  (e.g., the history panel highlighting one). Generated as `op_NNNN` with
  a monotonic counter; not reused after delete.
- `type` — registered operation type name (string). Uses the same dotted
  ids cataloged in `assets/config/operations.json` (e.g. `mesh.load`,
  `mesh.translate`, `parametric.script`). Looked up in the operation
  registry to find the apply / serialize logic.
- `params` — JSON-serializable parameter dict. Schema is per-op-type and
  validated by the registered op class.

Asset paths inside `params` and script paths inside `scripts` are stored
**relative to the project file's directory** so projects are portable.
Absolute paths are preserved as a fallback if the file lives outside the
project root.

Backward compat: a project file without a `scripts` key loads as if it
were `[]`. This is not a schema bump — older `.blunder` files remain
valid v1.

## Referenced scripts

A project may reference one or more Python scripts that hold reusable
parametric definitions (functions, classes, constants). Scripts are
**project metadata**, not part of the operation history — adding or
removing a script is not a recordable op.

Lifecycle:

- `Project.add_script(name, path)` — register a script under *name*. The
  *name* must be unique; *path* is stored relative to the project dir
  when possible. Marks the project dirty.
- `Project.remove_script(name)` — unregister; marks dirty.
- `Project.scripts` — read-only list of `ScriptRef(name, path)` records.
- `Project.script_path(name)` — resolve to an absolute `Path`, or `None`
  if the name is not registered. Resolves relatives against
  `Project.path.parent` when present.

Future (`parametric` panel): the parametric runtime imports each script
into its execution namespace under the script's *name*, so a
`parametric.script` op's `source` can call `geom_lib.bracket(width=10)`
without explicit imports. Editing a referenced script on disk takes
effect on the next replay / Run.

What's intentionally not (yet) modeled:

- Hashing or version-pinning scripts. A script changing on disk silently
  changes replay output; this is by design (live editing) but means
  `.blunder` files are not reproducible without their script tree.
- Embedding script contents in the JSON. Scripts are referenced by path
  to keep diffs clean and let users edit them in their normal editor.
- Recording script add/remove in the op history. They're metadata.

## Operation registry

Pattern mirrors `InputManager`'s command registry: a central registry that
maps op type names to op classes. Each op class declares:

```python
class Operation(ABC):
    type_name: str  # unique, used in JSON

    @classmethod
    @abstractmethod
    def from_params(cls, params: dict) -> "Operation": ...

    @abstractmethod
    def to_params(self) -> dict: ...

    @abstractmethod
    def apply(self, state: SceneState) -> SceneState: ...

    def describe(self) -> str:
        """Short human-readable label for the history panel."""
        return self.type_name
```

`SceneState` is a small immutable-ish dataclass holding the current
`MeshData` (and later, named multi-mesh entries). Apply functions return a
new state; the project does not mutate in place.

### Initial registered operations (M1)

| `type`              | params                                                      |
| ------------------- | ----------------------------------------------------------- |
| `mesh.load`         | `{ path: str }` — load FBX/blend via `FileInterfaces`.      |
| `mesh.primitive`    | `{ shape: "cube"\|"sphere"\|..., args: {...} }` (M2)        |
| `mesh.translate`    | `{ dx: float, dy: float, dz: float }`                       |
| `mesh.scale`        | `{ sx: float, sy: float, sz: float }`                       |
| `mesh.rotate`       | `{ axis: [x,y,z], angle_deg: float }`                       |
| `parametric.script` | `{ source: str }` — runs through `ParametricRuntime` (M2).  |

Type strings match the operation ids in `assets/config/operations.json`.
Adding a new op type requires updating both the registry and the catalog
(see `.llm/agents.md`).

The `parametric.script` op is the bridge to the parametric panel: a Run
in that panel appends one `parametric.script` op carrying the buffer's
text. Editing the script and re-running replaces the current op (or
appends a new one — see "Open questions").

## Replay model

```python
def replay(operations: list[Operation], head: int, initial: SceneState) -> SceneState:
    state = initial
    for op in operations[:head]:
        state = op.apply(state)
    return state
```

- Replay runs from the initial empty state every time in v1.
- The `Project` class caches the last-replayed state so consecutive
  appends don't trigger a full replay. Append: `state = ops[-1].apply(state)`.
- Undo / redo / param edit: invalidate cache and replay `0..head`.
- Performance budget: keep ops cheap. If a script op takes 200ms, replaying
  20 of them takes 4s — at that point we add snapshot caching keyed by op
  index.

### Failure during replay

If `op.apply` raises (e.g., asset missing, script error):

- The error is reported through `Console` (existing stdout/stderr capture).
- Replay halts at the failing op; `head` is clamped to that index.
- The history panel shows the failing op in an error state so the user
  can edit its params or remove it.

## Undo / redo

- `Project.undo()` — `head -= 1`, replay.
- `Project.redo()` — `head += 1` (if redo tail exists), replay.
- `Project.append(op)` — truncate `operations[head:]`, append, increment
  `head`, apply incrementally.
- `Project.edit(index, new_params)` — replace `operations[index].params`,
  replay `0..head`.

Bound via `input_manager` (per project rule):

- `project.undo` — default `ctrl+z`
- `project.redo` — default `ctrl+shift+z` (and `ctrl+y` as alt)
- `project.save` — default `ctrl+s`
- `project.save_as` — default `ctrl+shift+s`
- `project.open` — default `ctrl+shift+o` (distinct from `file.open` which
  imports a mesh into the current project as a `load_mesh` op)
- `project.new` — default `ctrl+n`

Added to `assets/config/keybindings.json` and
`assets/defaults/keybindings.json`.

## Architecture

### File layout

```
Project/
    __init__.py
    project.py            # Project class — load/save/append/undo/redo/edit
    state.py              # SceneState dataclass
    operations/
        __init__.py       # registry + decorator
        base.py           # Operation ABC
        mesh_ops.py       # load_mesh, primitive, translate, scale, rotate
        script_op.py      # script op, depends on parametric runtime
```

`Project` package sits at the repo root alongside `Panels`, `Core`,
`FileInterfaces`. Naming follows existing convention.

### Integration points

- **`main.py`** — instantiate `Project()`. The viewport's current mesh
  becomes a function of `project.state`. Replace direct
  `viewport.load_mesh(path)` calls with `project.append(LoadMeshOp(path))`.
- **`Workspace`** — replace `last_file` with `last_project` (path to a
  `.blunder` file). On launch, reopen it.
- **`Viewport`** — gains a `set_state(state: SceneState)` method that is
  the single entry point for "render this". The project drives it after
  every state change. Existing `load_mesh` becomes an internal helper used
  by the `load_mesh` operation.
- **Parametric panel** — Run button calls
  `project.append(ScriptOp(source))`. The panel's editor buffer is *not*
  the same as the script op's source; the panel is a scratchpad until Run.
  After Run, the panel optionally syncs to show the appended op.
- **History panel (new, dock panel)** — list of `op.describe()` lines with
  the head cursor visualized. Click to seek, edit params via a side form.
  Out of scope for the project-file plan but enabled by it.

### What does *not* go in the project file

- Camera position, viewport view flags (`lit`, axis colors). These belong
  in `Workspace` because they're per-user view preferences, not part of
  the artifact being built.
- Panel layout, dock positions. `Workspace`.
- The parametric panel's *unrun* buffer. Stays in `Workspace` so a user
  can have draft code without committing it to history.

## Persistence flow

1. **New project** — `Project()` constructed in-memory with empty op list,
   no path. Modifications keep it dirty.
2. **Save / Save As** — serialize to JSON at the chosen path. Update
   `Workspace.last_project`.
3. **Open** — read JSON, validate `version`, build `Operation` instances
   via the registry, replay to current state, hand state to the viewport.
4. **Auto-save** — out of scope for v1. Add as a preference later
   (`project.autosave_seconds`).
5. **Dirty tracking** — `Project.is_dirty` is true when any op has been
   appended / edited since the last save. `closeEvent` prompts on dirty
   close.

## Schema versioning

- `version: 1` for the initial release.
- Loader checks the version and runs registered migrators in order:
  `migrate_1_to_2(data) -> data`. Unknown future versions raise a clear
  error (don't silently truncate).
- Adding a new op type is **not** a version bump — unknown op types
  during load become a `placeholder` op that preserves the JSON verbatim
  and reports an error on apply, so opening a newer project in an older
  build doesn't lose data on resave.

## Tests

Per the project's "verify via tests" rule, all of this is testable without
Qt:

- `tests/test_project_serialization.py` — round-trip a project through
  JSON; assert byte-stable output for a fixed input.
- `tests/test_project_replay.py` — given a sequence of ops, replay
  produces the expected `SceneState`. Cover mesh.load + transforms.
- `tests/test_project_undo_redo.py` — append, undo, redo, append (truncates
  redo tail). Verify `head` and resulting state at each step.
- `tests/test_project_edit_op.py` — edit params on a past op, verify
  replay reflects the change and downstream ops still apply correctly.
- `tests/test_project_failure_replay.py` — an op that raises; replay
  halts; `head` clamps; error is logged.
- `tests/test_project_schema_version.py` — load v1 file; reject unknown
  future versions with a clear error.
- `tests/test_project_relative_paths.py` — `mesh.load` op with a relative
  asset path resolves against the project file's directory; absolute path
  works too.

## Milestones

### M1 — Project file foundation
1. `Project` package + `Operation` ABC + registry.
2. Ops: `mesh.load`, `mesh.translate`, `mesh.scale`, `mesh.rotate`.
3. JSON load/save with `version: 1`.
4. `head` cursor + undo/redo + linear truncation on append-after-undo.
5. `SceneState` + `Viewport.set_state` integration.
6. File menu wiring: New, Open, Save, Save As.
7. `Workspace.last_project` replaces `Workspace.last_file`.
8. Tests above (excluding history panel UI).

### M2 — Parametric integration
1. `parametric.script` op type + parametric panel Run wires to
   `project.append`.
2. `mesh.primitive` op type for direct primitive creation outside scripts.
3. Edit-op API used by the (still-headless) project to change a
   `parametric.script` op's source and replay.

### M3 — History panel & polish
1. New dock panel: scrollable list of ops with head indicator.
2. Click-to-seek (sets `head`, replays).
3. Side form to edit params on the selected op.
4. Dirty indicator in window title; close prompt on dirty.
5. Snapshot caching keyed by op index when replay > 100ms.

### M4 — Quality of life
1. Auto-save (preference-gated).
2. Op grouping (`begin_group` / `end_group`) for multi-step user actions
   that should undo as a unit.
3. Error-state UI on the failing op in the history panel.

## Open questions

- **Script op replacement vs. append** — when the user edits the
  parametric buffer and re-runs, do we (a) append a new `script` op,
  (b) replace the previous `script` op if it was the last op, or (c)
  always replace the panel's "current" script op tracked separately?
  **Default assumption:** (b) — if the head op is a `script` from this
  panel, replace it; otherwise append. Avoids history bloat from
  iterative scripting while keeping the discrete-op model.
- **File extension** — `.blunder` chosen here for consistency with
  `APP_NAME`. Confirm before shipping; renaming after release is painful.
- **Operation IDs** — `op_NNNN` is simple but doesn't survive deletion
  cleanly. Consider UUIDs for stable cross-references when the history
  panel allows reordering. **Default assumption:** `op_NNNN` with a
  monotonic counter persisted in the file; never reused.
- **Group / atomic ops** — deferred to M4. M1 has only single-step ops.
- **Non-determinism** — if an op uses randomness (procedural noise),
  params must include the seed. Enforce in `Operation.from_params`
  rather than catching at replay time. M1 has no random ops; flag for
  M2+.
- **Asset embedding** — should small assets be inlined in the JSON to
  guarantee portability? **Default assumption:** no — store relative
  paths and let users zip the project folder. Inlining defeats git diffs.
- **Relationship to parametric panel content** — the parametric panel's
  buffer is an *unrun draft*; the project's `script` ops are the
  committed history. The panel persists its draft via `Workspace`, not
  via the project file. This separation lets the user have an unrun
  experiment open without polluting project history.
