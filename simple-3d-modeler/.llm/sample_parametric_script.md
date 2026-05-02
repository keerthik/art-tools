# Sample Parametric Script (`.blx`)

Working document for iterating on the syntax and semantics of the
parametric scripting language used in `.blx` files. See
[`parametric.md`](parametric.md) for the surrounding panel/runtime design.

A `.blx` file is registered with a `.blunder` project via the Explorer
panel (`[new script]`). Its contents are evaluated by `ParametricRuntime`
and produce mesh data that the viewport renders.

## Status

Draft. Nothing here is final — edit freely. When syntax stabilizes, port
the rules into `parametric.md` and the runtime/api implementation.

## Design goals

- **Readable at a glance.** A script should look like a description of a
  scene, not a program.
- **Python-syntax compatible (for now).** The runtime executes the buffer
  with `exec`, so whatever we write here must be valid Python. A custom
  parser is a future option, not the current constraint.
- **Declarative-leaning.** Prefer expressions that build/transform meshes
  over imperative loops with side effects. Loops are still allowed.
- **One obvious way.** Avoid offering three spellings of the same op.

## Open questions (drive iteration)

- Naming: `Mesh.cube(...)` vs `cube(...)` vs `make.cube(...)`?
- Scene model: single implicit scene (`scene.set(...)`) vs returning a
  value from the script vs decorating a `main()`?
- Transforms: methods on `Mesh` (`m.translate(...)`) vs free functions
  (`translate(m, ...)`) vs operator overloads (`m + (1,0,0)`)?
- Units: bare numbers vs `mm(10)` / `cm(1)` helpers?
- Materials/colors: in-language or out of scope for `.blx`?

## Sample 1 — minimal

```python
# Single primitive, default scene assignment.
scene.set(Mesh.cube(size=2.0))
```

## Sample 2 — composed primitives

```python
# Build a tabletop from a thin box and four legs.
top = Mesh.box(size=(2.0, 0.1, 1.0)).translate(y=0.75)

leg = Mesh.cylinder(radius=0.05, height=0.75)
legs = [
    leg.translate(x=x, z=z)
    for x in (-0.9, 0.9)
    for z in (-0.4, 0.4)
]

scene.set(Mesh.merge(top, *legs))
```

## Sample 3 — parameterized

```python
# Top-level constants surface as the "parameters" of the script.
RUNGS = 8
HEIGHT = 3.0

rail_l = Mesh.cylinder(radius=0.05, height=HEIGHT).translate(x=-0.4)
rail_r = Mesh.cylinder(radius=0.05, height=HEIGHT).translate(x= 0.4)

rungs = [
    Mesh.cylinder(radius=0.03, height=0.8)
        .rotate(z=90)
        .translate(y=HEIGHT * (i + 1) / (RUNGS + 1))
    for i in range(RUNGS)
]

scene.set(Mesh.merge(rail_l, rail_r, *rungs))
```

## Sample 4 — array / pattern

```python
# Radial array of a single shape.
import numpy as np

blade = Mesh.box(size=(0.05, 0.4, 1.0))
fan = Mesh.merge(*[
    blade.rotate(y=angle)
    for angle in np.linspace(0, 360, 6, endpoint=False)
])

scene.set(fan)
```

## Sample 5 — boolean ops (future)

```python
# Speculative — not yet supported by the runtime.
shell = Mesh.sphere(radius=1.0)
hole  = Mesh.cylinder(radius=0.3, height=2.5)
scene.set(shell - hole)   # CSG subtract
```

## Conventions under consideration

- Transform methods return a **new** `Mesh` (immutable-ish), so chains
  read left-to-right: `Mesh.cube().translate(...).rotate(...)`.
- `Mesh.merge(*meshes)` is the join primitive; no ambient "current group".
- Coordinate system: Y-up, right-handed (matches the existing viewport).
- Rotations in degrees by default; `radians=True` flag if needed.
- Sizes: `size=` is a scalar for uniform, tuple `(x, y, z)` for axis-wise.
