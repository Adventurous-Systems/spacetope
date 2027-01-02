# spacetope

**From a schedule of accommodation to verified 3D space assemblies.**

spacetope takes an architect's list of spaces (name, size, height, tolerance, use) and returns several
candidate buildings. Each candidate is a non-manifold cell complex, with corridors, stairs, lifts and doors,
and each one has been checked and scored before you see it. The architect compares the options and carries
one forward.

spacetope is the space-generation engine of [AFlow](https://aflow.adventurous.systems). It also runs on its
own, from the command line, from Python, or in its own browser canvas.

---

## Why spacetope

Early-stage design starts with a brief: so many offices of about this size, a meeting room next to the
kitchen, two stairs, a lift serving every floor. Turning that brief into a first spatial arrangement is
still mostly manual work. The generative tools that automate it tend to give you pictures, or 2D plans in
which rooms overlap, corridors are missing and nothing records which room opens onto which.

spacetope works on the topology of the building, not on a drawing of it:

- **Every space is a cell, and every shared wall is one shared face.** The output is a
  [topologicpy](https://github.com/wassimj/topologicpy) `CellComplex`, so adjacency, access and the routes
  out of the building are part of the model and can be queried. They are not inferred from a drawing.
- **Circulation is built in.** Corridors give horizontal movement. Stairs and lifts are stacked through
  every level they serve. Doors are real apertures in the shared faces.
- **Options, not answers.** Each generator returns several distinct candidates with scores, and every
  generator takes a seed, so any result can be reproduced.
- **Nothing unverified reaches the architect.** Every option is rebuilt in the geometry kernel and has to
  pass ten checks first (see [What you get](#what-you-get)).
- **Exact geometry.** The solvers work on an integer millimetre grid, so walls meet exactly and never
  "almost". Geometry is never nudged to make it merge.

## spacetope in AFlow

[AFlow](https://aflow.adventurous.systems) is a node-based design environment: a canvas of connected nodes
that orchestrates generative media and design agents. spacetope is the step that turns a brief into massing:

```mermaid
flowchart LR
  B[Brief node<br/>spaces, wishes, levels] --> S[spacetope<br/>generate · realise · verify · score]
  S --> O[K options<br/>GLB + JSON sidecars]
  O --> A[Architect selects]
  A --> N[Next AFlow nodes<br/>facade, structure, media, analysis]
```

Each option travels as **one GLB file with a node per space (`cell_0`, `cell_1`, …)**, plus JSON sidecars
for the wall-node graph, the per-cell data and the scores. Downstream nodes can then address every room by
name and know its neighbours, without ever handling topologic's internal formats.

## How it works

```mermaid
flowchart LR
  A[Brief<br/>YAML or JSON] --> B[Expand + validate<br/>corridors, shafts, doors]
  B --> C[Generate<br/>integer-mm placements]
  C --> D[Pre-verify<br/>cheap checks, no kernel]
  D --> E[Realise<br/>topologicpy CellComplex]
  E --> F[Verify<br/>10 checks]
  F --> G[Score + rank]
  G --> H[Options]
```

1. **Brief.** Spaces with nominal width, length and height, a tolerance band (±10 % by default) and a use.
   Wishes are optional: which rooms must touch, which need a door between them, which want an outside wall,
   which level a room is on. So are an envelope and a number of levels.
2. **Expand and validate.** A compact circulation section becomes concrete spaces: one corridor per level,
   and stairs and lifts that run through every level they serve. Problems come back as plain sentences
   ("level 2 is not served by any stair") before anything is generated.
3. **Generate.** One of four generators places every space as a box on an integer millimetre grid (see
   [Generators](#generators)).
4. **Pre-verify.** Overlaps, required contacts and access are checked on the boxes in microseconds. Only
   survivors go on to the kernel.
5. **Realise.** Each space becomes a `Cell`, the cells merge into one `CellComplex`, and doors are cut as
   apertures. Data such as name, use and level are carried on every cell.
6. **Verify and score.** The realised complex is the final truth. An option is kept only if it passes every
   check.

### Vocabulary

| Term | Meaning |
|---|---|
| **Brief** | The architect's input: spaces, wishes, and optionally an envelope and a number of levels. |
| **Space** | One box to be realised as a cell. Uses: `room`, `corridor`, `stair`, `elevator`, `void`. |
| **Wall node** | One of a space's six faces (`+x −x +y −y floor ceiling`), with its extent and normal. |
| **Contact** | Two wall nodes of different spaces that will become one shared face. `ceiling ↔ floor` contacts stack spaces into levels. |
| **Assembly graph** | All spaces' wall nodes plus the intended contacts. It records intent, not geometry. |
| **Realisation** | Solving exact coordinates for an assembly graph and building the cell complex. |
| **Option** | One realised, verified and scored cell complex, offered to the architect. |
| **Corridor chain** | A corridor made of several segments meeting end on (an L, U or Z), for briefs that need more frontage than one straight corridor has. |

## What you get

**Eight checks**, all of which must pass:

| Check | Meaning |
|---|---|
| `built` | The kernel produced a cell complex. |
| `cell_count` | One cell per space, no more and no fewer. |
| `no_slivers` | Every cell has the volume of its space, so no overlap created a stray cell. |
| `contacts` | Every intended contact exists as a real shared face. |
| `dictionaries` | Every cell carries its data (name, use, level, …). |
| `constraints` | Inside the envelope, on the stated number of levels, and every stair and lift spanning the levels it serves. |
| `doors` | Every door is where access needs it and connects the two spaces it should. |
| `required_contacts` | Every contact the **brief** requires is a shared face of the built complex. |
| `bands` | Every space is inside its size band, in either orientation, and clears the [height rules](#heights-a-request-or-a-minimum). A corridor's free length is exempt. |
| `affinities` | Every `must` and `never` affinity that can be judged holds; the detail names the wish that does not. |

**Scores**, used to rank options and shown on each option card:

| Score | Meaning |
|---|---|
| `adjacency` | Share of the brief's contacts realised as shared faces (1 = all). |
| `deviation` | Mean deviation of sizes from nominal, as a fraction (0 = exact; lower is better). |
| `compactness` | Form factor: surface of a cube of the same volume ÷ external surface (1 = cube-like). |
| `circulation` | Corridor, stair and lift floor area ÷ room floor area (lower is leaner). |
| `stacking` | Share of wall lines on each level that continue the level below (0 for one level). |
| `vertical` | Share of spaces reachable from one another through doors (1 = everything reachable). |
| `envelope_fit` | Built volume ÷ envelope volume, when the brief gives an envelope. |
| `daylight` | Share of rooms with at least one outside wall. |
| `affinity` | Weighted share of the brief's soft affinities that are met (1 when it has none). |

**Export formats:** GLB (one node per cell), BREP with a selector sidecar (to restore the per-cell data),
OBJ + JSON, Plotly HTML, and topologicpy's TPY archive, which keeps the cell data and the doors in one file.

## Generators

| Generator | Good for | Not for |
|---|---|---|
| `beam` | Any brief first; multi-level buildings with stairs and lifts; fast. Builds the building attachment by attachment, a wall against a wall, keeping the best partial layouts. | Guaranteeing a soft wish (it is steered towards and scored, not enforced). |
| `cpsat` | Rich room-to-room wishes, chained corridors, and proving a brief is impossible. An exact constraint model on OR-Tools CP-SAT. | Short time budgets on very large single levels. Not seed-deterministic. |
| `dual` | Listing genuinely different plan topologies for a rich adjacency wish list (rectangular duals). | Multi-level briefs; briefs whose rooms cannot tile within tolerance. It reports the tolerance that would work. |
| `forms` | Several plans whose circulation differs: straight, L, T, tree, ring, U. Runs `beam`, and `cpsat` where that misses a few walls; several storeys one after another. | A quick answer: 10 to 35 s for a storey of a dozen rooms, one to two minutes for 60 on three storeys. Forty rooms on one storey are its end. |
| `treemap` | A sub-second baseline and a starting point for the others. | Wishes, tolerance bands, more than one level. |

## Getting started

### Requirements

- **macOS on Apple Silicon.** This is the tested platform.
- **A conda-forge package manager** (micromamba, mamba, Miniforge or pixi). The geometry kernel, PythonOCC, is
  distributed on conda-forge and not on PyPI.
- **Python 3.12** (`>=3.12,<3.13`); 3.12.16 from conda-forge is tested.
- **Node.js 18 or newer**, only for the browser canvas and its tests.
- About 1.2 GB of disk for the Python environment.

### Install

```bash
git clone https://github.com/Adventurous-Systems/spacetope.git
cd spacetope

# Python 3.12 and the PythonOCC kernel from conda-forge, into ./.venv-occ
micromamba create -p ./.venv-occ --override-channels -c conda-forge python=3.12 "pythonocc-core=8.0.1*" pip
micromamba activate ./.venv-occ

python -m pip install -e ".[dev]"      # engine + web server + test tools
# python -m pip install -e .           # engine only (CLI and Python API)
# python -m pip install -e ".[web]"    # engine + web server, no test tools
```

Do not install PythonOCC with pip, and use `python -m pip` so that packages land in the active environment.

Check the install. This runs the fast test suite, about 420 tests in about 2 minutes:

```bash
pytest -m "not slow" --ignore=tests/gates/test_m6.py
```

### Your first options

```bash
spacetope generate fixtures/eight_rooms_corridor.yaml --generator beam --seed 0 --out out/eight --html --save
```

`out/eight/` now holds `options.json` with the checks and scores of every option, one Plotly HTML file per
option (open it in a browser: cells coloured by use, shared-face nodes in red, the realised graph in black),
and with `--save` the BREP, selector and graph files of each option.

Try a two-storey building with a stair and the exact engine:

```bash
spacetope generate fixtures/two_levels_stair.yaml --generator cpsat --out out/two --html
```

### The browser canvas

Run two terminals from the repository root:

```bash
# 1. the API on port 8100
uvicorn backend.app.main:app --port 8100 --reload --reload-dir spacetope --reload-dir backend

# 2. the canvas on port 5273 (forwards /api and /static to port 8100)
cd frontend && npm install && npx vite --port 5273
```

Then open <http://localhost:5273>:

1. Pick a brief from the list on the left, or edit its spaces and contacts.
2. Choose a generator and press **Generate**.
3. Click an option card. The 3D complex appears behind the wall-node graph. Use the slider to change its
   transparency.
4. Click a red wall node to highlight the two cells that share that face. Hold **Space** to orbit the 3D view.
5. **Select and export** writes the chosen option (BREP, selectors, placement, graph JSON) to
   `out/api/selected/`.

Small briefs return options in seconds. The 64-space three-level school takes about a minute.

### Command reference

| Command | What it does |
|---|---|
| `spacetope generate BRIEF --generator G --seed N --out DIR [--html] [--save]` | Generate, verify, score and rank options. `--params '{"k": 4}'` sets how many. |
| `spacetope realise BRIEF PLACEMENT [--html F] [--save F]` | Build and verify a hand-made placement (integer-mm boxes). |
| `spacetope affinity BRIEF PLACEMENT` | Measure the brief's affinities on a placement. |
| `spacetope floors BRIEF [--generator beam\|cpsat]` | Find how many floors a brief needs within its envelope. |
| `spacetope export --stem STEM --obj F.obj --json F.json` | Write OBJ and JSON of an option saved with `--save`. |
| `spacetope programme NAME --seeds 0-99 --out DIR` | Draw briefs from a building programme (see below). `--dataset rows.jsonl` writes training rows instead. |
| `spacetope volume BRIEF [--build] [--out STEM] [--svg F]` | A brief with `groups`: lay departments out as wings. `--build` checks in topologic that each is one maximal cell; `--out` writes rooms and departments as BREP. |
| `spacetope volume --from STEM [--again] [--build] [--out STEM] [--svg F]` | Open an option that `generate --save` wrote; `--again` lays its spaces out anew from where they stand. |
| `spacetope volume BRIEF [--kind power] [--scales JSON] [--free]` | Float a schedule as bodies on springs in a void and cut storey cells. `--free` also builds the free-cell sketch. |
| `python bench.py --out bench/scoreboard.csv` | Scoreboard over every generator, brief and seed. |
| `python bench.py --fixtures all --seeds 0-1 --per-option out/options.csv --save-placements out/placements` | Also a row per option and every placement; `--resume` continues a stopped run. |
| `python bench/validate.py --placements out/placements` | Injects faults into saved placements and checks that each is rejected. |
| `spacetope planted --family A --seeds 0-9 --out out/planted` | Briefs that are known to have a solution, with that solution. |
| `python bench/planted_run.py --out out/planted.csv` | Which generators solve such briefs. |
| `python bench/discrimination.py out/discrimination.csv` | Whether the scores tell a generator's options apart. |

## Writing a brief

```yaml
name: eight_rooms_corridor
levels: 1                          # optional; 2+ assembles levels around stair and lift cores
envelope: {w: 20, l: 14, h: 6}     # optional site box, in metres from the origin
spaces:
  - {name: corridor, w: 1.8, l: 12, h: 3, program: corridor}   # width fixed, length free
  - {name: office_a, w: 4, l: 3, h: 3, program: room, wishes: {exterior: true}}   # ±10 % per side
  - {name: kitchen,  w: 3, l: 3, h: 3, program: room}
  - {name: meeting,  w: 5, l: 4, h: 3, program: room}
contacts:                          # faces that must be shared
  - [corridor, office_a]
  - [corridor, kitchen]
  - [corridor, meeting]
  - [kitchen, meeting, {door: true}]   # and a door between them
```

### Heights: a request, or a minimum

A room's height is usually an **intention**, not a dimension the solver has to hit: a room on a level is
as tall as the level, so a brief that asks for 3 m rooms on a 3.3 m level gets 3.3 m rooms and that is
not a fault. Sometimes the height is a real constraint — an auditorium needs its clear height whatever
the level is. Say which:

```yaml
spaces:
  - {name: office,     w: 4,  l: 3,  h: 3}                           # a request: takes the level height
  - {name: auditorium, w: 12, l: 18, h: 6, height_mode: minimum}     # a constraint: must clear 6 m
```

- **`request`** (the default): the realised height passes if it is the level height or lies inside the
  declared band.
- **`minimum`**: the realised height must clear the declared height. There is no upper bound — taller
  still satisfies a minimum.
- **No space is ever built below 2.2 m**, whatever its mode and whatever the level height says. A brief
  that declares a lower height is rejected when it loads.

A space whose minimum needs more than one level (a 6 m auditorium on 3 m levels) has to say which levels it stands on,
with `serves: [0, 1]`; `cpsat` then places it. Without that the brief is refused, with a message that says so.

For multi-level buildings, declare the circulation once and let spacetope expand it:

```yaml
name: three_levels_core
levels: 3
level_height: 3
envelope: {w: 22, l: 16, h: 9}
circulation:
  corridor: {w: 1.8, l: 10}                 # one corridor per level: corridor_0, corridor_1, corridor_2
  stairs: [{name: stair, w: 3, l: 5}]       # serves every level
  lifts:  [{name: lift, w: 2.5, l: 2.5, serves: [0, 2]}]
  doors:  {room: {w: 0.9, h: 2.1}, stair: {w: 1.0, h: 2.1}, lift: {w: 1.1, h: 2.1}, jamb: 0.1}
spaces:
  - {name: office_c, w: 4, l: 3, h: 3, program: room, wishes: {level: 1}}
  - {name: meeting,  w: 5, l: 4, h: 3, program: room, wishes: {level: 1}}
contacts:
  - [corridor_1, office_c]
  - [office_c, meeting, {door: true}]
```

Doors are placed between each corridor and every stair and lift on the levels they serve, and between each
room and a corridor on its level. Room-to-room doors are added only where a contact asks for one. A corridor
can also be a chain of segments (`corridor: {…, segments: 2}`) when one straight corridor cannot give every
room a frontage.

**Affinities** are wishes beside the required contacts: these rooms stack, these stay apart, this one has an
outside wall on the south. Write `tags:` on spaces and `affinities:` on the brief or on a space. All optional;
a brief without them is unchanged.

```yaml
spaces:
  - {name: bath_1, w: 2.4, l: 2.0, h: 3.0, tags: [wet]}
  - {name: bed_1,  w: 3.6, l: 3.2, h: 3.0, tags: [quiet],
     affinities: [{facade: S, strength: should}, {apart: plant, strength: must}]}
affinities:
  - {between: [ward_1, nurse_station], kind: near, depth: 2, strength: should, weight: 4}
  - {tag: wet, rule: stack, strength: should}             # every wet room over or under another wet room
  - {tags: [quiet, noisy], rule: apart, strength: must}   # every quiet-noisy pair
```

| Kind | Met when |
|---|---|
| `touch` | the two share a vertical wall at least `min` long (0.9 m, a door) |
| `near` | at most `depth` doors apart (2) |
| `apart` | no shared wall, floor or ceiling |
| `stack` | on adjacent levels, plan overlap at least `overlap` of the smaller footprint (0.5) |
| `same_level` | on the same level |
| `facade` | an uncovered wall of at least `min` (1 m) on side `N`, `E`, `S`, `W` or `sun` |
| `exterior` | an uncovered wall of at least `min` on any side |
| `ground`, `top` | on the lowest / highest occupied level |

Strength says how much it matters: `must` and `never` are hard, `should` and `avoid` are soft and take a
`weight` (default 1). `must` and `should` want the kind met; `never` and `avoid` want it not met.

A brief may say where the site is:

```yaml
site: {north: 30, hemisphere: N}   # north: degrees clockwise from plan +y (default 0); hemisphere: N or S (default N)
```

With `north: 0` the compass is N = +y, E = +x, S = -y, W = -x. A compass side means the wall within 45° of
it. `facade: sun` means the wall facing the equator (south in the northern hemisphere, north in the southern).
It is orientation only: no altitude, season or shading, so it is met or not and gets no partial credit.

`must` and `never` are enforced: they are the eighth check, so an option that breaks one is not shown.
`should` and `avoid` steer the `beam` and `cpsat` generators for `touch`, `apart`, `stack` and `same_level`.
`exterior` and `near` are measured and ranked but not searched on, and so is `facade`: the generators do not
act on it, but after generation each option is turned or mirrored to the symmetry that best meets its facade
wishes, when the envelope allows (on corridor plans that only chooses the side of the corridor). The option card
says when it was turned. `treemap` and `dual` do not search on affinities at all.

Each option reports a score (the weighted share of soft wishes met, ranked with the other scores) and the
wishes it missed, hard ones first. `spacetope affinity BRIEF PLACEMENT` prints the same report for a hand-made
placement.

**Example briefs** in `fixtures/`, from small to large:

| Brief | Spaces after expansion | Levels |
|---|---|---|
| `three_rooms`, `eight_rooms_corridor` | 3, 9 | 1 |
| `house_ground`, `gallery_rich`, `clinic`, `hotel_floor` | 7–15 | 1 |
| `school_l_corridor` (chained L corridor) | 14 | 1 |
| `office_30` | 30 | 1 |
| `two_levels_stair`, `school_wing` | 12, 14 | 2 |
| `three_levels_core`, `apartments_four_levels` | 15, 14 | 3, 4 |
| `small_hospital`, `school_three_levels` | 51, 64 | 2, 3 |

### Sets of spaces

Spaces can belong together because they share something: quiet, wet, used at night, a client's own list. That is a set, and a space may be in several.

```yaml
spaces:
  - {name: s4, area: 18, tags: [quiet, light]}                  # every tag is a set
sets:
  - {name: quiet_light, all: [quiet, light]}                    # any, all, not: the algebra of tags and earlier sets
  - {name: A, spaces: [a1, a2, ab], cohesion: whole}            # one maximal cell
  - {name: B, spaces: [b1, b2, ab], cohesion: whole}            # ab is in both, so it stands where A and B meet
```

A set is **loose** (it may be in many places) unless it is **whole** (one connected solid, over any number of storeys): because it says so, or because
its contacts and affinities already join all its spaces. Nothing else is given: no corridor type, no wings. `spacetope volume
fixtures/sets/ring.yaml --svg ring.svg --build` shares the void out among the spaces, finds the circulation they need, gives them their areas and asks
topologic for the maximal cells of every set. `--kind sets` reads any void brief this way. In the browser: **volume**, then a brief under `sets/`, or the
button `sets`. How it works and what it cannot do: `docs/M49.md` part J.

### Walls that follow the site

`walls: follow` in a brief of sets lets the walls take the directions of the site, whatever its outline: an L, a pentagon, an irregular plot. The outer walls run along its edges, the
inner ones turn gradually between them and bend only where the site does. Areas stay as asked, and a stair still holds its rectangle. Try `spacetope volume
fixtures/sets/plot.yaml --svg plot.svg --build`, or the buttons **square walls** and **walls follow the site** on the canvas. A corner under 60 degrees is cut off and
stays unbuilt. A site with a courtyard or more than 16 corners is built square, and the result says why.

### Several buildings from one brief

`spacetope volume fixtures/sets/overlap.yaml --options 6 --svg plans.svg --build` looks for buildings whose circulation is straight, an L, a T, a U, a tree or a ring, and gives the most
coherent of each. Only plans that keep every contact and pass every check are offered. `--form tree`, or `circulation: {form: tree}` in the brief, asks for one form. On the canvas:
**find options**, and the list **circulation**. A path the brief draws is let go. `docs/M50.md`.

It takes half a minute for a dozen rooms and up to ten minutes for 60 rooms on three storeys, on nine processors. A room may be entered through one it must touch; such rooms are named in
the result (`behind`), and plans without them come first.

The engine of boxes does the same: `spacetope generate fixtures/clinic.yaml --generator forms --options 6 --out out/clinic --save`, or the generator `forms` on the canvas. A brief that names
its corridors keeps them. Every option has corridor pieces of its own, and so its own brief.

### Editing a plan by hand

In `volume`, **edit walls and corridors** shows one storey from above. Drag a wall; drag the red line of a corridor to shift, jog or bend it; drag its end to make it longer or shorter; type its
width. The other rooms make up for it at once, or stay where they are when **other rooms adjust** is off. The checks follow, and every drag can be undone. `docs/M49.md` part F.

### From rooms to volume

An option made in `rooms` can go on in `volume`. It opens exactly as it was built. **Arrange again** then lays the same spaces out anew, beginning from
that plan: rooms may take any right-angled outline, the circulation is shortened, and what need not move stays.

```bash
spacetope generate fixtures/clinic.yaml --out out/clinic --save
spacetope volume --from out/clinic/option_00 --again --build --svg clinic.svg
```

In the browser: **Open option in volume** under the options. What is kept and what is not: `docs/M49.md` part D.

### The wing template: departments

An optional template for large buildings made of departments. A brief may group its rooms. A group is a department: one connected solid with its own corridor, or a small one that shares.

```yaml
groups:
  - {name: surgery, unit: surgery, level: 1}                    # a unit type from units/
  - {name: recovery, unit: recovery_unit, level: 2, affinities: [{stack: surgery}]}
  - name: pharmacy
    level: 0
    circulation: shared
    spaces: [{name: counter, area: 16}, {name: dispensary, area: 36}, {name: drug_store, area: 18, via: dispensary}]
```

`spacetope volume fixtures/groups/hospital.yaml --svg hospital.svg --build` lays it out as wings off a street, gives every room its area, says what hangs
over the storey below, and checks in topologic that each department is one maximal cell. In the browser: **volume**, then a brief under `groups/`.
Format, sources of the room areas and limits: `docs/M49.md` part C.

### A void to fill: bodies on springs

Add a `void` and the schedule floats in three dimensions. Each room is a lens-shaped body round its node,
contacts and affinities are springs, and the bodies settle onto storeys. Each storey is then cut into cells
so that the void is full. A brief may also draw `paths` through the void; rooms then settle beside them.

```yaml
void:
  blocks:
    - {boundary: [[0, 0], [38, 0], [38, 24], [0, 24]], levels: [0, 0]}     # a podium
    - {boundary: [[0, 4], [16, 4], [16, 20], [0, 20]], levels: [1, 3]}     # a tower on it
spaces:
  - {name: hall, area: 140, h: 7.2}        # twice the storey height: it stands through two storeys
```

| Kind | Rooms come out |
|---|---|
| `voronoi` | faceted, areas as they fall |
| `power` | faceted, areas nearer the schedule |
| `slice` | orthogonal, areas nearest |
| `grid` | rectangles on a square module |
| `hex` | honeycomb |

Filling the void stretches the rooms, often by a third or more. `--kind sets` gives them the size they ask and leaves spare ground empty.

Any ordinary brief works too: its corridor becomes a path and its envelope a void sized to the rooms, and
`--write F.yaml` saves the converted brief (all the fixtures are in `fixtures/volume/`).

`spacetope volume BRIEF --svg plans.svg` solves it; `--scales '{"gym": 2}'` inflates a room and the rest make
way. In the browser, **volume** shows the bodies, the springs and the cells: click a body, drag it, send it
up a storey or change its size. *Free cells* builds a sculptural version with sloping walls, as a sketch.

### Programmes: families of buildings

A **programme** (`programmes/*.yaml`) describes a kind of building rather than one building: room types with
counts and size ranges, adjacency probabilities, and circulation rules. `office`, `clinic`, `housing` and
`secondary_school` are included. Each seed draws a different but plausible brief, which is useful for
benchmarks, robustness sweeps and training data (see `docs/PROGRAMMES.md`).

```bash
spacetope programme --list
spacetope programme clinic --seeds 0-99 --out out/clinic_briefs
```

## Tests and benchmarks

```bash
pytest -m "not slow" --ignore=tests/gates/test_m6.py          # fast suite, about 2 min
pytest -m gate_m7             # one milestone gate (builds geometry; minutes)
```

Each milestone has a **gate**, a pytest module under `tests/gates/` with measured thresholds; `docs/PLAN.md`
lists them. Run the slow gates **one marker at a time**: running them all in one process can exhaust memory
on a laptop.

Browser tests (Playwright):

```bash
cd e2e && npm install && npx playwright install chromium
npx playwright test                    # replays recorded API responses; needs only the canvas
REAL_BACKEND=1 npx playwright test     # against the real API on port 8100
```

## Known limits

- The `beam` generator reaches a verified layout with a **chained corridor** on about one seed in four. Use
  `cpsat` for briefs with `segments: N`.
- `dual` is single-level only, and cannot size briefs whose rooms do not tile within tolerance. It says so
  and names the tolerance that would work.
- `cpsat` is not seed-deterministic: two runs can give different, equally valid plans.
- Once a corridor is chained, two shafts no longer guarantee two independent routes between levels. The
  option analysis reports the number of routes.
- Field briefs: a single path gives a double-loaded plan, and a room left in a second row fails the `reach`
  check until a branch is drawn. Doors are not yet placed on tessellated cells.
- A learned move scorer (M6) and a sequence-pair generator (M16) were built and measured, and did not beat
  the hand-tuned beam. They are recorded in `docs/PLAN.md` and are not used by the engine.

## Repository layout

```
spacetope/              the engine (pure Python + networkx + OR-Tools; topologicpy only where noted)
  brief.py              brief, spaces, tolerance bands, loading and validation
  spacegraph.py         wall nodes, contacts, the assembly graph
  circulation.py        corridors, stairs and lifts expanded from the brief
  doors.py  levels.py   door placement; levels from floor/ceiling contacts
  solve/                generators: beam, cpsat, dual, treemap (+ grid, multilevel, seqpair)
  preverify.py          checks on integer boxes, no kernel
  realise.py            boxes -> topologicpy CellComplex with doors        (topologicpy)
  verify.py  score.py   the ten checks; the scores                         (topologicpy)
  io/                   GLB, BREP + selectors, OBJ/JSON, TPY, graph JSON   (topologicpy)
  programme.py          building programmes -> briefs
  cli.py                the spacetope command
backend/app/main.py     FastAPI service behind the canvas
frontend/               React canvas: brief editor, wall-node graph, 3D view, option cards
fixtures/  programmes/  example briefs; building families
tests/gates/            one pytest module per milestone gate
bench.py  bench/        scoreboard and benchmark history
docs/                   plan, status, algorithm survey, topologicpy notes
```

## Further reading

| Document | Contents |
|---|---|
| [`STATUS.md`](STATUS.md) | Where the project stands: milestones, measured results, known limits. |
| [`docs/PLAN.md`](docs/PLAN.md) | The idea in plain words (§0), milestones and gates (§4), every decision with its evidence (§5), open questions (§6). |
| [`docs/ALGORITHM_SURVEY.md`](docs/ALGORITHM_SURVEY.md) | Related work on layout generation and what spacetope adopted. |
| [`docs/TOPOLOGICPY_NOTES.md`](docs/TOPOLOGICPY_NOTES.md) | Tested topologicpy behaviour that the engine relies on. |
| [`docs/PROGRAMMES.md`](docs/PROGRAMMES.md) | The programme format. |

## Licence

spacetope is dual-licensed by **Adventurous Systems**:

- **[AGPL-3.0-or-later](LICENSE)**: free to use, study, modify and share. If you distribute it, or offer a
  modified version as a network service, you must share the source under the same licence.
- **[Commercial licence](COMMERCIAL.md)**: for closed-source products and services.

Versions up to commit `c419c33` (2026-10-16) were released under Apache-2.0. Third-party terms are in
[`NOTICE`](NOTICE). topologicpy is LGPL-3.0-or-later and its kernel, PythonOCC, is LGPL-3.0-or-later. The AGPL
`topologic_core` kernel of earlier versions is no longer used.

Contributions are welcome under a DCO sign-off and the CLA in [`CONTRIBUTING.md`](CONTRIBUTING.md).
