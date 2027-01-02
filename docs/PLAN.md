# spacetope — plan

Written 2026-09-13, replanned 2026-09-20. Status: M0–M5, M7 and M8 gates green; M6 (learned scorers) failed its gate four times and is parked. The stretch programme M9–M17 (§4.9) is finished. **Current work: the affinity programme M19–M21 (§4.10)** on branch `m19-affinity`; M19, M20 and M21 are gated. Each milestone's status is kept in the table at the top of its section. Plain-language guide: §0. A short snapshot of where everything stands, with the gate counts and the known limits, is `STATUS.md` (tracked, unlike the dated notes).

## 0. In plain words (for readers who are not solver engineers)

**The problem.** An architect writes a list of rooms: a name, a width, a length, a height, and how much each
may stretch or shrink (usually ten percent). They add a few wishes: these two rooms must touch, that one
must have a window, every room must be reachable from a corridor. spacetope turns that list into several
complete arrangements of the building, each one already checked, and lets the architect choose.

**The trick.** Instead of drawing rooms as free shapes, every room is a box with six walls, and the
building is described by *which walls touch which*. A wall that touches another room's wall becomes one
shared wall. Stack a room's ceiling on another room's floor and you have a floor level. That is the whole
vocabulary: boxes, walls, and pairs of walls that touch.

```mermaid
flowchart LR
  subgraph one["one space (a box)"]
    S((living)) --- PX["+x wall"]
    S --- MX["−x wall"]
    S --- PY["+y wall"]
    S --- MY["−y wall"]
    S --- FL["floor"]
    S --- CE["ceiling"]
  end
  subgraph two["another space"]
    K((kitchen)) --- KMX["−x wall"]
    K --- Kother["…"]
  end
  PX -. "contact: these two walls become one shared wall" .- KMX
```

**Why boxes and shared walls.** Because they can be checked exactly. A gap of half a millimetre between two
boxes means they are not touching; an overlap of five centimetres means a sliver of a room exists that
nobody asked for. So every position is an integer number of millimetres, and the geometry kernel
(topologicpy) is asked to build the building from the boxes and then report back which walls it found
shared. If what it found matches what we intended, the option is real. If not, it is thrown away. Nothing
is nudged to make it fit.

**What "an option" is.** One arrangement that passed every check, with scores: how many wished-for
contacts it delivers, how far room sizes drifted from the request, how compact it is, how much of the
floor is corridor, how well walls line up between floors, whether every room has an outside wall. The
architect sees several and picks; the program never picks for them.

**How the arrangements are found.** Three engines exist today and two more are designed. They differ in
what they search over and what they can promise (§2.1). In one sentence each:

- *Beam search* places rooms one at a time against walls that already exist, keeping the best few partial
  buildings at every step. Fast, gives many options, weak when the corridor runs out of wall.
- *CP-SAT* hands the whole problem to a constraint solver: every room's position and size are unknowns, every
  wish is a rule, and the solver finds arrangements that obey all rules at once. Exact, slower, proves
  impossibility when a brief cannot be built.
- *Treemap* slices a rectangle into pieces proportional to room areas. Instant, ignores wishes, exists as a
  baseline and a seed.
- *Rectangular dual* (designed) starts from the wish graph and enumerates every distinct way the rooms can
  tile a rectangle so that all wished contacts are walls.
- *Sequence pair with annealing* (designed) encodes an arrangement as two orderings of the rooms and
  improves it by swapping, for buildings too large for the solver.

```mermaid
flowchart LR
  B["brief<br/>(list of spaces + wishes)"] --> G["generators<br/>beam · CP-SAT · treemap"]
  G --> D["dimensioning<br/>integer mm inside tolerance"]
  D --> R["realise<br/>boxes → CellComplex"]
  R --> V{"verify<br/>ten checks"}
  V -- "fails" --> X["discarded"]
  V -- "passes" --> SC["score → rank"]
  SC --> O["K options<br/>architect selects one"]
```

**What the checks are.** The complex builds at all; it has exactly one cell per space; no sliver cells; every
intended shared wall exists; every cell kept its name tag; the wishes that are rules (levels, envelope)
hold; every planned door fits its wall and every room can walk to a stair or corridor through doors.

**Where it stands (2026-09-19).** Briefs up to about 15 spaces per level are solved by both engines in
seconds. At about 20 rooms on one corridor the beam stops producing valid options and the solver needs
minutes: the corridor's wall runs out, which is also what happens in real buildings, and the answer there is
a second corridor. Learning-based proposal (M6) was tried and did not beat the hand-tuned engine.

## 1. What we are building

Input: an architect's **brief** — a list of spaces with nominal width/length/height, a tolerance band, a program tag, and optional wishes (must-touch pairs, must-be-exterior, access needs). Output: **K verified, scored cell complexes** (topologicpy `CellComplex`) in which every space is a `Cell`, shared faces are real non-manifold faces, corridors provide horizontal movement and stairs/elevators provide vertical movement. The architect selects one option and carries it to the next stage. Later: a global volumetric envelope and a fixed number of levels; eventually an algorithm or model that proposes assemblies directly from the brief.

## 2. The core mechanism: wall-node graphs and contact edges

Every space `s` becomes a **SpaceGraph**: a star with a `space` node and six **wall nodes** `s.+x, s.-x, s.+y, s.-y, s.floor, s.ceiling`. Each wall node carries (as a topologicpy `Dictionary` when realised, as node attributes in networkx while searching):

- `normal` (unit axis), `extent` (width × height of that face, in the tolerance band),
- `used` segments (which parts of the face already touch something),
- rules: `may_touch` (programs allowed to abut), `must_exterior` (daylight), `needs_door` (access),
- the realised `face_id` once built.

The **assembly graph** is the union of all SpaceGraphs plus **contact edges** between wall nodes of different spaces. A contact edge `a.+x — b.-x` means "these faces will be coincident over a rectangle of area ≥ min". Rules:

- Normals must be opposite; a wall may carry several contact edges (a long wall abuts several rooms — topologicpy splits the face automatically, verified).
- `ceiling — floor` contacts are the **vertical** mechanism: a stair cell on one level shares its ceiling with the stair cell above. Levels are therefore emergent (distinct z-bands), not modelled explicitly at first.
- Circulation is not special-cased in the graph: a corridor is a space with a fixed width band and a free length; a stair/elevator is a space with a fixed footprint that must be stacked. Access = every habitable space has ≥ 1 contact edge with a circulation space whose overlap fits a door.

The assembly graph is **intent**. Realisation solves exact coordinates (integer mm) for it, builds boxes, calls `CellComplex.ByCells`, and reads back the **realised graph** with `Graph.ByTopology(cc, direct=True, viaSharedTopologies=True)`, whose shared-face vertices are exactly our wall nodes. Verification = intended contact edges ⊆ realised shared faces. This makes the wall-node idea both the search representation and the ground truth.

Why this works with the literature: the set of contact edges is a **relational encoding** (Flemming's orthogonal structures, VLSI sequence pairs, Wu et al.'s left/right/above/below Booleans). Given the relations, sizes within tolerance are a small LP; given sizes, the relations are a combinatorial search. We keep both halves separable (`docs/ALGORITHM_SURVEY.md` §Ranked shortlist).

### 2.1 The generator options, rigorously

All generators share one contract: `(brief, params, seed) -> list[placement]`, where a placement is an
integer-millimetre box per space. What differs is the search space, the guarantee, and the failure mode.

| Generator | Searches over | Guarantees by construction | Cannot promise | Cost (measured, seed 0) | Use when |
|---|---|---|---|---|---|
| `beam` (`solve/beam.py`) | sequences of wall-to-wall attachments; state = partial placement; width-K frontier | no overlaps; every attachment is a real shared wall with door-width overlap where a door is needed; K distinct signatures if they exist | that every required contact is met (it is scored, not enforced); that a valid placement is found when corridor frontage is nearly exhausted | 0.2–1.4 s for 7–15 spaces; 40 s and 0 valid at 50–64 spaces | every brief first; multi-level with shafts; warm start for CP-SAT |
| `cpsat` (`solve/cpsat.py`) | all placements at once: integer sizes in bands, positions, rotation, one Boolean per (pair, side) | every required contact is a shared wall with door overlap; no overlaps (`AddNoOverlap2D`); shafts share footprints; access by door for every room; INFEASIBLE reported when no arrangement exists | a solution inside a small time budget on coupled levels (89 s for the 11-space clinic, 245 s for the 64-space school) | 0.7–90 s at ≤ 15 spaces; 4–5 min at 50–64 | rich room-to-room wishes; proving a brief impossible; the reference answer for the beam's quality |
| `treemap` (`solve/treemap.py`) | a slicing tree over a rectangle with areas proportional to w·l | a valid tiling with no dead space | any wish, any dimension band, more than one level | milliseconds | baseline in the bench; seed for search |
| `dual` (designed, §M9) | all regular edge labellings of the triangulated wish graph | every wished contact is a wall; every room with an exterior wish is on the outside; enumeration is complete for one triangulation | briefs whose wish graph is not planar; tiny dead space unless `void` cells are allowed | milliseconds per labelling (estimate) | wish graphs with many room-to-room doors (house, gallery, clinic) |
| `seqpair` (designed, §M9) | two orderings of the rooms per level, improved by simulated annealing | a complete relation per pair; exact contacts after re-dimensioning | optimality; completeness | seconds for 60 rooms (estimate) | levels with 20–60 coupled rooms where CP-SAT exceeds a minute |

Two properties hold for every generator and are what make the options comparable:

- **The same verifier.** No generator's output is trusted. Every placement goes through the same
  realisation and ten checks; a generator that "guarantees" something only shortens the search.
- **The same signature.** Two options are distinct when their sets of shared walls differ, not when
  coordinates differ. Generators are compared on distinct verified options per unit time, which is the
  column that matters to an architect choosing among alternatives.

```mermaid
flowchart TB
  subgraph beam["beam: build up"]
    b0["corridor"] --> b1["+ office_a on +x"] --> b2["+ office_b on +x"] --> b3["… one room per step, keep best K states"]
  end
  subgraph cpsat["CP-SAT: all at once"]
    c0["x, y, w, l per room in bands<br/>touch[a,b,side] Booleans"] --> c1["no-overlap + required touches + access"] --> c2["minimise deviation + perimeter"] --> c3["solution → block it → next"]
  end
  subgraph dual["dual (designed): from the graph"]
    d0["wish graph"] --> d1["triangulate, 4 corners"] --> d2["edge labelling = one plan topology"] --> d3["walls as segments → integer sizes"]
  end
```

## 3. Pipeline

```
brief.yaml ──► Brief (Space list, wishes)
      │
      ▼
SpaceGraphs (networkx) ──► compat.py: candidate contact edges (opposite normals, extents, programs, doors)
      │
      ▼
Generators (each: (brief, params, seed) -> assemblies)
   M2  beam search over wall-to-wall attachment (+ treemap seed, + corridor spine)
   M4  CP-SAT relational model (exact, K solutions)  |  optional rectangular-dual enumerator
      │
      ▼
Dimensioning: LP / CP-SAT on integer mm grid inside tolerance bands  ──► coordinates
      │
      ▼
realise.py: Cell.Box per space + selector dictionaries ──► CellComplex.ByCells ──► TransferDictionariesBySelectors
      │
      ▼
verify.py: not None, cell count, no slivers, intended ⊆ realised contacts, dictionaries present
      │
      ▼
score.py: metrics (survey §H) ──► Pareto / weighted ranking ──► K Options
      │
      ▼
io/: BREP + selector sidecar, GLB-per-cell, graph JSON  ──► viz (Plotly now, web canvas in M5)
```

## 4. Milestones, gates and iteration loops

### 4.0 Gate infrastructure (built in M0, used by every milestone)

**Gates are pytest modules.** `tests/gates/test_m{N}.py` holds one test per gate line below; `pytest -m gate_m2` *is* the M2 gate. A milestone is done when its gate module is green in CI and every earlier gate module is still green. Gate tests read the fixtures in `fixtures/` and never depend on the network.

**The scoreboard.** `bench.py` runs every registered generator on every fixture with a fixed seed set (`seeds = 0..4`) and writes `bench/scoreboard.csv` with one row per (generator, fixture, seed):

| column | definition |
|---|---|
| `options` | candidates returned |
| `verified` | candidates passing all six `verify` checks |
| `distinct` | verified candidates with unique **relation signature** (below) |
| `adjacency` | mean required-contact satisfaction over verified options |
| `deviation` | mean Σ|d − d*|/d* over verified options |
| `compactness` | mean external surface ÷ volume |
| `circulation` | mean circulation area ÷ net area |
| `stacking` | mean structural-alignment score (0 before M3) |
| `t_gen`, `t_realise` | wall seconds for generation, and for topologicpy build + verify |

`bench/history/<date>_<milestone>.csv` is committed at each gate so the numbers can be compared across milestones. Gates from M2 on are written as thresholds on scoreboard columns, so the same command answers "did we pass" and "did we regress".

**Relation signature** (`spacegraph.signature(assembly)`): the sorted tuple of `(space_a, side_a, space_b, side_b)` contact edges with spaces named canonically. Two options are *distinct* iff signatures differ. Tested in M0; used by every "distinct" threshold.

**Iteration rule.** Each gate lists what to measure when it fails and the maximum number of fix-and-rerun rounds. When the rounds are exhausted the milestone stops, the failing number is written into `docs/PLAN.md §5 Decisions` with the options considered, and the scope is re-decided with the architect rather than by loosening the threshold silently.

### M0 — Foundations (≈ 2 days)

Build: `pyproject.toml`; `.venv` on Python 3.11.9 with `topologicpy==0.9.57 topologic_core==8.0.0 networkx ortools shapely scipy pytest pyyaml plotly trimesh`; `spacetope/brief.py` (`Space`, `Brief`, YAML/JSON loader, integer-mm conversion, `band(nominal) -> (lo, hi)`); `spacetope/spacegraph.py` (`SpaceGraph`, `AssemblyGraph`, contact-edge validation, `signature`); fixtures `three_rooms.yaml`, `eight_rooms_corridor.yaml`, `two_levels_stair.yaml`; `bench.py` skeleton writing an empty scoreboard.

Gate `tests/gates/test_m0.py` (+ `tests/test_topologic_smoke.py`):
- `test_pins`: imported topologicpy version == 0.9.57 and topologic_core == 8.0.0.
- `test_smoke_*` (ported from `docs/experiments/exp.py`): exact touch → 2 cells, 1 shared face; gap 5e-5 → 2 cells; gap 5e-4 → `None`; overlap 0.05 → 3 cells (documented sliver); 3×2 box on 8×4 wall → shared face area 6.0; stacked → 1 shared horizontal face; disjoint → Cluster with 2 cells, graph 2v/0e.
- `test_selectors`: dictionaries on all cells after `TransferDictionariesBySelectors(..., numWorkers=1)`; BREP round-trip preserves cell count.
- `test_brief_roundtrip`: each fixture loads, every dimension converts to an integer mm and back within 1e-6 m; `band` returns integers with lo < nominal < hi.
- `test_assembly_validation`: hand-written three-room assembly graph is valid; the same graph with one same-normal contact edge raises; with a contact to a nonexistent wall raises.
- `test_signature`: two assemblies differing only in space order have equal signatures; swapping one contact changes it.

Iterate on failure: a smoke test failing means the library behaves differently from `docs/TOPOLOGICPY_NOTES.md`; re-run the experiment script, update the notes with the new `[RUN]` fact, then adjust the rule, never the assertion alone. Max 2 rounds.

### M1 — Realiser, verifier, scorer, quick viewer (≈ 3 days)

Build: `realise.py`, `verify.py` (six checks, returns a `VerifyReport` listing each failed intended contact with cause `gap | overlap | missing`), `score.py` v0 (adjacency, deviation, compactness, circulation), `viz/plotly.py`, `io/brep.py` (BREP + selector sidecar), `io/graph.py`, CLI `spacetope realise <fixture> <assembly.json> --html out.html`, and hand-placed coordinate files `fixtures/placed/*.json` for the three-room and eight-room fixtures.

Gate `tests/gates/test_m1.py`:
- `test_realise_three_rooms`: `len(Cells) == 3`, `NonManifoldFaces` count == intended contacts, every cell dictionary has `name, program, w, l, h`.
- `test_realise_eight_rooms_corridor`: 9 cells, all intended contacts realised, `t_realise < 2 s`.
- `test_verify_catches_gap`: a placed file with one box shifted +0.5 mm → report lists exactly that contact with cause `gap`, option not verified.
- `test_verify_catches_overlap`: a box shifted −50 mm → cause `overlap`, cell count mismatch reported.
- `test_verify_catches_missing`: an intended contact removed from the placement → cause `missing`.
- `test_scores_bounded`: all four metrics in [0, 1] or documented range; adjacency == 1.0 on the correct placement.
- `test_persistence_roundtrip`: save BREP + sidecar, reload, dictionaries present on every cell, `signature` of the realised graph unchanged.
- `test_html_written`: Plotly file exists and is < 200 KB with CDN plotly.

Iterate on failure: if a realised contact is missing, dump both faces' plane equations and mm coordinates; the fix is in `realise` rounding or in the placed file, never in tolerance. Max 3 rounds.

### M2 — Generator v1: beam search, single level (≈ 1–2 weeks)

Build: `solve/grid.py` (integer interval tests), `solve/beam.py` (state, moves, heuristic, beam width `B`, `K` outputs, seed, dedupe by signature), corridor spine, treemap baseline (`solve/treemap.py` with `squarify`), post-pass LP re-dimensioning, `bench.py` registration of `treemap` and `beam`.

Gate `tests/gates/test_m2.py` — thresholds on `bench/scoreboard.csv` for fixture `eight_rooms_corridor`, seeds 0–4:
- `beam`: `distinct ≥ 5` on every seed; `verified == options` (nothing unverified is returned); `adjacency ≥ 0.9` mean; `deviation ≤ 0.10` mean; `t_gen + t_realise < 10 s` per seed.
- `treemap`: `verified ≥ 1` on every seed (baseline exists and is exact).
- `three_rooms`: `beam` finds the hand-placed M1 signature among its options on at least 4 of 5 seeds (recall check).
- Determinism: two runs with the same seed give identical scoreboard rows.
- Unit: `grid.overlap_len`, `grid.touches` on 20 hand cases; a move that would overlap is rejected in O(n).

Iterate on failure, in this order, max 4 rounds: (1) `verified < options` → bug in realise/verify contract, fix first; (2) `distinct < 5` → inspect signature collisions, widen `B`, add a diversity penalty in the beam; (3) `adjacency < 0.9` → raise adjacency weight, check corridor spine reaches all rooms; (4) time → profile, move validity checks to numpy, cap `B`. Record each round's row in `bench/history/`.

### M3 — Vertical movement, emergent levels, first constraints (≈ 1–2 weeks)

Build: stacked stair/elevator spaces with `ceiling — floor` contacts, cores-first assembly, brief fields `envelope` (AABB) and `levels`, metrics `stacking`, `vertical_connectivity`, `envelope_fit`, `daylight`; `verify` gains checks for envelope containment and level count.

Gate `tests/gates/test_m3.py` on fixture `two_levels_stair` (8 rooms, 2 corridors, 1 stair, 1 elevator):
- `beam`: `distinct ≥ 3` on every seed; `verified == options`; every option's realised graph is connected and every path between levels passes through a `stair` or `elevator` cell (networkx cut test); stair and elevator cells share a horizontal face with their counterpart above; `t_gen + t_realise < 30 s`.
- Level count: distinct z-bands == `levels` in the brief for every option.
- Envelope: an option is rejected by `verify` when any cell leaves the AABB (negative test with a shrunken envelope); with the fixture envelope `verified == options`.
- `stacking ≥ 0.5` mean (half of internal wall planes align across levels).
- M2 gate still green (regression).

Iterate on failure, max 4 rounds: connectivity failures → cores-first ordering bug, check that corridors on each level contact the core; stacking low → add alignment term to the move heuristic; time → run levels in parallel with plain specs per process.

### M4 — Exact engine: CP-SAT relational model (≈ 2 weeks)

Build: `solve/cpsat.py` (integer vars in bands, `AddNoOverlap2D` per level, Boolean `touch[a,b,side]` ⇒ coordinate equality + overlap ≥ door, required contacts hard, wishes in objective, K solutions via callback + blocking clauses on signature); registration as generator `cpsat`; synthetic 30-room brief `fixtures/office_30.yaml` with two zones; optional `solve/dual.py`.

Gate `tests/gates/test_m4.py`:
- `cpsat` on `eight_rooms_corridor`: `distinct ≥ 5`, `verified == options`, `adjacency == 1.0` (required contacts are hard), `deviation ≤ beam deviation` on the same seed, `t_gen < 60 s`.
- `cpsat` on `two_levels_stair`: same, `t_gen < 60 s`, all M3 structural assertions hold.
- `cpsat` on `office_30`: `distinct ≥ 3`, `verified == options`, `t_gen < 300 s` with hierarchical zoning.
- Infeasibility is reported, not hidden: a brief with contradictory required contacts returns status `INFEASIBLE` and zero options, and `verify` is not called.
- Optional `dual`: on `eight_rooms_corridor` every enumerated dual dimensioned by LP passes `verify`.
- M2 and M3 gates still green.

Iterate on failure, max 4 rounds: time → symmetry breaking (lexicographic order on identical rooms), tighten bands, zone decomposition; `distinct` low → blocking clause too weak (block on signature, not coordinates); deviation worse than beam → objective weights.

### M5 — Web canvas and option selection (≈ 2–3 weeks)

Build: FastAPI `POST /brief`, `POST /generate` (thread-offloaded, job id), `GET /options/{id}`, `POST /select`; session topology store; frontend: three-layer canvas, assembly-graph layer, options gallery, brief editor, select-and-proceed export; Playwright suite in `e2e/` (mocked backend for CI, real-backend run on demand).

Gate `tests/gates/test_m5.py` + `e2e/`:
- API: `POST /generate` on `two_levels_stair` returns a job that completes; `GET /options` returns `K ≥ 3` items each with `scores`, `graph`, `glb_url`; the GLB has exactly `len(Cells)` nodes named `cell_{i}`; `POST /select` writes BREP + sidecar + graph JSON.
- Round trip: the exported selection re-imports in Python with dictionaries on every cell and an unchanged signature.
- E2E (Playwright, mocked): loading the fixture shows the brief table; "Generate" shows ≥ 3 option cards; clicking a card puts a `cell_*` mesh in the r3f scene and the assembly graph on the xyflow layer; clicking a contact edge highlights one face; "Select" triggers the export call.
- Performance: first option visible < 15 s on the two-level fixture with the beam generator.
- No leftover imports from the earlier canvas remain (grep gate for `supabase`, `credits`, `fnf`, `strand`).

Iterate on failure, max 3 rounds: GLB node count wrong → ordering between `Topology.Cells()` and the scene builder; e2e flaky → mock the generator, never sleep-wait.

### M6 — Learning the proposal (research track, after M4)

Build: dataset export (brief graph + signature + scores per verified option, plus adjacency graphs from real IFC buildings), Model A GNN move-scorer inside beam search, Model B graph-conditioned relation-set generator with CP-SAT dimensioning, RL post-training with §H metrics as rewards.

Gate `tests/gates/test_m6.py` on a held-out set of 20 synthetic briefs (8–30 rooms, 1–3 levels) not used in training:
- `beam+gnn` vs `beam` at equal wall-time budget: `distinct` ≥, `adjacency` ≥, `deviation` ≤ on the mean over the held-out set, and no held-out brief where `verified == 0`.
- Model B: ≥ 50 % of proposed relation sets dimension to a verified option without repair.
- Dataset integrity: every row's signature re-realises and re-verifies from stored coordinates.

Iterate: this milestone is allowed to fail its gate; the outcome is recorded in `docs/PLAN.md §5` either way. Max 3 training rounds before re-scoping.


### M7 — Vertical circulation and doors (planned 2026-09-13)

Stairs and lifts become single spaces spanning the levels they serve; corridors are generated per level from a template; doors are placed where access is needed (corridor to every stair and lift on each served level, one door per room to a corridor); briefs are expanded and validated before generation. Floor-count search follows as M8.

### 4.9 Stretch programme M9–M17 (replanned 2026-09-20)

Sources: `docs/2026-09-14_STRETCH_GOALS_DESIGN.md` (pieces A–E, prototype results in B.9),
`docs/2026-09-14_PERFORMANCE_GRAPH_LEARNING_EXPLORATION.md` (performance levers, graph-driven
generation, brief programmes, learning phases), `docs/2026-09-20_TOPOLOGICPY_OPPORTUNITIES.md`
(topologicpy options 1–4). The order follows what was measured, cheapest and surest first. Every
milestone keeps all earlier gates green; the iteration rule of §4.0 applies (max rounds, then a
decision row, never a silently loosened threshold).

| # | Milestone | Why now | Status |
|---|---|---|---|
| M9 | topologicpy, pinned: TGraph adapter, topology-distinct count, dataset export | nearly free; 5× on graph builds; honest "distinct" | **done 2026-09-20**, gate 9 green |
| M10 | Measured engine fixes: CP-SAT time split, frontage cut, pure pre-verify, build only what is shown | the large briefs fail on budget and on building everything | **done 2026-09-20**, gate 10 green |
| M11 | A — cross-level alignment as a soft term in CP-SAT | closes the one gap in the cores-first discipline | **done 2026-09-20**, gate 4 green |
| M12 | B — rectangular-dual generator `dual` (single level) | prototype gave 8 verified topologies where the beam gives 3 | **done 2026-09-20**, gate 8 green; one gate line corrected, see §5 |
| M13 | C — Z3 cross-check in `bench/` | guards M10–M12's solver models | **done 2026-09-20**, gate 4 green |
| M14 | topologicpy 0.9.71: pin bump, TPY persistence, egress redundancy | licence fix; one-file options; a new hard check | **done 2026-09-20**, gate 5 green, every earlier gate green on the new pin |
| M15a | E — the beam on tight corridors: tight-corridor mode, chains of room partners placed as one run | the beam's two measured failure modes | **done 2026-09-20**, gate 4 green |
| M15b | E — chained (L, U) corridors | briefs that need more frontage than one straight corridor has | **done 2026-09-20** with `cpsat`, gate 5 green; the beam reaches it on one seed in four, recorded |
| M15c | E — the gap-closing pass | dead space between rooms along a corridor | **closed 2026-09-20: not needed**, measured; gate 8 keeps it so |
| M16 | D — sequence pair + annealing `seqpair` | 20–60 coupled rooms per level | **gate failed 2026-09-21** (allowed, §4.0): encoding and packer delivered and tested, generator not registered, see §5 |
| M17 | Brief programmes and the L0 dataset | benchmarks per building type; data for learning | **done 2026-10-04**, gate 14 green |
| M18 | Step environment and derivation tracer | a separate repository trains a small transformer on the beam's moves and needs the legal moves at every step | **done 2026-12-04**, gate 39 of 39 green (M20 17 of 17); on `m18-step-tracer` (from `m25-field`) |
| L1–L3 | Learning on graphs (research track) | only after M12 or M16 provides a decoder | parked |

#### M9 — topologicpy on the pinned version (≈ 2 days)

Build: `spacetope/tgraph.py`, the only module that imports `topologicpy.TGraph` (adapter rule: the
search layer stays free of topologicpy); realised wall-node graph and door graph through
`TGraph.ByTopology` with the `Graph` path kept as fallback; `pipeline.topology_classes(options)`
(exact labelled isomorphism with networkx; label = program + nominal size) and a `distinct_topologies`
column in `run_generator` and `bench.py`; `score.analysis(realised)` returning betweenness, cut vertices
and bridges of the door graph (reported, not ranked, so METRICS and the UI weights stay stable);
`learn/dataset.export_pyg(options, path)` through `TGraph.ExportToCSV`.

Gate `tests/gates/test_m9.py`:
- On `three_rooms`, `eight_rooms_corridor`, `two_levels_stair`: the TGraph wall-node graph has the same
  order, size and named vertices as the `Graph` one, and the TGraph door graph yields the same door
  pairs as `doors.door_graph`.
- TGraph build time ≤ Graph build time on `two_levels_stair` (measured 0.037 s vs 0.190 s).
- `distinct_topologies ≤ distinct` always; on `eight_rooms_corridor` beam seed 0 it is < `distinct`
  (the identical-office swaps collapse).
- `export_pyg` writes `nodes.csv`, `edges.csv`, `graphs.csv`; row counts match the options.
- M1, M5 and M7 door gates still green.

Iterate (max 2): a mismatch between TGraph and Graph graphs is a library fact → record in
`docs/TOPOLOGICPY_NOTES.md`, keep `Graph` for that call.

#### M10 — Measured engine fixes (≈ 1 week)

Build: (1) CP-SAT budget: the first solve gets the whole remaining budget, later solves
`remaining / (k − i)`; (2) redundant frontage constraint per corridor side (Σ widths of rooms touching
that side ≤ corridor length); (3) `verify.preverify(brief, placement)`: the five checks that need no
kernel (overlaps, required contacts, constraints, door planning, access) on integer boxes; (4)
`pipeline.generate(..., build="top", keep=K)`: pre-verify all, rank on box-computable scores, realise
only the K shown; `build="all"` stays the default for gates written before M10.

Gate `tests/gates/test_m10.py`:
- `preverify` never accepts what `verify` rejects on every option of every fixture generator pair used
  in earlier gates (no false accepts); it may reject less.
- `small_hospital` with `cpsat`, 300 s: ≥ 1 verified option (was 0 through the generator).
- `eight_rooms_corridor` beam k=8 with `build="top", keep=3`: same top-3 signatures as `build="all"`,
  `t_realise` ≤ half.
- `clinic` with `cpsat`: `t_gen` ≤ 60 s (was 89 s) with the frontage cut, same adjacency.

Iterate (max 3): hospital still empty → per-level decomposition with shafts fixed from the beam hint
(exploration note §2.3) before anything else.

#### M11 — A: soft stacking in CP-SAT (≈ 2 days)

Build: design note §A. Reified plane equalities between rooms on adjacent levels whose bands allow it,
weighted `w_stack` in the objective, hinted from the beam warm start.
Gate (extends `test_m4.py` in `test_m11.py`): on `two_levels_stair`, `three_levels_core`,
`apartments_four_levels` the best CP-SAT `stacking` ≥ beam best − 0.05 on the same seed; `t_gen` within
+20 % of the pre-M11 time; adjacency 1.0.

#### M12 — B: rectangular-dual generator (≈ 2 weeks)

Build: `spacetope/solve/dual.py` from `docs/experiments/2026-09-20_dual_proto.py`, with the three rules
of design note B.9 (through corridors on the outer walk, void ring with flank rooms on the wall,
staircase choice per void pair); generator `dual` registered with `multi_level: False`;
`GeneratorUnsupported` for non-planar wish graphs; options deduplicated by topology class (M9), not by
signature.
Gate `tests/gates/test_m12.py`:
- `eight_rooms_corridor`, `three_rooms`: `verified == options`, one option per topology class, adjacency 1.0,
  `t_gen < 60 s`; `eight_rooms_corridor`: `distinct_topologies ≥ 5`. (Corrected 2026-09-20: "≥ 5 on `three_rooms`" was
  ill-posed, see §5; a test pins that the dual reaches no more classes than the beam there.)
- `clinic`: ≥ 1 verified option.
- A K5 wish graph raises `GeneratorUnsupported`; nothing is returned.
- `dual` beats `beam` on `distinct_topologies` on `eight_rooms_corridor` (the reason it exists).
Known open (not gated): `house_ground`, `gallery_rich` (room-to-room doors); tracked in §6.

Iterate (max 4): low sizing rate → enumerate staircase directions instead of sampling them; then voids
between chained rooms.

#### M13 — C: Z3 cross-check (≈ 2 days)

Build: `bench/z3check.py`, `z3-solver` as a dev dependency. Gate `test_m13.py` (slow): distinct
required-touch assignments on `three_rooms` and a 4-room brief agree between Z3, CP-SAT with large `k`,
and bound the dual's count; the contradictory brief of the M4 gate is UNSAT.

#### M14 — topologicpy 0.9.71 (≈ 1 week)

Build: pin bump as a verify-everything task (all gates, every `[RUN]` fact in the notes rechecked);
`io/tpy.py` save/load through `Topology.ExportToTPY/ByTPYPath` beside the BREP path;
`score.egress` from `TGraph.DisjointPaths`/`MinimumCut` on the door graph; licence note updated.
Gate `test_m14.py`: TPY round trip keeps every cell dictionary and every door on all multi-level
fixtures; a brief with two stairs scores egress 2, with one stair 1; every earlier gate green on the
new pin.

#### M15 — E: corridors (≈ 2 weeks; M15a and M15b done, M15c measured and dropped)

Build: beam corner move for rooms needing a corridor and a room partner; frontage budget prune;
`circulation.corridor.segments: 2` expansion into chained boxes; gap-closing pass.
Gate `test_m15.py`: `school_three_levels` and `small_hospital` beam `verified ≥ 4/8`; `test_m15b.py`: a
two-segment corridor fixture realises with every room accessed. The third gate line, "M2 dead-space metric falls
on `hotel_floor`", was **withdrawn on 2026-09-20**: it assumed gaps that do not exist (§5), and `test_m15c.py`
asserts the property it was reaching for instead.

#### M16 — D: sequence pair + annealing (≈ 3 weeks)

Build: design note §D on the M12 sizer or on compaction; generator `seqpair`.
Gate `test_m16.py`: on a 60-room synthetic level `verified ≥ beam`, `t_gen < 60 s`; warm-started from
the beam on `eight_rooms_corridor` deviation ≤ beam. **Both lines failed on 2026-09-21** (§5). The module
`spacetope/solve/seqpair.py` and its gate stay as a tested research result: the gate now pins what the encoding
does, what the annealer does not, and why the generator is not registered.

#### M17 — Brief programmes and L0 (≈ 1 week)

Build: `spacetope/programme.py` (`sample`, `variations`), `programmes/*.yaml` (office, secondary_school,
clinic, housing), CLI `spacetope programme`, dataset rows through `learn/dataset.placement_row`. Format
documented in `docs/PROGRAMMES.md` (tracked, unlike the dated notes).
Gate `test_m17.py`, all three lines met: 100 sampled briefs per programme validate; the frontage reading
predicts a hard brief; ≥ 5,000 pre-verified rows per hour. `synth.py` stays rather than being replaced, since
the M6 and M16 records depend on the briefs it draws.

#### M18 — Step environment and derivation tracer (≈ 1 week)

**Why.** A separate repository trains a small transformer to choose the beam's moves itself, under a mask of the
legal moves. It needs three things the beam computes but does not expose: a name for each move, the legal set at
every step, and the move sequence behind each option. The rule of this milestone is that **the beam's results do
not change**: everything added is a read-out of what it already does. Built on a branch from `m25-field`, so the
"results unchanged" baseline is taken there.

Build:
- **Named offsets.** `named_offsets_for` returns `(offset, kind, ref)`; `offsets_for` keeps its signature and
  output, built on it. Kinds in priority order (`beam.ALIGN_KINDS`): `start`, `end`, `centre`, `door_hi`,
  `door_lo`, then for each co-planar box `flush_lo`, `flush_hi`, `flush_lo_out`, `flush_hi_out` (with that box as
  `ref`), then `stretch_hi`, `stretch_lo` on a stretchable corridor. The first kind in this order names an offset.
- **Move descriptor.** `Move(space, host, side, rot, align, ref, pass_)`; `pass_` is `partner`, `any`, `graze` or
  `seed` (the first space of a level with nothing fixed). `moves_named` returns `(Move, placement)` pairs;
  `moves` returns what it always returned, built on it.
- **Parent pointers.** `State.moves`, extended by `extend_state(..., move=)`. Dedupe by `key` is unchanged.
- **Derivations out.** `beam_search(..., derivations=)`, `beam_multilevel(..., derivations=)` and the registry's
  `beam` take a list and receive one entry per returned option (`beam.derivation_entry`): brief, seed, effective
  `BeamParams`, and per level its seed, space order, fixed cores, placed boxes and moves; the option before
  re-dimensioning; its signature after.
- **Step environment.** `spacetope/step.py`: `StepEnv(brief, params, seed)` with `reset`, `legal`,
  `legal_moves`, `step`, `undo`, `done`, `placement`, `space_to_place`, `level`, `option`. It uses the beam's own
  ordering, tight corridors, envelope, cores-first stacking and per-level seeds. No topologicpy.
- **Bench.** `bench.py --trace DIR` writes `DIR/<fixture>_<seed>.jsonl`, one derivation per line.
- **Re-dimensioning made deterministic (the one change to results, decided 2026-12-04).** `redim.redimension`
  ran CP-SAT on 4 workers and returned the first worker's optimum; where optima tie (same objective, different
  boxes) the option changed from run to run. Measured on identical input: 1 of 72 single-level options gave
  different boxes and a different signature over 10 runs (`gallery_rich`, seed 4). Every fixture solve ends at
  the optimum in under 0.02 s, and 1 and 4 workers reach the same objective on all 80 solves. Now: 1 worker,
  `random_seed = 0`, `max_deterministic_time = time_limit`, wall clock 10 × as a guard; 0 of 80 options vary over
  10 runs. New baselines on 5d83090 with this change alone: `tests/gates/m20_beam_reference.json`,
  `tests/gates/m18_beam_reference.json`, `bench/history/2026-12-04_redim_deterministic.csv` (the earlier
  `2026-12-03_m18_before.csv` is kept as the record).

Gate `tests/gates/test_m18.py`: results unchanged (scoreboard rows against
`bench/history/2026-12-04_redim_deterministic.csv`, timings excluded, rows matched on generator, fixture and
seed as `bench.py` writes them, and placement hashes for every fixture and seeds 0–4
against `tests/gates/m18_beam_reference.json`); `offsets_for` unchanged on 1,000 recorded calls; every
derivation of every fixture and seed replays through `StepEnv` to the beam's placement and option exactly;
`legal_moves` equals `moves` along 50 random walks per fixture; 1,000 steps each undone restore the state;
multi-level derivations replay with cores identical across levels; `spacetope.step` imports no topologicpy.

#### Learning L1–L3 (research, parked)

Entry conditions in the exploration note §5: L1 needs a decoder (M12 or M16) with ≥ 90 % decode
success; L2 needs L1 and a millisecond environment; L3 needs a synthetic-data plateau. Four training
rounds per phase, then a decision.

### 4.10 Affinity programme M19–M21 (started 2026-11-15)

Planned 2026-10-24 together with the bridge (M18a contract, M18b polygon envelope) and curves (M22–M24).
Affinity is built first on branch `m19-affinity`: it is pure Python on integer boxes, touches no kernel, and
every change it makes to the brief and to the option is **additive** (new optional keys), so it does not
wait for the versioned contract. M18a still comes before anything that changes an existing key.

| # | Milestone | Status |
|---|---|---|
| M19 | Affinity: vocabulary, expansion and measurement (no generator changes) | **done 2026-11-15**, gate 31 green; baseline in `bench/history/2026-11-15_m19_affinity.csv` |
| M20 | Affinity in the generators: `must`/`never` hard (an eighth verify check), `should`/`avoid` soft | **done 2026-11-15**, gate 17 green; baseline in `bench/history/2026-11-15_m20_affinity.csv` |
| M21 | Site orientation and sun (`site:` block, `facade: sun`, the plan symmetries as a post-pass) | **done 2026-11-15**, gate 34 green; baseline in `bench/history/2026-11-15_m21_site.csv` |
| M42 | CP-SAT pursues `exterior`, `facade` and `near` (only without a circulation section); `affinity.commitment` names each wish required, pursued or reported | **done 2026-12-24**, gate `gate_m42` 11 green |

**What an affinity is.** A wish that relates a space to another space, to a group of spaces, or to the
site, with a strength. A required contact (`contacts:`) stays what it is and is still measured by
`adjacency`; affinities are the wishes beside it. The scale follows Muther's SLP chart: A → `must`,
E/I/O → `should` with weights 4/2/1, U → nothing, X → `avoid`.

**Strengths.** `must` and `should` want the kind met; `never` and `avoid` want it not met. `must` and
`never` are hard, `should` and `avoid` are soft and carry a `weight` (default 1). In M19 nothing is
enforced: hard misses are reported, not filtered.

**Kinds**, each a predicate on integer boxes (expanded brief + placement, no kernel):

| Kind | Between | Met when | Parameter (default) |
|---|---|---|---|
| `touch` | space–space | a shared vertical wall at least `min` long | `min` 0.9 m (a door) |
| `near` | space–space | walk-graph depth ≤ `depth` (door graph, or the access graph on legacy briefs) | `depth` 2 |
| `apart` | space–space | no shared wall, floor or ceiling | — |
| `stack` | space–space | on adjacent levels and plan overlap ≥ `overlap` × the smaller footprint | `overlap` 0.5 |
| `same_level` | space–space | same z band | — |
| `facade` | space–site | uncovered wall on the named side ≥ `min` | side `N|E|S|W` (`sun` waits for M21), `min` 1.0 m |
| `exterior` | space–site | uncovered wall on any side ≥ `min` | `min` 1.0 m |
| `ground` / `top` | space–site | on level 0 / on the highest occupied level | — |

Compass until M21 gives a site north: **N = +y, E = +x, S = −y, W = −x**. "Uncovered" is the reading
`daylight` already uses (wall length not covered by a full-height neighbour), kept per side; a courtyard
wall counts as outside. `wishes.exterior: true`, written by the programmes and the fixtures and read by
nothing until now, is read as `{exterior: true, strength: should}`.

**Brief format** (all optional, older briefs unchanged):

```yaml
spaces:
  - {name: bath_1, w: 2.4, l: 2.0, h: 3.0, tags: [wet]}
  - {name: bed_1,  w: 3.6, l: 3.2, h: 3.0, tags: [quiet],
     affinities: [{facade: S, strength: should}, {apart: plant, strength: must}]}
affinities:
  - {between: [ward_1, nurse_station], kind: near, depth: 2, strength: should, weight: 4}
  - {tag: wet, rule: stack, strength: should}        # every wet room sits over or under another wet room
  - {tag: wet, rule: cluster, strength: should}      # every wet room shares a wall with another wet room
  - {tags: [quiet, noisy], rule: apart, strength: must}   # every quiet–noisy pair
  - {tags: [ward, nurse], rule: near, strength: should}   # every ward near some nurse space
  - {tag: teaching, rule: same_level, strength: should}   # all on the level of the first
```

`tags` and `affinities` are fields of `Space` and `Brief`, not entries of `wishes` (CP-SAT hashes the
wishes). The brief stores what the architect wrote and round-trips it verbatim.

**Expansion.** `affinity.expand(brief) -> list[Affinity]` is a pure, deterministic function of the brief,
computed on demand and never stored, so it cannot duplicate on a second `prepare`. An `Affinity` is
`(kind, a, others, strength, weight, params, source)`: `others` is empty for site kinds, one name for a
pair, and several for the group rules, which are met when **any** of the others satisfies the predicate
(`stack` and `cluster` cannot be written as fixed pairs before levels are assigned). Generators will
only ever see this list, never tags. Tag rules apply to the spaces that carry the tag; generated
corridors and shafts carry none. `prepare` validates (unknown space, kind, strength, side or rule is an
error; a tag no space carries is a warning) on both the circulation path and the legacy path.

**Measurement.** `affinity.measure(brief, placement) -> dict`:
`{"score": float, "soft": {"met", "total"}, "hard": {"met", "total"}, "unmeasured": int,
"items": [{"kind", "a", "others", "strength", "weight", "met", "value", "target", "unit", "by", "source"}]}`.
`score` is the weighted share of soft affinities satisfied, in [0, 1], and 1.0 when there are none;
`value`/`target` say by how much (metres of wall, depth, overlap share); `by` names the partner that
satisfied a group rule. `facade: sun` is listed as unmeasured and left out of the score until M21.

**Where it shows.** `Option.analysis["affinity"]` (reported, not ranked — `METRICS`, the ranking weights
and the scoreboard columns are unchanged, so every earlier gate is untouched); the option card in the
canvas (a bar and the list of missed wishes); `spacetope affinity <brief> <placement>` on the CLI.
`daylight` keeps its meaning in M19; redefining it to "asked for an exterior wall and got one" changes a
ranked score and belongs to M20.

Gate `tests/gates/test_m19.py`:
1. Parse and round trip: a brief with tags and all three affinity forms survives
   `to_dict`/`from_dict`, `prepare` (twice), `floors.brief_for_levels` and `programme.variations`.
2. Every kind and both polarities measured correctly on hand-built placements, including each group rule,
   a rotated room and a shaft.
3. Validation: each malformed affinity gives one plain-language problem.
4. Generators untouched: on the fixtures with affinities added, the beam returns the same placements
   with the `tags`/`affinities` keys stripped; no module under `spacetope/solve/` imports `affinity`.
5. `affinity.py` imports no topologicpy; the report on an option equals `measure` on its placement.
6. Baseline recorded: `bench/affinity_baseline.py` writes `bench/history/<date>_m19_affinity.csv`
   (fixture, generator, seed, verified, affinity, soft met/total, hard met/total) for beam seeds 0–2 on
   every fixture that carries affinities: wet stacking and clustering in the school and the hospital,
   quiet/noisy separation in the school, flat-over-flat stacking in the apartments, exterior in the
   clinic and the offices (`two_levels_stair`, `three_levels_core`).

Iteration: two rounds on a failing line. If line 4 fails, the change that touched a generator is
reverted rather than the line loosened.

#### M20 — Affinity in the generators (started 2026-11-15)

Margin fixed by the architect 2026-11-15: mean soft affinity over verified beam options, seeds 0–2,
≥ 0.90 on `school_three_levels` (baseline 0.795) and ≥ 0.82 on `small_hospital` (0.724); no fixture below
its M19 baseline; verified count and generation time no worse.

**What was measured before designing** (kernel-free, beam, 24 options per fixture). The whole gap is the
wet rules: `stack` met 9 % on the hospital and 44 % on the school, `cluster` 73 % and 56 %; exterior and
the quiet/noisy `apart` are at 100 %. Nine in ten stack misses have **zero** overlap, not a small one: the
beam places small rooms last and interleaved, so each level's wet rooms land wherever the corridor has
wall left, and it never offers a lower level's room as an alignment position. A full stack is possible
(four wet rooms per level on stacked corridors). Reordering what the beam already returns cannot reach
the gate (best single option 0.794 and 0.881), and a same-footprint swap pass reaches 0.786 on the
hospital and has no candidates on the school. A scratch prototype of the three beam changes below
reached 1.000 on both, with adjacency, deviation and time unchanged.

**Hard: the eighth check.** `affinities` joins `verify.CHECKS` and `preverify`, both calling
`affinity.hard_misses(brief, placement)`; an option that misses a `must` or breaks a `never` is not
shown, and the check's detail names the wish. Unmeasured items do not fail it. `prepare` rejects a `must`
`apart` (or `never` `touch`) on a pair that also has a required contact.

**Beam** (`solve/beam.py`, `multilevel.py`), all driven by the expanded list, never by tags:
1. *Group runs.* Spaces joined by `stack` or `touch` group affinities (and `must` `touch` pairs) are
   ordered as one consecutive run placed right after the level's corridors and shafts
   (`BeamParams.affinity_order`, default on). Shafts sit at the same place on every level, so "the first
   slots after the core" recur level over level.
2. *Move term.* `w_affinity` = 8 per unit of soft weight for each `touch`, `apart`, `stack` or
   `same_level` item met in the partial placement (an `avoid` broken costs the same). Above the
   contact-area signal (≈ 4 per wall) and the plane bonus (≤ 3), far below `w_required` = 30, so it never
   trades away a required contact. `beam_multilevel` passes the finished lower level as named boxes
   (`below`) so `stack` can be judged when the upper room is placed.
3. *Alignment offsets.* For a space with a `stack` affinity, its partners' boxes on the level below are
   offered as alignment positions.
4. *Hard rules.* A move that makes a `must` `apart` / `never` `touch` pair touch is dropped (unless the
   pair names a corridor, which can still stretch; the check is the backstop). A `must` `touch` pair is
   ordered like a required room pair and rewarded at `w_required` once met. After redimensioning on
   single-level briefs, a result that breaks a hard rule falls back to the placement before it.
Not scored in the search: `exterior` and `facade` (already met; the final outline is unknown mid-search),
`near` (doors are planned afterwards), `ground`/`top`. These stay measured and ranked.

**Levels.** `assign_levels` honours `must` `ground`, `top` and `same_level` as it honours `wishes.level`.

**CP-SAT** (`solve/cpsat.py`), `CpsatParams.w_affinity` = 80 000 per unit of soft weight (the beam's 8,
in the objective's units):
- `touch`, pair or any-of: `_touch_literal` × 4 sides per same-level partner; `must` is a clause,
  `should` a rewarded hit literal, `never`/`avoid` the negation.
- `apart`: four separation literals per pair (strict on a level, plan-disjoint across adjacent levels).
- `stack`: per partner on an adjacent level, overlap ≥ √`overlap` of the smaller nominal side on each axis
  (sufficient for the area share, no products); any-of over partners.
- Level kinds are constants from `assign_levels`. `exterior`, `facade` and `near` are not modelled; the
  check and the ranking judge them. Affinity terms are skipped past a literal budget, as M11's are.

**Ranking.** `affinity` joins `METRICS` (`score` and `cheap_scores` both take `measure(...)["score"]`,
1.0 without affinities, so plain briefs rank as before) with rank weight 5, between `daylight` 2 and
`adjacency` 10; `rank` and `evaluate_top` share one weights table. **`daylight` is not redefined**: the
exterior wish is now inside a ranked score, and counting it again under another name would weigh it
twice; `daylight` stays the plain reading of rooms with an outside wall.

**Deferred.** Wet rooms touching a generated riser shaft (the truer reading of `stack`) is a follow-up;
M20 uses plan overlap, which is what M19 measures. `treemap` and `dual` do not search on affinities;
`dual` says so when the check removes every layout.

Gate `tests/gates/test_m20.py`:
1. Hard rules: on `eight_rooms_hard` (`storage` must touch `wc`, `wc` must stay apart from `meeting`; the
   M19 beam met both in 5 of 24 options, none on seeds 0 and 2) every beam seed 0–2 and CP-SAT return at
   least one verified option, and every verified option meets every hard rule.
2. The check: a placement that breaks a `must` fails `affinities` in `preverify` and in `verify` with the
   wish named; the two never disagree on the fixtures.
3. Soft: the margin above, on beam placements that pass `preverify`, seeds 0–2.
4. No regression: `bench/history/<date>_m20_affinity.csv` (real verifier) has no fixture below its M19
   row in `affinity` or `verified`.
5. Untouched where nothing is asked: for every fixture without a `touch`/`apart`/`stack`/`same_level`
   affinity the beam returns placements identical to the M19 commit's (hashes recorded before the change
   in `tests/gates/m20_beam_reference.json`).
6. Time: beam `t_gen`, median of three, ≤ 1.25 × the M19 figure on the school and the hospital
   (20.4 s and 4.3 s measured).
7. CP-SAT: on a small two-level brief with soft `stack`, `touch` and `apart`, the affinity score with
   `w_affinity` on is ≥ the score with it off and every `must`/`never` holds; a contradictory pair of
   hard rules is reported impossible.
8. Ranking: `affinity` in `METRICS`, box-only equals kernel value, one weights table.
M19's line 4 ("generators untouched") is retired by this milestone and replaced by line 5.

#### M42 — CP-SAT pursues exterior, facade and near (2026-12-24)

Until M42 the exact generator searched on `touch`, `apart` and `stack` and only measured the rest. `exterior` and `facade`
wishes now become literals that pin a wall of the room on the plan boundary (x = 0, y = 0, and the envelope's far planes when
the brief has an envelope), with the wall length at least the wish's `min`; nothing lies beyond those planes, so the wall is
uncovered whatever the neighbours do (sufficient, never weaker than `affinity.measure`). `near` is built only where the walk
is by shared walls (no circulation section): a direct touch of door width. With circulation, two rooms on a level with one
corridor are two doors apart already, so nothing is rewarded, and other cases are reported, not pursued.

Not modelled, so still reported only: `avoid` and `never` of `exterior`, `facade` and `near` (a gap inside the plan also leaves
a wall uncovered, so a sufficient literal does not exist), `near` across levels or corridors, and `facade` toward +x or +y
without an envelope. A hard `never exterior` can therefore leave a verified-looking option that the eighth check rejects.

Measured on `eight_rooms_hard`, `school_l_corridor` and `clinic` (seed 1, four options, 20 s): verified options and mean affinity
equal or higher in every case, with the clinic solved in about a quarter of the time (21 s to 5 s) and `school_l_corridor`
returning four options instead of two on seed 0, with affinity 0.875 to 1.000 on seed 1. The fixtures' affinity scores were
already near 1.0, so the gate holds the cost at zero and does not claim a larger gain. `affinity.PURSUED` and
`affinity.commitment(generator, kind, strength, circulation)` give the mark the canvas shows (`required`, `pursued`, `reported`).

Front end, stages F1 to F3 (2026-12-24): each wish on an option card shows its SLP letter (A, E, I, O, X, XX, with the plain word on
hover) and a mark for what the generator did with it (`required`, `pursued`, `reported`, from `affinity.commitment` through
`analysis.affinity.items[].commitment`); the "not measured" count names the wishes; the open option has a ledger of every wish by
space, and a click lights the wish's spaces in the 3D view; a grid compares wishes across options (only the ones that differ by
default) and sorts the cards by one wish. Browser tests: `e2e/tests/wishes.spec.js` (mocked), `affinity.spec.js` and `flow.spec.js`
unchanged and green. Not yet built: a north arrow and a dashed line in the 3D view, and F4 to F7 (authoring by sentence, acting on a
missed wish, the diagram lens and editor).

#### M21 — Site orientation and sun (started 2026-11-15)

**Measured before the design** (beam, seeds 0–2, pre-verified options, four briefs with `facade` wishes
added; score over the facade items only): as generated the school meets 0.194, the hospital 0.439, the house
0.522, the clinic 0.506. No generator acts on `facade`, because the outline is unknown until the plan is
finished. Turning or mirroring a finished plan changes which wall faces which way and nothing else: over 95
placements × 8 symmetries the only check that ever changed was `constraints` (the envelope), and only under
quarter turns; door pairs, every score except `affinity`, and every non-facade affinity item were identical.
Best of the symmetries that keep the envelope: school 0.806, hospital 0.596, house 0.974, clinic 0.595.

**The site.** A brief may carry `site: {north: <degrees>, hemisphere: N|S}`. `north` is degrees clockwise
from plan +y to true north, default 0 (today's compass); `hemisphere` defaults to `N`. A compass side maps to
the box side whose outward normal is within 45° of it; at exactly 45° two box sides tie and either meets the
wish, and the item says so. `site` round-trips, survives `circulation.expand`, and is validated in `prepare`.

**Sun.** `facade: sun` is the side facing the equator: S in the northern hemisphere, N in the southern, with
the same predicate and `min` as any `facade`. It is **orientation, not insolation**: no altitude, season or
obstruction, met or not met, no partial credit. The report says "faces the equator", and a solar study is a
separate milestone if it is ever wanted. `topologicpy.Sun` is not used (it needs `ephem` and installs it at
import, and `affinity.py` stays kernel-free).

**The pass.** `spacetope/orient.py`: the eight symmetries of the rectangle applied to the whole placement
(all levels together, z untouched, moved back to the origin), keeping those whose bounding box still fits
the envelope (a fit test per placement; on the enveloped fixtures that is usually the four that keep the
box). For each option `pipeline.generate` picks the symmetry with no more hard misses and the highest soft
facade score, identity on ties, **before** de-duplication; doors are derived afterwards as now. It runs only
when the brief has a `facade` wish, so every other brief is untouched and no generator changes. The choice
is recorded in `Option.analysis["orientation"]` (`symmetry`, facade score before and after). Mirroring is
valid only while doors have no hinge and stairs no run direction; the module says so.

**Limits, stated up front.** On corridor plans the pass only chooses which side of the corridor faces the
sun; it cannot put more rooms on that side (hospital and clinic stop near 0.6). Swapping same-footprint
rooms across the corridor is the honest next step and is **not** in M21. Mirror images share a signature, so
de-duplication can return fewer distinct options (house, seed 0: 7 → 5); the gate records the loss.

**Fixtures.** `fixtures/site/` (a subdirectory, so no earlier gate's fixture glob sees it):
`school_three_levels`, `small_hospital`, `house_ground` and `clinic` with facade wishes, one of them with
`facade: sun` and a `site.north` that is not 0.

**Gate** (`tests/gates/test_m21.py`, marker `gate_m21`):

1. `site` survives `to_dict`/`from_dict`, `prepare` twice, `circulation.expand`, `brief_for_levels` and
   `variations`; each malformed key gives one named problem.
2. Compass: hand-built boxes at `north` 0, 30, 90, 180, 270 and 45 (the tie) resolve to the right box
   side; `sun` follows the hemisphere; with no `site` every M20 report is unchanged.
3. Neutral: on every fixture and the four site briefs, each symmetry the pass accepts passes `preverify`
   exactly when the original does and leaves `cheap_scores` equal except `affinity`; kernel `verify` agrees
   on a sample.
4. Margin (beam, seeds 0–2, pre-verified options, facade items): school ≥ 0.80, hospital ≥ 0.59, house
   ≥ 0.96 (0.97 until 2026-12-30, §5), clinic ≥ 0.59, and no option ends below its as-generated facade score or with more hard misses.
5. Untouched: on a brief without a `facade` wish the pass is the identity; the M20 beam reference hashes
   and `bench/history/2026-11-15_m20_affinity.csv` reproduce.
6. Verified count per seed on the four site briefs is no lower with the pass than without; the loss of
   distinct signatures is written to `bench/history/<date>_m21_site.csv`; the pass costs ≤ 5 % of beam
   `t_gen` on the school (measured, median of three).

Iteration: three rounds on line 3 or 6. If the margin is missed, the number is recorded and the scope
re-decided; the threshold is not moved.

### 4.11 Field programme M25–M29 (started 2026-11-23)

> M27 and M28 were removed on 2026-12-30 (M49 A): the plans were not good enough to keep. Their text stays as a record.
> `field.py`, `/api/field/*`, `spacetope field` and `fixtures/field/` no longer exist; the paths, storeys and
> relaxation that `volume` uses are in `spacetope/storeys.py`. `site.boundary` is accepted and not read.

Built on branch `m25-field`, off `m19-affinity`. Until now a brief placed boxes. A **field brief** is a schedule
of spaces with areas and affinities, a site outline and one or more paths drawn through it; contacts are not
written, they emerge, and a space is any plan polygon. M22–M24 (curves) keep their numbers; M18a/M18b are still
not built, and the site outline here is the first polygon the engine accepts (`site.boundary`, additive).

| # | Milestone | Status |
|---|---|---|
| M25 | One measure for boxes and cells (`spacetope/layout.py`) | **done 2026-11-23**, gate 23 green |
| M26 | Five tessellations and one way into topologic (`tessellate.py`, `cells.py`) | **done 2026-11-23**, gate 24 green |
| M27 | Field briefs: site, paths, relaxation, stack-up, options per aspect (`field.py`) | done 2026-11-23, **removed 2026-12-30** (M49 A) |
| M28 | Live canvas: field mode, `/api/field/solve`, `/api/field/options` | done 2026-11-23, **removed 2026-12-30** (M49 A) |
| M29 | Bodies on springs in a three-dimensional void; storey cells, and free cells as a sketch (`volume.py`) | **done 2026-11-23**, gate 19 green, `e2e/tests/volume.spec.js` 4 green |

#### M25 — One measure for boxes and cells

**The common form.** A `Prism` is a plan polygon in whole millimetres between two heights; a `Layout` maps
space names to prisms. A box is a rectangle prism (`from_placement`), so nothing is lost. `conform` rounds
every vertex to a millimetre and puts each vertex that lies on a neighbour's wall into that wall (a neighbour
is a prism whose height range overlaps; the pass repeats, because a shaft carries a vertex from one level to
the next). After it, **a wall two spaces share is one edge that both rings hold**, and `Table` indexes every
edge once.

**Readings**, all off that index: longest shared straight wall and shared height (`touch`); contact area
(walls plus the plan overlap where one's ceiling is the other's floor); uncovered wall per wall line with the
bearing of its outward normal; the walk graph (the door rules of M7, the legacy access rule, or the path rule
below). A *wall* is the set of collinear edges facing one way, compared exactly on integers, so a box side is
one wall and `facade` is "an uncovered wall whose normal is within 45° of the side", the M21 rule with no
special case for the tie. `affinity.measure` was split: `affinity.report` builds items, tallies and score
from two readers, and both geometries call it.

**Gate** (`tests/gates/test_m25.py`): on every fixture that validates and the four site briefs, beam seed 0,
four placements each (76 placements): the affinity report is **equal as a dictionary** to `affinity.measure`;
`adjacency`, `compactness`, `circulation`, `vertical`, `envelope_fit`, `daylight` and `affinity` equal
`score.cheap_scores` to 1e-6; the walk graph has the same edges as `plan_doors`/`access_graph`. Hand cases for
cells that are not boxes (a slanted shared wall, a turned north). 64 spaces on three levels read in under a
quarter of a second (measured about 10 ms). `deviation` and `stacking` are box readings and are **not** carried
over; cells report `area_deviation`, `exposure`, `regularity` and `path_depth` instead.

#### M26 — Tessellations and the way into topologic

`tessellate(kind, region, seeds)` divides a plan region among seeds that each ask an area, and returns one
simple polygon per seed. Areas are shares of the region.

| Kind | How | Character (club brief, six seeds) |
|---|---|---|
| `voronoi` | nearest seed owns the ground | free areas (mean area off 0.24), faceted |
| `power` | weighted Voronoi; weights move until each cell has its share (Aurenhammer; Voronoi treemaps) | areas within 0.16 here, 0.03 on the pavilion |
| `slice` | straight cuts by area, across the side where the seeds part most cleanly | exact areas (0.03), the most regular rooms (0.86) |
| `grid` | rooms grow as rectangles on a square module (Lopes et al. 2010), leftovers filled cell by cell | boxy rooms, areas off by a third |
| `hex` | cell-by-cell growth on a hexagonal module, then a pass that drains surplus between neighbours | honeycomb walls, areas within 0.11 |

A region in several parts is divided part by part; ground no seed was given goes to the neighbour it touches
most; a cell cut in pieces keeps the piece its seed is in. All kinds are covered by one partition test
(coverage and no overlap to 0.2 %) on a concave site.

**The way in** (`cells.py`) is the same for every kind and for boxes: conformed layout → one `Cell` per space
built face by face (floor, ceiling, one quad per wall edge, holes allowed) → `CellComplex.ByCells` (the kernel
imprints one level's plan on the next) → dictionaries by selector → read back. Cells are planar-faced, so
none of the curved-contact trouble of M22–M24 applies. The kernel is given rings without the collinear
vertices `conform` adds (it imprints neighbours itself). `verify_layout` runs nine checks; the one that
matters is `contacts`: **the pairs of cells the kernel joins by a face must be the pairs the measure says
share a wall, floor or ceiling** (contacts under 0.01 m² and faces of no width are not insisted on).

**Gate** (`tests/gates/test_m26.py`): partition and area lines above; every kind on both field fixtures builds
with `built`, `cell_count`, `no_slivers`, `contacts` and `dictionaries` green (10 builds); a box placement goes
through the same door and passes the same five checks.

#### M27 — Field briefs

    site:   {boundary: [[x, y], ...], setback: 3, north: 20}
    paths:  [{name: walk, width: 2.4, points: [[x, y] | [x, y, level], ...]}]
    spaces: [{name: gym, area: 120, tags: [loud], affinities: [...]}]     # `area` instead of w and l

- **Path cells.** A path with plain points runs on every level, with a stair over its first metres. A path
  whose points carry a level runs where they say, and a leg between two levels is a stair that stands on both:
  a path through the volume. A contact with a path becomes a contact with its cell on the room's level.
- **Stack up.** With no `levels`, the count is the fewest on which the rooms fit in 85 % of the ground left by
  the paths. Rooms that must share a wall share a level.
- **Relaxation.** Rooms are discs. Discs on a level do not overlap; contacts and `touch`/`near` draw together,
  `apart` pushes off, `stack` lines up across levels, `facade`/`exterior` lean on the outline. Every room stays
  in the band beside its level's path and slides along it (`front`, on by default), and because rooms cannot
  pass each other there, they may trade places when that brings wished neighbours together. Deterministic per
  seed; pinned rooms do not move.
- **Mass.** The path's centre line, run on to the outline, cuts the ground into sides. On each side the ground
  the rooms divide is the mass round their discs, grown until it holds their areas (`voronoi`, `power`, `hex`),
  or a band of even depth along the path (`slice`, `grid`).
- **Walking.** A room opens onto a path cell through a door-wide wall; path cells open onto each other; two
  rooms are joined only where the brief asks that contact. `reach` fails, by room name, when a room has no such
  wall.
- **Options, the spacetope way.** Candidates over seeds × kinds are read without the kernel; for each aspect
  (`affinity`, `compact`, `daylight`, `true areas`, `regular rooms`, `short walks`, `lean circulation`,
  `open ground`) the best passing candidate is climbed a few steps further and chosen, plus the best balance;
  only the chosen are built and verified in topologic.

**Measured** (2026-11-23). Club (22 rooms, 1450 m² on 1300 m², two levels): a solve takes 0.2–0.35 s; 12 of 30
solves (five kinds × six seeds) pass every kernel-free check, every failure being `reach`; a kernel build takes
about 4 s (hex 10 s). Pavilion (8 rooms, a path that climbs): 20 of 20 pass, a solve takes 0.07 s.

**Gate** (`tests/gates/test_m27.py`): the brief round-trips; stack-up, path cells and the must-touch level
rule; bad briefs are named; the climbing path joins both levels on every kind; every solve is complete and
free of overlaps, and keeps the hard wishes on every kind but `hex`; at least 10 of 30 club solves pass
everything and every failure names its rooms; areas and regularity order the kinds as the table says; same
seed, same plan, under 1.5 s; a pinned room stays; moving the path moves the mass; the options carry one
champion per aspect, each at least as good as every passing candidate and each verified in the kernel.

#### M28 — Live canvas

`POST /api/field/solve` is stateless and kernel-free: brief, kind, seed, positions and pins in; positions,
cells, scores, affinity report and checks out. The canvas has a `field` mode: site and setback, the path with
a handle per point, a seed per room, cells per level. Dragging a room pins it; while the pointer moves the
plan is re-tessellated without relaxing, and on release the other rooms settle. Dragging a path handle does
the same with the path. Only the newest request counts. `POST /api/field/options` returns the chosen options
with a GLB meshed from the built cells; an option is shown in plan or in 3D.

#### M29 — Bodies on springs in a void

**Measured before the design** (a spike on the club schedule in a stepped void, 2026-11-23). One relaxation
step for 22 bodies costs 0.55 ms, so the model can be live. Three findings shaped the rest. (1) A sphere with
the volume of a 70 m² room is 7.8 m tall, more than two storeys: bodies must be **lenses**, plan radius from
the area and height from the storey. (2) Bodies cannot fill a void: packed spheres leave a quarter to a third
of it empty, and with the schedule asking 85 % of the void the bodies overlapped by up to 35 %. **The cells
fill the void, not the bodies.** (3) Bodies do not find the empty storeys alone, because they cannot pass
through each other: the two lower storeys were asked 15–20 % over what they hold while the tower stood half
empty. Free polyhedral cells do merge in the kernel, but only at full precision: rounded to millimetres the
sloping faces are no longer planar and nothing builds.

**The contraption** is the original graph, afloat. A space node is the centre of a body; its six wall nodes
sit on the body's surface; a contact is a spring. A spring between two wall nodes has a direction
(`a.ceiling — b.floor` draws b over a, `a.+x — b.-x` puts b to the east on a's storey), and
`springs_from_assembly` reads them off any box option. A contact with no side stated is a spring between
centres, and affinities are weaker springs, as in M27.

    void: {blocks: [{boundary: [[x, y], ...], levels: [from, to]}, ...]}

- **The void** is a stack of blocks; a storey's ground is the union of the blocks standing on it.
- **Fill.** Every body is grown by one factor so that the storey areas they ask equal the ground the void has;
  `scales` inflates a room on top of that, and the factor falls for everyone else.
- **Relaxation.** In plan the bodies behave as M27's discs; height is measured in a stretched space so a lens
  acts as a sphere; a floor pull grows as the run cools. Every 25 steps the storeys are put right: bodies tied
  to each other (must-contacts, level wall-node springs) move as one unit, and a unit goes to another storey,
  or trades storeys with another unit, whenever that lowers first the over-asking and then the unmet wishes.
  `must` ground and top wishes fix a storey. Deterministic per seed; a pinned body stays where it was dropped.
- **Storey cells (the default).** Storeys are cut from the bottom up with the tessellations of M26, over the
  whole storey ground. A room that stands through several storeys is cut only from ground all of them have,
  and the rooms above divide what is left. The result is a `Layout`, so M25's measure, M26's kernel check and
  M27's readings apply unchanged; with a path, each storey's rooms then line it as in M27.
- **Free cells (a sketch).** A three-dimensional power diagram of the same bodies, cut to each block's convex
  hull, weights moved until a room's pieces hold its share of the volume; built in topologic at full
  precision. A room that crosses a block is in several pieces, each a named cell. Walls slope, so the storey
  measures do not apply; the sketch reports the volume error and how many faces are level, upright or sloping.

**Measured** (stepped void, 22 rooms, four storeys, five kinds × four seeds). 19 of 20 solves pass every
kernel-free check (the miss is `hex` and its short walls); a solve takes 0.35 s (median), an inflation
answered from the current state 0.19 s; no storey is asked more than 6 % over its ground, and a small storey
can stay a room short (up to 30 % under); a room's area is within 0.17 (`power`) to 0.39 (`voronoi`) of its
share. The sketch: 43 pieces for 22 rooms, volume within 3 % of the shares, 39 % of faces sloping, computed
in 0.3 s and built in about 5 s.

**Gate** (`tests/gates/test_m29.py`): the void round-trips and a bad one is named; bodies are lenses and fill
the void; storeys balance (none over by a tenth, none under by more than 0.30) and hard wishes fix theirs;
every solve is whole, free of overlaps and inside the void on every storey; a tall room stands through two
storeys and nothing above overlaps it; same seed, same contraption; an inflated body gains ground in under a
second; a moved body is pinned on its storey; wall-node springs put a body east of, south of and over
another; a box option yields its springs; with a path the storeys' rooms line it and the stair joins them;
three kinds verify in the kernel; the sketch fills the void and every piece is a cell.

**Every box brief as a volume brief.** `volume.from_brief` (and `spacetope volume BOX_BRIEF --write F`) keeps
the rooms with their sizes, tags, affinities and level wishes, turns the corridor into one path on every
storey (a spine down the long middle, or a U where the rooms want more frontage than a spine has), turns a
contact with the corridor into a contact with that path, and drops stairs and lifts, since a path on several
levels brings its own stair. The void takes the envelope's proportions but is sized so the rooms fill 80 % of
each storey beside the path: the envelopes of the box briefs are loose, and filling one as written made rooms
up to eight times the area asked. All 20 briefs (16 fixtures and the four site briefs) are on file in
`fixtures/volume/`. Measured: 14 of 20 pass every check at seed 0 with `power`; over three kinds and three
seeds 18 of 20 have a passing solve; the two 58-room three-level schools stop at 95 % of rooms on the path.

**Canvas.** A `volume` mode: the void's storeys in outline, lens bodies, springs, and the storey cells
extruded in the browser from the solve (no kernel). A body is selected by a click, moved with its handle
(then pinned), sent up or down a storey, and inflated with a slider.

**Limits.** A free-cell block is cut to its convex hull. The storey search is greedy and can stop one move
short on a tightly tied schedule. Springs from a box option are available to `relax` but there is no control
for them on the canvas yet. The void is a stack of outlines; a general mesh is not accepted.

**Limits, stated up front.**
- A single path gives a double-loaded plan: every room lines it. A second row needs a branch, which the
  architect draws; the engine does not invent one.
- `reach` is met on about four seeds in ten on the club brief; the options stage chooses among those.
- `hex` walls are one module side long, so a 0.9 m straight shared wall is not certain (met on four seeds in
  six or more); `grid` trades area for boxy rooms.
- Doors are not placed as apertures on cells yet; `reach` proves a door-wide wall exists.
- Upper levels are not held inside lower ones (no overhang rule), and room heights are the level height.
- A should-wish between rooms on opposite sides of the path cannot be met and is reported as missed.
- The field route does not hand its emergent contacts to `beam`/`cpsat` yet; that bridge is the next step.

### 4.12 M49 — Volume from sets of cells (started 2026-12-30)

Small exact units are shared out among rooms and circulation; rooms belong to sets, which may overlap and are loose or whole;
`Topology.MaximalCells` is the kernel's witness. Design, measurements, gates and order: `docs/M49.md`.

| Part | What | Status |
|---|---|---|
| A | `field` mode removed, `spacetope/storeys.py` keeps what `volume` shared with it | **done 2026-12-30** |
| B | Units into rooms, circulation as a group, the ten checks | next |
| C | `groups` in the brief: departments as wings, each one maximal cell; unit types from published guidance (takes over M40's `zones` and M46's declaration) | **done 2026-12-30** for `volume`; 20 of 20 pass |
| D | An option from `rooms` opened in `volume` | after B |
| E | Rooms that are not orthogonal: diagonal units, turned grids per group, site-fitted units | after B |
| F, G, H | Editing; doors and windows on any wall; the contract | after D |

## 5. Decisions (with why)

| Date | Decision | Why |
|---|---|---|
| 2026-09-13 | Pin topologicpy 0.9.57 / topologic_core 8.0.0 | Installed locally, validated in earlier work with documented gotchas; 0.9.68 is signature-compatible, bump later through the smoke suite. |
| 2026-09-13 | Integer-millimetre grid inside solvers | Kernel tolerance 1e-4 is a coincidence epsilon, not healing; mm integers → metres with 6 decimals are exact. |
| 2026-09-13 | Wall nodes = six per space, including floor and ceiling | Vertical movement becomes the same mechanism as horizontal (`ceiling — floor` contact); levels emerge rather than being modelled. |
| 2026-09-13 | Every cell is a box at first; L-corridors = chained boxes | Sloped/L cells break face sharing rules and the LP; boxes keep the relational encoding clean. Revisit after M4. |
| 2026-09-13 | Beam search first, CP-SAT second | Beam search is native to the wall-node metaphor and gives options in seconds; CP-SAT gives exactness and hard constraints; both share `realise/verify`. |
| 2026-09-13 | Selector-sidecar persistence (BREP + JSON), not topologic JSON | Topologic JSON round-trip drops sub-topology dictionaries (verified 0.9.57 and 0.9.68). |
| 2026-09-13 | Plotly first, web canvas in M5 | Do not pay the frontend cost before the generators produce something worth looking at. |
| 2026-09-13 | Tolerance = per-side ±10 % by default | Simplest to encode as integer bounds; area drift is reported as a metric; can be made area-preserving per space later. |
| 2026-09-13 | Beam heuristic weights `w_dead=0.25`, `w_dev=100` (sweep in M2) | With `w_dead=2` the corridor stretched to 20 m and mean deviation was 0.105; the sweep gave 0.007 with adjacency 1.0. |
| 2026-09-13 | Re-dimensioning objective = fractional deviation (same metric as `score.deviation`) + small perimeter term | An absolute-mm objective raised deviation from 0.072 to 0.105 by stretching rooms to shorten the corridor. |
| 2026-09-13 | Level height = `brief.level_height` or tallest space; every space on a level takes that height (M3) | Keeps floor/ceiling planes coincident across the level so stacked cells share faces; the h deviation is recorded per cell. Open question 6 resolved for now. |
| 2026-09-13 | Cores first: level 0 assembled by the beam, cores copied to every level at the same footprint, upper levels assembled around them with a stacking bonus | Vertical contacts are exact by construction; 8/8 verified options with stacking 0.81–0.87 on the two-level fixture. |
| 2026-09-13 | Walkable access graph excludes room-over-room floor contacts | A shared floor is not a door; vertical connectivity is measured only through stair/lift stacks. |
| 2026-09-13 | `score.deviation` is rotation-invariant | A 4×3 room laid 3×4 is exact; the first CP-SAT runs reported 0.33 deviation purely from rotations. |
| 2026-09-13 | Beam scoring is incremental (aggregates carried in `State`), relation keys are incremental, offsets only align with co-planar neighbours, rooms attach to required partners first and never cap a corridor's ends | office_30 went from 152 s to 2.2 s per seed with adjacency 0.52 → 1.0; the deviation penalty is summed per space (a mean let one 44 m corridor hide behind 29 exact rooms). |
| 2026-09-13 | CP-SAT is warm-started with the best beam placement (`AddHint`) | Survey G6/C11: heuristic → CP-SAT warm start finds feasible instantly and lets the budget go to optimisation; K options come from blocking clauses on the required-touch literals. |
| 2026-09-13 | CP-SAT does not choose levels; it takes `levels.assign_levels` | Layered discipline (survey D5): floor assignment is a small separate decision; the model stays 2D-per-level with stacked core equalities. |
| 2026-09-13 | Viewer GLBs are built from the placement boxes, not by re-triangulating topologic cells | GLB export took 6.5 s of a 14.3 s job on the two-level fixture. `verify` already proves each built cell equals its box, and a gate test checks bounds and volume against the topologic path cell by cell. |
| 2026-09-13 | The wall-node graph payload is computed lazily when an option is opened, then cached | It cost 1.8 s for 8 options up front, but the browser only opens one option at a time. |
| 2026-09-13 | The xyflow canvas re-fits after nodes are measured (`useNodesInitialized`) and allows zoom down to 0.05 | Nodes arrive after mount, and xyflow's default minimum zoom of 0.5 cannot fit a two-level graph; 23 nodes rendered under the brief panel. The browser test now asserts every node is inside the canvas. |
| 2026-09-13 | M6 Model A is a linear move scorer trained in numpy by pairwise ranking, not a graph neural network | The disk is 99% full (6.9 GB free) and PyTorch installs at about 524 MB. A GNN stays open pending that decision. The gate compares the learned scorer at beam width 8 with the hand-weighted beam at 16 on 20 held-out briefs. |
| 2026-09-13 | M6 Model B (relation-set generator) is not implemented; its gate test is a strict expected failure | Recorded rather than silently skipped, per the gate rules. |
| 2026-09-13 | Model A trained on 40 single-level synthetic briefs with a width-48 teacher: 520 step groups, 29,997 pairs, loss 0.693 → 0.510, pairwise accuracy 0.717, 92 s | Learned weights favour less dead space (−1.07), shorter perimeter (−0.57), low deviation (−0.50) and using corridor length (−0.24). Three weights are zero, each checked against the saved feature statistics. Stacking and blocked-partners were constant at zero in training (std 1e-9): stacking is undefined on one level, and blocked-partners never fired, a feature-design gap. Progress varies across steps (std 0.23) but is identical within a step's pool, so pairwise ranking cannot learn it. Consequence: the student ignores stacking on multi-level briefs; retraining on multi-level briefs is the fix if the gate shows it matters. |
| 2026-09-13 | M6 gate, linear scorer v1 (single-level training) at width 8 vs hand-weighted beam at 16, 20 held-out briefs: **failed** | Every brief still verified 8 options, but the learned beam was slower (1.55 s vs 1.27 s mean generation) and worse: distinct 7.5 vs 8.0, adjacency 0.966 vs 0.999, deviation 0.0075 vs 0.0049. Results in `bench/history/2026-09-13_m6_heldout.json`; weights kept as `spacetope/learn/weights_v1_single_level.json`. Next: retrain on single- and multi-level briefs and compare with a graph network (PyTorch Geometric, installed with the user's approval). |
| 2026-09-13 | Why the learned beam was slower: the learned scorer ran on every extended candidate before duplicates were merged | On a 30-space brief at width 8 both runs generated the same work (3,337 vs 3,437 moves; 1,194 vs 1,326 full re-evaluations), but the scorer ran 3,437 times at 0.75 ms each, about 2.6 s of the 2.8 s gap. A first profile wrongly put features at 9% because it timed only the 522 post-merge candidates. Fix: learned scores (linear and GNN) are applied after merging, through one code path. |
| 2026-09-13 | Joint retraining on 30 single-level + 20 multi-level briefs (teacher width 32): linear v2 and GNN | Linear v2: 54,409 pairs, pairwise accuracy 0.734; stacking now weighted +0.58 and blocked-partners −0.05 (both were zero in v1). GNN (2 relational GraphConv layers, 48 hidden, linear skip): 1,026 step groups, validation pairwise accuracy 0.921 on 153 held-out step groups, 24 s for 12 epochs on CPU. |
| 2026-09-13 | Re-timing after the fix, two held-out briefs (8 options each, all distinct) | 30 spaces, 1 level: hand w16 3.83 s, hand w8 1.98 s, linear v2 w8 2.67 s, GNN w8 3.47 s; deviation 0.0204 / 0.0203 / 0.0211 / 0.0206; adjacency 1.0 for all. 25 spaces, 3 levels: hand w16 1.87 s, hand w8 1.06 s, linear v2 w8 1.46 s (adjacency 0.929), GNN w8 2.07 s (adjacency 1.0, deviation 0.0013 vs 0). The hand-weighted beam at width 8 already matches width 16 at half the time, so the gate's learned-w8-vs-hand-w16 comparison can credit learning with a gain that comes from the narrower beam. Hand w8 is now reported (not asserted) beside the gate so the learning contribution is visible. |
| 2026-09-13 | Beam scorer and trace hooks (learned scores applied after merging duplicates) are regression-free for the hand-weighted path | M2–M4 gates rerun after the change: 36 passed in 409 s. |
| 2026-09-13 | **M6 gate outcome (three-way, 20 held-out briefs): failed for both learned scorers; allowed to fail** | Means — generation s / distinct / adjacency / deviation. Hand w16: 1.26 / 8.00 / 0.999 / 0.0049. Hand w8 (reported baseline): 0.67 / 8.00 / 0.997 / 0.0073. Linear v2 w8: 0.94 / 7.65 / 0.959 / 0.0078. GNN w8: 1.41 / 7.95 / 0.971 / 0.0070, with one unverified option (7.95 verified). Linear adjacency fell below hand w16 on 12 briefs, GNN on 8, hand w8 on 1. Conclusion: at this data scale (50 teacher briefs) learning adds nothing beyond narrowing the beam, and the GNN costs more than it saves. Results: `bench/history/2026-09-13_m6_heldout_3way.json`. Not pursued further without a decision: more teacher data, a teacher labelled by final verified scores instead of the heuristic, or scoring only the top candidates by hand score. |
| 2026-09-13 | The one unverified GNN option (brief synth_90018, 10 spaces) did not reproduce | A fresh GNN run on that brief verified 8 of 8. The gate log also showed topologicpy "core translate/scale operation failed" messages, which spacetope code never calls directly. Investigated and unresolved: the GNN beam is deterministic (6 repeat runs identical, with 5 threads and with 1), and 40 repeated realise-and-verify runs of that brief's placements in a fresh process gave no failures and no kernel messages. The failure appeared only late in a long gate process that had built hundreds of complexes, so an intermittent kernel failure remains possible. `verify` caught it, so no unverified option was offered. |
| 2026-09-13 | M7 started. Door rules and placeholder sizes (room 0.9 m, stair 1.0 m, lift 1.1 m, 2.1 m high, 0.1 m jambs) confirmed by the user ("continue with the doors as such") | M7 plan D8, D9. |
| 2026-09-13 | M7 open decisions D3, D5, D6 proceed on the plan's recommendations as stated assumptions: legacy per-floor stair briefs are rejected with a message; treemap refuses multi-level briefs; required contacts stay a score | The user asked to continue without choosing; each is reversible. The old `two_levels_stair` fixture stays until the generators handle shafts, so M3–M5 gates stay green meanwhile. |
| 2026-09-13 | M7 decisions D3, D5, D6 confirmed by the user ("ok continue") | Legacy per-floor stair briefs are rejected; treemap refuses multi-level briefs; required contacts stay a score, listed as unmet on option cards. |
| 2026-09-13 | M7.7 migration: `two_levels_stair` is now the compact circulation fixture (8 rooms → 12 spaces after expansion, 12 doors); the API and pipeline validate every brief, not only circulation briefs | The old per-floor version lives on only as an inline example in the legacy-rule test. M3, M4 and M5 gates now assert shafts (z 0, 6 m tall) and door-graph level separation instead of stacked members. |
| 2026-09-13 | Synthetic briefs (`spacetope/synth.py`) use the compact circulation form and return expanded briefs | Held-out set unchanged in seeds (20 briefs, 10–30 spaces, 1–3 levels, 0–2 shafts); the M6 weights were trained on the old form and must be retrained before the M6 gate is rerun. |
| 2026-09-13 | Browser tests run on one Playwright worker; the 15 s first-option limit is unchanged | The first real run missed it (18.0 s) with two test files generating in parallel on one backend. Measured alone, a stair-fixture job takes 7.1–7.3 s (generation 0.34 s). Doors add about 2 s across 8 options: realise 4.90 → 5.32 s, door check 1.54 s, full verify 6.60 s. The circulation test now expects the browser's 422 console message from its deliberate validation failure. |
| 2026-09-13 | Doors are drawn as openings, not slabs (user-reported) | The model was always right: each door is a topologicpy Aperture, a 0.9 × 2.1 m face on the shared wall (12 apertures on 12 of 26 internal walls, no thickness). The GLB export invented a 50 mm box per door, so the viewer showed door leaves. Cell meshes are now built face by face with the door rectangles cut out (exact rectangle arithmetic, no kernel calls), the door node is the aperture face itself, and the viewer draws it double-sided. The gate now asserts each cell's mesh area equals its box surface minus its openings. Building face by face first broke the M5 equivalence check (24 unmerged vertices per box, so trimesh saw no closed shell); the builder now merges shared corners, so a doorless box is watertight and matches the topologic cell's bounds and volume, while a cell with a doorway stays open. |
| 2026-09-13 | M6 re-evaluation after M7 (retrained on compact briefs): gate **failed again**, and every generator got worse on the new synthetic briefs | Retraining: linear v3 pairwise accuracy 0.751 (was 0.734), stacking weight 0.68; GNN validation pairwise accuracy 0.933 (was 0.921); 171 s. Held-out means (verified / adjacency / deviation): hand w16 6.00 / 0.850 / 0.157; hand w8 6.25 / 0.899 / 0.110; linear w8 6.80 / 0.819 / 0.155; GNN w8 1.80 / 0.246 / 0.751. Briefs with no verified option: 3 / 2 / 3 / 15. Before M7 all four were 8/8 at adjacency ~1.0, so shafts, doors and the wider door-overlap rule (door width + 2 jambs, replacing a flat 900 mm) made these briefs materially harder; the GNN collapsed. Results: `bench/history/2026-09-13_m6_heldout_3way_post_m7.json`; pre-M7 copy alongside; weights backed up as `weights_v2_pre_m7.json` / `gnn_v1_pre_m7.pt`. The `blocked` feature is still constant in training (weight 0.0) — a feature-design gap. |
| 2026-09-13 | Root cause of the M7 quality drop: the beam guaranteed the door-width overlap only for the pair it attached, so a pair that needs a door could merely graze | Diagnosis: synth_90014's stair shared 0.5 m of wall with corridors 1 and 2 (a stair door needs 1.2 m) because the corridor attached to the lift and grazed the stair; synth_90002's kitchen_1 shared 1.0 m and needed 1.1 m, so it got no door and could not reach a stair. Fix: `doors.touch_ok` — wherever a door pair touches, the shared wall must fit the door; enforced for every touch in `beam.moves`, with a relaxed last resort if a step would otherwise have no moves, and room-door planning now prefers a door-capable wall over a too-short required contact. Effect on the 20 held-out briefs (hand-tuned beam, seed 0): mean verified options 6.00 → 7.05 of 8, adjacency 0.850 → 0.999, deviation 0.157 → 0.0099, and no brief is left without a verified option (was 3). Gates after the fix: fast 71, M2+M3 11, M7.2–M7.4 19, M4+M5 10; mocked browser tests pass. Remaining gap: three briefs return fewer than 8 distinct options (synth_90012 2/8, synth_90017 6/8, synth_90019 2/8) — the stricter door rule prunes moves, so diversity, not validity, suffers. |
| 2026-09-13 | spacetope is licensed **Apache-2.0** (was GPL-3), with `NOTICE`, `CONTRIBUTING.md` (DCO + CLA) and `CONTRIBUTORS.md`; six viewer files first adapted from an earlier canvas were replaced with clean-room implementations | Goal: publish as a research prototype and still reuse the code in a commercial product. Apache-2.0 keeps that open, the CLA preserves the right to relicense outside contributions, and the rewrite means no borrowed text is published. topologicpy is LGPL-3.0-or-later from 0.9.68 (PyPI), while the pinned 0.9.57 declares AGPL v3 — bumping the pin is now a licence improvement as well. Copyright: the owner states the work was done on personal time with personal resources (own machine and tools), so the copyright is held personally and relicensing stays available. Not legal advice; the CLA wording and the AGPL/LGPL question deserve a lawyer. |
| 2026-09-13 | The six adapted viewer files are gone: clean-room `components/Viewer3D/` (ComplexScene, Viewer3D, ViewerBar, colours) and `stores/viewerStore.js` | Written from the required behaviour, with their own structure and names; importers and the browser test's viewer test id updated; no reference to their origin remains in `frontend/src` or `e2e/tests`. Shared approach remains (a 3D layer that takes the mouse only while orbiting, and `cell_{i}` GLB node naming), which is method, not text. Mocked browser tests pass against the rewrite. |
| 2026-09-13 | M8 started: floor-count search (`spacetope/floors.py`, CLI `spacetope floors`, gate `tests/gates/test_m8.py`) | Three stages as planned: arithmetic bounds, a generation-only sweep per candidate count, then build and verify the best few. A floor-count variant of the brief drops room level wishes and shaft spans, and **remaps** room↔corridor contacts onto a corridor that exists at that count, keeping rooms that must touch each other on one floor — dropping those contacts instead left rooms with no corridor to open onto (three rooms without a door at 2 floors). |
| 2026-09-13 | Plate area alone is an optimistic bound: corridor wall (frontage) binds first | Measured on the three-level fixture at 9 m height: 12×10 m — area says 2 floors fit (96 m² of 96 usable), but the beam found **no** layout at 2 floors and 2/2 verified at 3; 14×12 m — 2 floors produced layouts whose wc_0 and wc_2 reached no corridor; 16×14 m — both counts verified. So `bounds` now also estimates frontage (each room's shorter side, plus shafts, against both sides of the longest corridor that fits the envelope) and flags tight counts in its reason rather than pretending to be exact. The search reports a reason per candidate that yields nothing, and the gate requires at least one verified candidate plus a stated reason for the rest. |
| 2026-09-13 | The floor-count bound's utilisation factor is calibrated against measurement: **0.65**, was a guessed 0.8 | Measured the smallest floor count that actually verifies, three-level fixture, four envelopes at 9 m: 12×10 m → 3 floors (nothing at 1 or 2); 14×12 m → 3; 16×14 m → 2; 22×16 m → 1. Implied utilisation 0.43–0.64, so 0.65 is the largest value that never rules out a count that demonstrably builds. With it the bound matches reality at 12×10 (3), 16×14 (2) and 22×16 (1), and is optimistic by one floor at 14×12, where the search reports the reason. The frontage estimate is reported but no longer moves the bound: a first attempt at flagging "tight" counts failed to predict these failures. |
| 2026-09-13 | **M8 gate green: 10 passed** (floor-count search) | `spacetope/floors.py` + CLI `spacetope floors` + `tests/gates/test_m8.py`: arithmetic bounds (area, calibrated utilisation, reported frontage), a generation-only sweep per candidate count, then build-and-verify of the best few. Covered: both infeasibility messages, the calibrated minimum at 12×10 m (3 floors), contact remapping that keeps linked rooms on one floor, a stated reason when a count builds nothing (14×12 m at 2 floors), and every candidate verified in a roomy envelope (22×16 m at 1 and 2 floors). |
| 2026-09-13 | M6 gate after the door fix and retraining: **errored at fixture setup (TypeError)**, no numbers produced | The chain command filtered pytest output to summary lines, so the traceback was lost — gate runs keep full output from now on. Reproduction of the fixture in progress: the linear scorer verified 8/8 on each of the first 14 held-out briefs without error. |
| 2026-09-13 | Why the GNN scorer collapses: it ignores required contacts on upper levels | Reproduction with the retrained models: linear scorer 8/8 verified on all 20 held-out briefs (the hand beam at width 16 managed a mean of 7.05); GNN 0/8 on every multi-level brief but 8/8 on a single-level one. On synth_90000 (24 spaces, 2 levels) every GNN option fails the door check: the lift shares 0 m of wall with corridor_1, and office_2 and quiet_1 touch no corridor on level 0 — the required shaft–corridor contacts and room-to-corridor access carry little weight in its ranking, so the beam's relaxed last resort produces unverifiable layouts. M6 has now used four training rounds (v1, v2 + GNN, v3 post-M7, v4 post-fix) against the plan's limit of three: no further GNN training without a decision. The linear scorer is worth one proper gate run with full output kept. |
| 2026-09-13 | The M6 gate's TypeError is an intermittent kernel failure, not scorer code: both scorers reran over all 20 briefs without an exception, while the log carried topologicpy's own "core translate failed / not a valid topology, returning None" messages | `Cell.Box` can silently return None or a box left at the origin in a long process (`docs/TOPOLOGICPY_NOTES.md` §12); that also explains the one never-reproduced unverified option. Mitigation: `realise.make_cell` verifies the centroid, retries twice, and raises a named `RealiseError`, tested by simulating a kernel that returns None every other call (built through retries) and always (named error, no crash). |
| 2026-09-13 | Independent code review (high effort, whole tree): 22 confirmed findings, ten kept as most severe — a path traversal in `/api/select`, envelope keys assumed present, shaft height rounding in metres vs mm, corridors found only by the generated name, re-dimensioning undoing door widths, a two-of-four-term overlap literal in CP-SAT, an unlocked job-dict iteration, a rounding-tie sliver check, float floor division in the floor bound, and `spacetope realise` skipping `prepare()` | Fixes applied in severity order, each with a regression test (13 new tests); every gate the fixes touch rerun with full logs: fast 75, solver regressions 2, M8 12, M2+M3 11, M7.2–M7.4 20, M4+M5 12 — 132 passed. Left open by decision: CP-SAT's multi-worker portfolio is not seed-deterministic (speed kept over determinism); one low-severity diagnosis-wording item. |
| 2026-09-13 | **M6 gate, final run of the day (after the kernel guard): no crash, both learned scorers failed on quality — allowed** | Means over 20 held-out briefs (verified / adjacency / deviation / s): hand w16 7.05 / 0.999 / 0.0099 / 1.81; hand w8 7.05 / 0.948 / 0.059 / 0.92; linear w8 7.20 / 0.875 / 0.104 / 1.27; GNN w8 2.00 / 0.250 / 0.751 / 1.99. Linear verifies slightly more but loses on adjacency and deviation; the GNN collapses on multi-level briefs. This run predates the review fixes (the re-dimensioning defect explains linear's two empty briefs). Full log `out/logs/m6_gate.log`; results `bench/history/2026-09-13_m6_heldout_3way_post_doorfix.json`. M6 is closed for today: four training rounds used, no further training without a decision. |
| 2026-09-13 | Browser gate after the viewer rewrite and the door openings: real backend 2 passed (23.4 s, 17.5 s), recordings refreshed with the opening geometry; mocked replay 2 passed | Single Playwright worker. |
| 2026-09-14 | Six pre-populated briefs added to `fixtures/` (`house_ground`, `clinic`, `gallery_rich`, `school_wing`, `apartments_four_levels`, `hotel_floor`) with a fast test that every fixture validates and every room has a corridor contact; stretch-goal design written | Bench on seed 0 (beam k=8; CP-SAT k=4, 90 s cap), verified/options, t_gen: house_ground beam 8/8 0.2 s, cpsat 4/4 0.7 s; clinic beam 8/8 0.3 s, cpsat 4/4 89 s; gallery_rich beam 8/8 0.3 s (dev 0.019), cpsat 4/4 59 s; school_wing beam 8/8 0.9 s (stacking 0.83), cpsat 4/4 4.5 s (stacking 0.90); apartments_four_levels beam 8/8 1.4 s (stacking 0.91), cpsat 4/4 0.8 s (stacking 1.0); hotel_floor beam 8/8 0.6 s, cpsat 4/4 65 s. Adjacency 1.0 and daylight 1.0 everywhere. Two envelopes were widened after the first run because the beam returned nothing verified where CP-SAT did: gallery_rich at 22×18 (beam 0/8, cpsat 4/4: the a–c–d–b chain needs one 22 m row) and school_wing at 30×16 (beam 0 options, cpsat 4/4 with stacking 0.62); hotel_floor at 36×16 left two rooms without corridor frontage (beam 0/8). The beam wastes frontage at alignment offsets on tight envelopes; the exact engine does not. That is the case for the dual enumerator and for the gap-closing pass in the design note. |
| 2026-09-14 | Two large briefs added to find the generators' size limit: `small_hospital` (51 spaces, 2 levels, 23 rooms per level) and `school_three_levels` (64 spaces, 3 levels, 18–21 rooms per level) | Seed 0. Beam: 0 of 8 verified on both, also with envelopes widened to 70×30 and 76×26; two failure kinds: the last small rooms find no corridor frontage, and rooms with both a corridor contact and a room door (emergency_reception, imaging_control, pharmacy_store, practice_room) get placed off the corridor. CP-SAT with a 300 s budget: school 4/4 in 245 s (stacking 0.49); hospital 0 options through the generator (beam warm start plus a 4-way split left 65 s per solve, first solve UNKNOWN) but FEASIBLE in 60 s with one solve and the whole budget; at 70×30 the generator gives 4/4 in 245 s. Both briefs use 88–92 % of a straight double-loaded corridor's frontage at nominal sizes. Consequences: the D.1 trigger in the stretch design is met at about 20 rooms per level; the CP-SAT time split should give the first solve the whole remaining budget instead of `remaining / (k − i)`; the UI's 60 s default cannot solve either brief. |
| 2026-09-14 | OBJ + JSON exporter of realised complexes (`spacetope/io/mesh.py`, CLI `export`) built from `Topology.Geometry` per cell, not from `Topology.MeshData` or `ExportToOBJ` | `MeshData(mode=1)` returned face indices up to 145 with 44 vertices; `MeshData(mode=0)` returned 10 cell lists for a 12-cell two-level complex; `ExportToOBJ` calls PyPI. Per-cell geometry merged on integer-mm vertex keys and vertex-set face keys reproduces `Topology.Faces` exactly (48 on the 9-cell complex, 71 on the 12-cell one) and one shared face per realised contact (26 = 26). Tests: `tests/test_export.py` (3 pass). Exploration of what comes next: `docs/2026-09-14_PERFORMANCE_GRAPH_LEARNING_EXPLORATION.md`. |
| 2026-09-19 | M7 confirmed concluded by rerunning its gates (`test_m7_brief` 17, `test_m7_levels` 7, `test_m7_doors` 7, `test_m7_generators` 3, `test_m7_cpsat` 6; mocked browser flow and circulation both pass). PLAN gains a plain-language §0 with mermaid diagrams and a rigorous generator comparison §2.1; an interactive explainer with today's real options is published as the "Spacetope Field Guide" page (private) | The user asked for lay explanations and explorative visuals grounded in real results. The artifact draws the 8 beam and 4 CP-SAT options of `eight_rooms_corridor` and the 4 options of `two_levels_stair` (seed 0) as plans with shared walls, adjacency graph and doors, plus the verified-share chart from the 2026-09-14 measurements. Left as they were in the M7 plan: door sizes are placeholders (D9); the out-of-scope list (§8) stands. |
| 2026-09-20 | Stretch design note given the same treatment as PLAN (plain-language §0, decision table, lay boxes before B.4, B.5, D.2, mermaid diagrams) and the rectangular-dual pipeline (B.3–B.5) prototyped in `docs/experiments/2026-09-20_dual_proto.py`; interactive "Stretch Goals Explorer" published (private) | Prototype: wish graph → chords in one maintained embedding (through corridors kept on the outer walk) → void ring → N/E/S/W → RELs by CP-SAT with blocking clauses → segment-based integer sizing → `spacetope.verify`. Distinct verified duals: three_rooms 8, eight_rooms_corridor 8 (912 labellings over 76 seeds, 10 sized), clinic 1, house_ground and gallery_rich 0 (room-to-room doors pin depths). Three rules the design lacked are recorded in B.9: through corridors, void ring with flank rooms on the wall, staircase choice per void pair. The M4 stretch gate line holds on the eight-room brief. Not scheduled; the prototype lives under docs/experiments, not in the package. |
| 2026-09-20 | topologicpy 0.9.71 diffed against the pinned 0.9.57 from source and candidate calls run on spacetope data; four adoption options written in `docs/2026-09-20_TOPOLOGICPY_OPPORTUNITIES.md`, facts in `docs/TOPOLOGICPY_NOTES.md` §13 | Same 48 modules; `Graph` unchanged; TGraph, ShapeGrammar, GA, PyG already in 0.9.57 and unused. Measured: `TGraph.ByTopology` 5× faster than `Graph.ByTopology` for the same realised graph; kernel access graph through apertures matches our door graph; `TGraph.Match` and PyG-ready CSV export work; 0.9.71's TPY format round-trips cell dictionaries and doors; new connectivity methods give an egress-redundancy measure; licence LGPL. Bugs found: `TGraph.Integration` fails in both versions; `TGraph.IsIsomorphic` ignores labels. Side finding by exact labelled isomorphism on the eight-room brief: beam 8 options = 3 topologies, CP-SAT 4 = 3, dual prototype 8 = 8; the signature counts swaps of identical rooms as distinct, so the scoreboard needs a `distinct_topologies` column. No pin change made. |
| 2026-09-20 | Replanned: stretch programme M9–M17 in §4.9; M9–M12 built on branch `m9-stretch` the same day | Gates after the last change: M9 9, M10 10, M11 4, M12 8, and every earlier gate rerun: fast 62, M1 12, M2 26, M3 6, M4 4, M5 8, M7 47, M8 12; mocked browser tests 2. Nothing committed. |
| 2026-09-20 | M9: `spacetope/tgraph.py` is the only importer of `topologicpy.TGraph`; door graph in `verify.check_doors` and the viewer's wall-node graph go through it with the `Graph` path as fallback; `distinct_topologies` added to `run_generator` and `bench.py`; `score.analysis` (busiest space, cut spaces, bridge doors, depth) reported on options, not ranked; `learn/dataset.export_pyg` | Adapter keeps the search layer free of topologicpy (gate test scans imports). Topology class = shared-wall graph with the side of every contact, isomorphic under the eight plan symmetries and swaps of identical spaces (exact, networkx). The first definition (plain graph isomorphism) was replaced during M12 because it ignores which wall a room attaches to: a three-room brief could never have more than two classes. On `eight_rooms_corridor` seed 0: beam 8 options = 3 classes, dual 8 = 8. |
| 2026-09-20 | M10: CP-SAT budget rule (when a solve's share ends UNKNOWN and no option exists yet, the rest of the budget goes to finding one, stopping at the first solution); redundant frontage cut per corridor side (Σ smallest widths ≤ corridor length + the two largest possible overhangs, since only the two outermost rooms can overhang); `spacetope/preverify.py` (pure); `generate(..., build="top", keep=K)`; `score.cheap_scores` | `small_hospital` now gets a verified option from the `cpsat` generator inside 300 s (was 0). Pre-verify never accepted a placement the full verifier rejected on six fixtures, and the box-only scores equal the kernel scores to 1e-4, so ranking before building is exact; on `eight_rooms_corridor` the top 3 are identical and geometry time at most half. The cut kept adjacency 1.0 on eight rooms, hotel and clinic within their budgets. `build="all"` stays the default so earlier gates are unchanged. |
| 2026-09-20 | M11: soft stacking in CP-SAT: one literal per (wall plane on level k, wall plane on level k−1) implying equality, one rewarded hit literal per plane, hinted from the beam; skipped when a level pair needs more than `stack_pairs_max` = 200 room pairs | Best CP-SAT stacking ≥ beam − 0.05 on `two_levels_stair`, `three_levels_core`, `apartments_four_levels`, every option verified with adjacency 1.0, `t_gen` < 72 s; M3, M4, M7, M8 gates unchanged. Large briefs skip the term by the pair cap and rely on the beam hint. |
| 2026-09-20 | M12: `solve/dual.py` from the prototype, generator `dual` (CLI, registry, UI picker; refuses multi-level and non-planar briefs with a message). **Gate line corrected:** the plan asked for ≥ 5 topology classes on `three_rooms`; that was ill-posed | Chord triangulation makes every pair of spaces on a face touch, so on a brief without a corridor the dual always adds the kitchen–bedroom wall and reaches 1 class where the beam reaches 3. The gate now asserts what the method promises (all options verified, one per class, ≥ 5 classes on `eight_rooms_corridor`, ≥ 1 on `clinic`, dual > beam on variety for the corridor brief) and a test pins the three-room limitation so a fix shows as a change. Fix on the M12 iterate list: a void vertex instead of a chord inside a face (rooms that need not touch), which is also the likely key to `house_ground` and `gallery_rich`. |
| 2026-09-20 | The mocked browser flow test now mocks `/api/health` | It fell through to the dev-server proxy and failed with two 500s whenever no backend was running; found when the user's servers were stopped mid-session. Both browser tests pass with no backend. |
| 2026-09-20 | M9 follow-ups: the API's option summary carries `topology_class` and `analysis`; option cards show a plan letter (same letter = same plan up to rotation, mirroring and swaps of identical rooms) and a walk line (busiest space, spaces everything passes through, doors end to end); `bench.py` skips a generator that refuses a brief instead of crashing and has a budget for `dual` | The class and the analysis were computed but invisible to the architect. Gate test added to `test_m9.py` (API: classes are integers and fewer than the options on the eight-room brief; busiest space is the corridor). Frontend builds; mocked browser tests pass. |
| 2026-09-20 | M13: `bench/z3check.py` (dev dependency `z3-solver`), gate `test_m13.py` | An encoding written from the model's definition, not from `cpsat.py`: integer boxes in bands with either orientation, pairwise separation, each required pair on exactly one side with min/max overlap ≥ need. Results: Z3 and CP-SAT (run to exhaustion, last status INFEASIBLE) enumerate **identical** sets of required-touch assignments: `three_rooms` 16 of 16, a four-room brief 64 of 64; the M4 gate's contradictory brief is UNSAT in Z3 and INFEASIBLE in CP-SAT; every `dual` and `beam` option on `three_rooms` realises an assignment inside the Z3 set. The M10–M12 changes to the CP-SAT model (frontage cut, stacking literals, budget rule) therefore did not remove or invent assignments on these briefs. |
| 2026-09-20 | M14: pin bumped to `topologicpy==0.9.71` (LGPL-3.0-or-later) as a verify-everything task; `io/tpy.py` (one-file TPY persistence); `score.vertical_routes` in the option analysis; smoke tests, notes §14 and rule 1 of the working rules updated in that order | The bump changed four smoke facts. On 0.9.71 a failed merge (any gap, or disjoint cells) returns an **empty CellComplex with 0 cells**, not `None`; a 0.05 mm gap no longer heals; `ByCells` keeps cell dictionaries by default; exact contacts and overlap slivers are unchanged. `realise` now treats a complex without cells as a failed build on any version. Gates on the new pin: smoke + exporter + M0 + M1 + M14 42; M2 26, M3 6, M4 4, M5 8, M7 47, M8 12, M9 10, M10 10, M11 4, M12 8, M13 4. TPY round trip keeps every cell dictionary and all doors on both multi-level fixtures. Vertical routes: one stair + one lift → 2 routes, 1 by stair; a two-stair variant → 3 and 2; `TGraph.DisjointPaths` agrees with networkx. Rollback record: `docs/experiments/2026-09-20_pip_freeze_before_m14.txt`. The BREP + sidecar path stays as the portable format. |
| 2026-09-20 | M15a: `beam.tight_corridors` (a corridor whose partners, narrow side on, need more than 75 % of its two sides starts at the length they need, and spaces attach to it narrow side on only) and `beam.pair_adjacent` (each chain of rooms that must touch is placed as one contiguous run walked from an end of the chain). `small_hospital` and `school_three_levels`: from 0 of 8 to 8 of 8 pre-verified on seeds 0 and 1, beam time 37 s → 4 s and 42 s → 16 s; gate: ≥ 4 fully verified options each, adjacency and vertical 1.0, under 60 s | Two dead ends recorded. (1) A score term for projected frontage shortfall (`frontage_shortfall`, weight 8 then 25): the beam either ignored it until the slack was spent, or preferred leaving a room off the corridor (−34) to attaching it long side on (−25 per wasted metre); kept for analysis, weight 0. (2) Moving only the later room of a pair next to the earlier one: a hub with two partners (prep room between two labs) was placed first and landed at the corridor's end with one free side; walking the chain from an end fixes it. Diagnosis that led here: both corridor sides were full (55 of 56 m) with almost every room, stair and lift long side on. Tight mode triggers on the hospital and the school only; eight rooms, hotel and the rest are unchanged, and every earlier gate is green. One M8 test changed envelope (14×12 → 20×8 m): its premise was that a two-floor candidate builds nothing, and the better beam now fits two floors at 14×12; at 20×8 the area bound still allows two floors but the depth does not, so the test keeps testing the explanation. |
| 2026-09-20 | Every gate green after M15a and M15b, on topologicpy 0.9.71: fast 63, M0 17, M1 12, M2 26, M3 6, M4 4, M5 8, M7 47, M8 12, M9 10, M10 10, M11 4, M12 8, M13 4, M14 5, M15 9 (M15a 4 + M15b 5) | The chained-corridor work changed the frontage demand every brief computes (rooms without an explicit corridor contact are now shared across a level's corridors), so every gate was rerun, not only the corridor ones. Run in the foreground one marker at a time: a batched background run was killed for low memory partway through M7, with M15, the fast suite, M2 and M3 already green. |
| 2026-09-20 | M15b: `circulation.corridor.segments: N` expands a level's spine into a chain `corridor_<k>_1..N` joined by openings the full corridor width. **Open question §6 answered by taking option (a)** — a contact to the spine name is dropped with a warning and access is judged by the door rule — as the user said to execute rather than choose | Delivered with `cpsat`: on `fixtures/school_l_corridor.yaml` (7 classrooms needing 68 m of frontage in a 32 m envelope, where one straight corridor offers at most 64 m) it verifies 2 of 2 with a true perpendicular corner, and on a two-level variant 2 of 2 with stair and lift doors on both levels, `vertical_routes` 2, stacking 1.0. New: `doors.corridor_opening_mm` (two segments of one level meet over the full corridor width — an opening, not a door), `door_graph(..., placement)` so an opening is walkable, a CP-SAT constraint that every shaft reaches a corridor on each level it serves (expansion can no longer name which segment), and in the beam a perpendicular end-on corner rule. Cost of option (a), measured: dropping the room–corridor contacts removed the beam's incentive to put rooms on a corridor (a required contact scores 30, door access 4), so it left rooms stranded rather than stretch a segment; door access now carries the weight of a required contact on chained spines only. Two dead ends: segments joined **side by side**, then **in line** — both walkable, neither adds frontage, which is the only reason to chain a corridor. Known limitation, not fixed: the beam is greedy about which way to turn the corner and verifies on one seed in four; `cpsat` finds the corner from feasibility alone. M15c (gap closing) is untouched. |
| 2026-09-20 | M15c closed without writing the gap-closing pass: **the gaps it would close do not exist**. Measured with `bench/dead_space.py`, which separates empty ground enclosed by spaces (a room could slide into it) from the plan's outline (it could not) | On seven fixtures and all three generators: **enclosed holes 0.0 m² everywhere**, and gaps between neighbours along a corridor side 0 m everywhere except 1.9 m in the whole three-level school. The empty ground is entirely outline: 14.6 m² of 123 on `eight_rooms_corridor`, 456 of 954 on `small_hospital` level 0. The cause is that the beam already pays 0.25 per m² of uncovered bounding box (`w_dead`, swept in M2) and offers each neighbour's edges as alignment offsets, so rooms snap together as they are placed. A pass was written and measured first: it moved nothing on any layout from any generator, and an earlier version that also pulled boxes away from the origin made dead space *worse* (eight rooms 14.6 → 24.3 m²) because that widens the bounding box. It was deleted rather than shipped as a no-op (YAGNI). `tests/gates/test_m15c.py` keeps the property, with a control that opens a 2 m gap and checks the measurement notices (10 m² of holes), so the gate cannot pass blind. What the numbers do say: up to a third of a large brief's bounding box is outline, i.e. rows of unequal depth and ragged ends. That is a different problem from gap closing — it is the same question the dual enumerator's void ring answers — and it is now §6.000. |
| 2026-09-21 | Outline question (§6.000) answered by the architect: rows of unequal depth and ragged ends are not a defect and may be an architectural feature | So `score.compactness` keeps measuring the built surface, nothing squares a row off, and no metric penalises the outline. Only enclosed empty ground is watched, by the M15c gate. |
| 2026-09-21 | **M16 gate failed on both lines** and the milestone stops there (§4.0 iteration rule), as M6 did. Delivered and tested: the sequence-pair encoding, an O(n log n) packer (max-Fenwick over the second ordering, Tang & Wong), the reader that turns any layout into orderings, and an annealer. Not delivered: a usable generator, so `seqpair` is **not registered** in `solve/registry.py` | Numbers. Line 1, a 60-room synthetic level: beam 8 of 8 legal in 5.4 s, annealer **0 in 63 s**. Line 2, `eight_rooms_corridor` warm-started: the beam makes every required contact on every seed and reaches deviation 0.000; the annealer reaches full adjacency only on seed 1 (0.667 and 0.778 on seeds 0 and 2) and its best deviation is 0.019. It does solve `three_rooms` and gives legal options on `eight_rooms_corridor`; it returns nothing on `clinic`, `house_ground` or `hotel_floor`. **Cause, measured not guessed:** packing pulls every space toward the origin, so a room keeps the corridor it must touch only when the corridor is what stops it. Repacking a working beam layout moves 0 of 9 spaces on `eight_rooms_corridor`, 1 of 15 on `hotel_floor`, 3 of 11 on `clinic`, 6 of 7 on `house_ground` — and every space that moves loses a contact. Sequence pair is an area-packing encoding; spacetope's briefs hang most rooms off one long thin space, which is the case it handles worst. **Three dead ends, all measured:** choosing the tighter gap when a pair is apart on both axes reads a layout back more exactly but makes the relations unorderable (cycles on four of six fixtures) — only forced relations are used now; a `snap` repair that slid a room along its wall fixed no brief, tripled the run time and pushed deviation from 0.000 to 0.015, because a packed layout has no room to slide into (kept in the module, unused, documented); counting a missing contact as a flat penalty gave the annealer a cliff with no slope, replaced by the distance a pair is short of sharing its wall, which got the clinic to within 2.2 m but no further. **Context for the decision:** M15a removed the need that justified M16 — the beam now verifies `small_hospital` (51 spaces) and `school_three_levels` (64) in 4 s and 16 s. The scope is the architect's to re-decide: reopen with a different decoder (the M12 dual's wall-segment sizer, which does not compact toward an origin), or drop §D and keep the beam and the exact engine for large levels. |
| 2026-09-21 | M15b gate line loosened from "two independent ways down" to "at least one", after it failed on a rerun | Not flakiness to paper over but a property of chained spines: the stair and the lift can land on different segments, and a route between levels then passes through the opening the two segments share, so the paths are no longer vertex-disjoint. Two shafts stop guaranteeing two independent routes once the spine is chained. CP-SAT is not seed-deterministic (recorded 2026-09-13), so which case a run lands in varies. `score.vertical_routes` still reports the number, so an architect who needs two can see when they have one. |
| 2026-09-27 | Licence review against the installed distributions, and `NOTICE` corrected: it still said the pin was 0.9.57 under AGPL, a week after M14 bumped it to 0.9.71 | **No Apache-2.0 / LGPL conflict.** topologicpy 0.9.71 declares LGPL-3.0-or-later and ships the LGPL and GPL texts; spacetope imports it, vendors none of it (checked) and modifies nothing, so importing is the case the LGPL is written to permit and Apache-2.0 holds. **The unsettled obligation is `topologic_core`**: no licence in its package metadata at all, AGPL-3.0 upstream, and an in-process C extension, so the strongest form of linking under the strongest copyleft here — and §13 of the AGPL reaches users of a network service, which the FastAPI backend could become. Decision: a **Rust core owned by this project** is in development to replace that kernel, so the exposure is temporary by plan rather than by argument. A second route exists meanwhile: 0.9.71 makes the kernel pluggable and prefers a PythonOCC backend, falling back to `topologic_core` only because `pythonocc-core` (LGPL-3.0) is not installed; untested, and it would need the same verify-everything treatment as a version bump. Until one lands, do not distribute a build carrying the binary. Not legal advice. |
| 2026-10-03 | Finished the dual enumerator's blind spot (§6.0). **The planned fix was wrong and is reverted; the generator now explains its failures instead** | The theory was that triangulating by chords invents contacts that over-constrain sparse briefs. Built it: fill an inner face with a void cell rather than a chord. It **never fired once** — not on any fixture, nor on a deliberately sparse chain or star — because the outer-walk chording leaves every inner face a triangle before that branch runs. Reverted (the M15c precedent). What actually blocks `house_ground` and `gallery_rich` is arithmetic: a rectangular dual is a perfect tiling, so every room's size is fixed by the walls it shares, and these rooms cannot tile within ±10 %. Measured by widening the bands uniformly: house_ground needs about ±50 %, gallery_rich about ±30 %; at ±35 % and below neither sizes at all. So `dual` now raises `WillNotTile` with that number, what it means, and which engines can do the brief instead, in about 2 s. Two gate tests keep it honest: the message must name a tolerance of at least 20 %, and following its advice (house_ground at ±50 %) must really produce verified plans — it gives 2. **A bug found on the way:** `insert_vertex` was never ported into `solve/dual.py`, and the seed loop's blanket `except Exception` swallowed the `NameError` as "this drawing did not work", so the change appeared to run and do nothing. The except is now narrowed to the geometric failures, and a programming error surfaces. |
| 2026-10-04 | M17 built and gated: brief programmes (`spacetope/programme.py`, four families in `programmes/`, `spacetope programme`, `docs/PROGRAMMES.md`) and the L0 dataset rows | Gate met on all three lines, but only after a measurement caught the first version drawing briefs **nothing could build**: 7 %, 10 %, 23 % and 0 % of draws were buildable by the beam. Two causes, both found by looking rather than guessing. (1) **The programmes never said a room opens off its corridor.** Every hand-written fixture states that contact; mine stated none, leaving the search with almost no reason to put a room on a corridor — the same weakness M15b measured, where a required contact scores 30 and door access 4. Every room is now given a contact with its level's corridor, which also forces every room to be assigned a concrete level when it is drawn rather than leaving it to the brief. (2) **The envelope was sized from room area alone**, ignoring the corridor and shafts expansion adds; on housing those are a fifth of a floor, so the envelope came out far too small. After both fixes: clinic 20/20, office 20/20, housing 18/20, secondary_school 17/20. Throughput followed, since a brief that builds nothing yields no rows: 5,573 rows/hour over the four programmes together (clinic 34,276, office 11,250, housing 5,353, secondary_school 2,198 — the largest family alone is below the 5,000 line). The frontage reading was useless as first measured, because the corridor length is derived from the same demand; squeezing the envelope shows it does predict, 53 % of loose briefs building against 4 % of tight ones, and the gate tests that rather than the bare number. A sample of every dataset run is re-realised through the kernel by `check_row`, so the rows cannot drift from what the engine actually builds. |
| 2026-10-16 | spacetope relicensed from Apache-2.0 to **dual licensing: AGPL-3.0-or-later or a commercial licence** from **Adventurous Systems** (`LICENSE`, `NOTICE`, `COMMERCIAL.md`, `README.md`, `CONTRIBUTING.md`, `pyproject.toml`); versions up to `c419c33` stay Apache-2.0 for whoever has them | Goal: anyone who builds on spacetope and ships or hosts it must share their code, while Adventurous Systems keeps using it in AFlow and can license it to others without copyleft. Possible because Adventurous Systems is the copyright holder and the CLA grants relicensing of contributions, including proprietary terms; the copyright holder is not bound by the public licence. (The 2026-09-13 row records the copyright as held personally; the author assigned it to Adventurous Systems in writing on 2026-10-16. The work is done on the author's own time, on a computer and with resources Adventurous Systems pays for, and the author checked their university's IP policy before assigning.) Side effect: the AGPL release and the AGPL `topologic_core` are now consistent, so the public build may carry the binary. What it does not solve: a commercial licence cannot cover `topologic_core`, so a closed build (AFlow included) still needs the Rust core or the pythonocc backend first. `-or-later` chosen as the common form. Open for a lawyer: the commercial licence text, and whether the CLA's relicensing clause is enough for proprietary licensing. Not legal advice. |
| 2026-11-15 | M19 built and gated: affinities parse, expand and are measured; generators untouched. `spacetope/affinity.py` (`expand`, `validate`, `measure`, pure, no kernel), `tags`/`affinities` on `Space` and `Brief`, the report on `Option.analysis["affinity"]`, the option card, `spacetope affinity`. **Four departures from the 2026-10-24 sketch, each forced by the code:** (1) `affinity` is reported, not added to `METRICS`; (2) group rules are any-of, not fixed pairs; (3) `daylight` keeps its meaning until M20; (4) the wet baseline is the school and the hospital, the apartments get flat-over-flat stacking, and "the office" is `two_levels_stair` and `three_levels_core` | (1) `rank`, `evaluate_top`, the scoreboard columns and two gates index every metric, and a ranked score would move earlier gates; reporting it changes none of them (M3, M7, M8, M11, M15 rerun green on the edited fixtures: 6, 47, 12, 4, 17; M1, M10, M17: 12, 10, 14; fast suite 98). (2) Levels are assigned by the generator, so "wet over wet" cannot be listed as pairs when the brief is expanded; each tagged room is met when any other member satisfies it. (3) `daylight` carries rank weight 2. (4) `apartments_four_levels` has only whole flats and `office_30` has no exterior wishes. The beam returns identical placements with the new keys stripped (gate line 4). `wishes.exterior`, written since M17 and read by nothing, is now read as `exterior`/`should`, so 12 of 14 fixtures carry a report. Built without M18a: every key is additive. |
| 2026-11-15 | **M19 baseline** (beam, seeds 0–2, verified options): `school_three_levels` 0.795 (0.822, 0.805, 0.759), `small_hospital` 0.724 (0.743, 0.728, 0.699), `apartments_four_levels` 0.979; every exterior-only fixture 1.000; the school's 72 hard quiet/noisy `apart` items met in every verified option. **Proposed M20 margin, the architect's to fix:** mean soft affinity ≥ baseline + 0.10 on the school and the hospital (≥ 0.90 and ≥ 0.82), no fixture below its baseline, verified count and time no worse than the scoreboard | The beam satisfies exterior wishes and the quiet/noisy separation by accident (rooms hang off a corridor, so one wall is free; the noisy rooms are few and on other levels), so those leave M20 nothing to show. The only measured gap is wet stacking and clustering, which is where the margin has to be set. The hard rule needs a brief that the beam breaks before M20's eighth check can be shown to matter; none of the fixtures is one yet, so M20 starts by writing it. |
| 2026-11-15 | **M20 built and gated (17 tests, all eight lines).** `must`/`never` are an eighth check, `affinities`, in `preverify` and `verify`; the beam orders tagged groups as runs, adds a move term (`w_affinity` 8), offsets stacked rooms from the level below and drops moves that break a hard rule; CP-SAT carries an affinity block (`w_affinity` 80 000, at most 1500 literals); `affinity` is in `METRICS` with rank weight 5. **Against the margin** (beam, seeds 0–2, real verifier): `school_three_levels` 0.795 → 0.989 (floor 0.90), `small_hospital` 0.724 → 1.000 (floor 0.82), `apartments_four_levels` 0.979 → 0.979, every other fixture 1.000; verified counts per seed identical to M19 on all 12 shared fixtures; `eight_rooms_hard` 8/8/8 verified with both hard rules met (M19 beam: 5 of 24). Beam time, median of three: school 11.3 s (limit 25.5), hospital 4.0 s (limit 5.4) | The margin was fixed before the build and is met without loosening. The whole gain is wet stacking and clustering, which is where M19 measured the gap. The hospital time line has the least room (one run reached 4.6 s on a loaded machine) and is the line most likely to flake. |
| 2026-11-15 | **M20 departures and limits, recorded so they are not rediscovered.** (1) The time line is met partly by caching `Brief.by_name`, shared code outside the affinity work; the lookup was rebuilt on every call and took about a quarter of beam time. (2) The beam's apartments output is byte-identical to M19 (the plan expected it to change): the flats were already stacked. Beam output changed only on the school and the hospital. (3) `daylight` is **not** redefined; it keeps its meaning and its weight 2. (4) Beam: `must stack` and `must same_level` are rewarded at `w_affinity` and enforced by the check, not by construction; if every move at a step breaks a hard rule the beam retries without the drop, and the check removes what still breaks one. (5) CP-SAT: `stack` is sufficient, not exact; `never stack` is stricter than needed; `near`, `exterior` and `facade` are not modelled; a brief with no required contacts gives one option. (6) `treemap` and `dual` do not search on affinities. (7) Wet `stack` is plan overlap; the riser shaft is deferred. (8) `_conflicts` reads the brief's own contacts only | (1) No code edits a brief's space list in place and beam hashes are identical with the cache, so it is safe; it also makes the M19-to-M20 time comparison flatter than the affinity work alone (about 13 % more candidate moves). (4) Keeps the beam from dying on a hard brief; correctness rests on the eighth check, which gate lines 1 and 2 test. (5)–(8) are honest limits of a first pass, none needed by the gate fixtures. |
| 2026-11-15 | Full rerun after M20, one marker per process: M0 17, M1 12, M2 26, M3 6, M4 4, M5 8, M7 47, M8 12, M9 10, M10 11, M11 4, M12 11, M13 4, M14 5, M15 17, M16 14, M17 14, M19 27, M20 17; fast suite 129; 349 collected. M19's gate is 27, not 31: its "generators untouched" tests are retired by M20 line 5. **M5 had one failure not caused by M20:** its leftover-word check (`strand`) matched a local variable `stranded` in `spacetope/solve/seqpair.py`, there since M16; the variable is renamed `unreached`, the check is unchanged | The M5 check was not loosened; the rename changes no behaviour (M5 and M16 rerun green). It had gone unnoticed because M5 was not rerun after M16. |
| 2026-11-15 | **M21 designed from measurements; margin proposed.** A `site` block (north angle, hemisphere), `facade: sun` as the equator-facing side, and a generator-agnostic pass that picks the best envelope-fitting symmetry of each finished option. Floors for the gate are the measured best-of-symmetries figures (school 0.80, hospital 0.59, house 0.97, clinic 0.59, against 0.19, 0.44, 0.52, 0.51 as generated). No search term in the beam and no room-swap pass in M21 | The outline is unknown mid-search, so the beam cannot judge a facade; a finished plan can be turned for free, and 95 placements × 8 symmetries changed no check but the envelope under quarter turns. The school's as-generated score equals its worst symmetry on all 24 options, so most of its gain undoes a fixed side bias in the beam, and the margin is reported against the worst as well as the as-generated figure. `sun` is orientation only and is named so, since a cosine or "insolation" credit would be a proxy passed off as a sun study. |
| 2026-11-15 | **M21 built and gated (34 tests, all six lines).** `site` on the brief, the compass resolved from it, `facade: sun` measured as the equator-facing side, `spacetope/orient.py` and the pass in `pipeline.generate`. Facade score, beam seeds 0–2, as generated → after the pass (floor): school 0.194 → 0.806 (0.80), hospital 0.439 → 0.596 (0.59), house 0.817 → 0.974 (0.97), clinic 0.506 → 0.595 (0.59); no option ends worse; verified counts per seed equal with and without the pass on all 12 rows; pass time 2.1 % of beam `t_gen` on the school (limit 5 %). Distinct signatures lost: 2, both on the house, seed 0 (7 → 5). **Notes:** (1) the floors hold on the mean over seeds, as the gate says; single seeds fall under them (school seed 0 0.794, hospital seed 2 0.579), so the headroom is thin. (2) The house fixture is the mirror image of the brief the floor was measured on, so its as-generated figure is 0.82, not 0.52; its best is unchanged. (3) The school's as-generated score equals its worst symmetry on every seed. (4) The chosen symmetries are almost all the half turn; a mirror or quarter turn is chosen four times, all on the house. (5) `facade: sun` with no `site` now measures as S, where M19 and M20 reported it unmeasured; one M19 unit test was rewritten to say so. (6) The pass also runs on placements that later fail `preverify`. (7) No north arrow in the 3D viewer, only on the option card | The margin was set from measurements before the build and met without loosening. (1)–(4) are recorded so the size of the result is not overstated: on corridor plans this is a choice of side, and the room-swap pass is the next step if more is wanted. (7) The viewer's plan-to-screen mapping was not verified, and a wrong arrow is worse than none. |
| 2026-11-23 | Field programme M25–M28 built on `m25-field`. A space is a plan polygon between two heights (`layout.Prism`); boxes and tessellated cells share one measure, one verifier route and one option tradition. Five tessellations behind one call. The canvas talks to a stateless, kernel-free solve; the kernel builds only the options that were chosen | The measure had to be provably the same on boxes (76 placements, reports equal as dictionaries) before anything new was read with it. Planar-faced prisms merge in the pinned kernel (0.9.71) with no curved-contact work. A solve is 0.07–0.35 s and a build 4–10 s, so the kernel cannot be in the drag loop. `deviation` and `stacking` stay box readings. `site.boundary`, `paths` and `area` are additive keys |
| 2026-11-23 | M29: the wall-node graph floats as lens bodies on springs in a void of stacked blocks; storeys emerge and are cut into cells with M26; free polyhedral cells are a sketch mode | Measured in a spike first: spheres are two storeys tall, bodies leave the void a third empty and cannot pass each other, and sloping faces lose planarity when rounded. So bodies are lenses, cells do the filling, storeys are balanced by moving tied units, and free cells stay at full precision outside the storey measure |
| 2026-12-29 | **PLAN0: topologicpy 0.9.97 on PythonOCC**, in a conda-forge environment `.venv-occ`; cells merge at `realise.MERGE_TOLERANCE` = 1e-6; `topologicpy.Graph` fallbacks removed | The move comes before any other plan because the graph layer and the licence position both depend on it. 0.9.97 has one backend, PythonOCC, which is not on PyPI. Its default tolerance heals geometry by moving faces, which broke M26 on non-box cells; one micron keeps exact merges and refuses everything else. Options are identical to 0.9.71 on six briefs and realise 2.5 to 4 times faster. `topologic_core` (AGPL upstream) is no longer used. Results: `docs/PLAN0.md` §6. M19 and M30 each fail one test on both versions |
| 2026-12-29 | **Python 3.12** (`>=3.12,<3.13`), conda-forge 3.12.16 in `.venv-occ` | The topologicpy README recommends it. Done as its own step after PLAN0 so only one thing changed at a time. 44 of 46 modules pass (578 tests), the same as on 3.11 apart from the repaired M19 test; no source change. Results: `docs/PLAN0.md` §6 |
| 2026-12-29 | **M30 `test_derive_cpsat` repaired: `offset` moves may describe a room at a corridor's end, and a wall contact too short for a door.** Beam moves are unchanged | The count fell from 46 of 48 to between 35 and 41 after M42, on either kernel. Measured with one `derive` on stored layouts: 46 of 48 from the solver before M42, 39 of 48 after. M42 pulls rooms to the outside walls, so `cpsat` uses corridor ends and grazing contacts, which the move rules refused as the beam's habit. With the change: 47 and 46 of 48. The two left need a corridor below its nominal length, and `derive` places spaces at nominal size. Two stored layouts in `tests/test_derive_layouts.py` hold the behaviour without a solver |
| 2026-12-29 | **Wave 0 of `docs/INTEGRATED_PLAN_M30-M38.md` started:** `main` merged with PLAN0 and Python 3.12; dataset rows carry `row_schema` and `row_id` (`docs/ROW_SCHEMA.md`) | Several strands are to be built side by side, so they need one base with every gate green and one place where row fields are named. `realise` keeps both guards for a failed merge: one-micron tolerance, and cells must form one connected group. The rest of Wave 0 is in the next row |
| 2026-12-29 | **Wave 0 done: tier-0 corpus and baselines.** `python -m spacetope.learn.corpus build` writes 1,000 rows (250 each from clinic, housing, office, secondary_school; beam; seeds from 0; 111 s). **M31's `branching` and `rings` must be counted in plan, one level at a time** | The M30 prototype gives the same counts as on 2026-12-01 in every row. Over the corpus the median `corridor_share` is 1.0, 88.8 % of attaching moves have a corridor host (M31 measured 91.1 %), 8.2 % of beam placements fail a kernel-free check, all on doors, and `adjacency`, `daylight`, `vertical` and `affinity` are 1.0 on every row. As M31 D3 defines them, 50 % of today's layouts have a branch and 66 % a ring, because a stair and a lift between the same corridors make a cycle; in plan both are 0 %. The proposed gate lines (30 % in M31, 60 % in the integrated plan §10.3) would half pass before any work. 60 sampled rows verify in the kernel. Script: `docs/experiments/2026-12-29_wave0_baseline.py` |
| 2026-12-29 | **F4 done: wishes written by sentence in the brief editor** (tags, group rules, strengths by SLP letter, site), checked live through `POST /api/brief` | One grammar (`affinityText.js`) serves the option cards and the editor. Entries the editor cannot read are named and sent back as written. The API says where each message belongs, so its wording is never parsed. The API keeps the latest 1,000 briefs, since live checks post often. Gate `gate_f4`. Known limits: renaming a space does not rename it in wishes or contacts, and authored wishes are lost on reload |
| 2026-12-29 | **M30 A done: one door rule.** `doors.door_rule` decides what a door may open onto; the corridor rule is its default, and `circulation.access: graph` takes the doors from the contacts, with `through` spaces and `entry`. M44's `front_on` is to extend this rule, not add a second one | Briefs without the new keys give identical beam results on every fixture, seeds 0-4. `cottage` and `flat_hall` verify 16 of 16, and every entry keeps its outside wall. An entry needs a clear straight way out: a slot or a closed court is refused. `cpsat` refuses `access: graph` until M31 E. `layout.py` still has its own copy of the corridor branch |
| 2026-12-29 | **M30 B done: four ways of growing** (`grow: corridor, hub, core, coalesce`; `order_variants` tries several) | No order wins everywhere: `house_stair` verifies 16 of 16 grown by `coalesce`, 4 by `corridor`, 2 by `core`, 0 by `hub`; `cottage` 16 by `hub`, 8 by `corridor`, 0 by `coalesce`. Warning for part C: a trial two-storey house grown from its hall gave 0 of 8 on one seed and 8 of 8 on another, each failure a hall entry left with 0.83 m of outside wall, so `test_house` probably needs a look-ahead or `order_variants` |
| 2026-12-29 | **Graph layer: topology classes, scores and analysis read graphs through `tgraph.NamedGraph`** (TGraph by name, no kernel). `AssemblyGraph` stays on networkx | Equal to networkx on every brief (gate `gate_graph`, 105 tests). `AssemblyGraph` failed the 20 % rule: on `office_30` TGraph takes 2.4 times as long to build and 1.3 times to sign. Topology classes are 1.1 to 6.6 times faster than before, but because of a new wall count before the exact search: the same code on networkx would be faster still (`office_30` 72 ms against 119). Kept on TGraph for one graph type; going back is small. `doors.py` still builds networkx graphs, converted in one place. The gate's reference plans doors live: after a meant change to doors, check the difference and run `python -m bench.graph_reference` |
| 2026-12-29 | **M18a built: contract 1** (`docs/CONTRACT.md`): schemas in the package, one error object, one exit code per kind, `--version`, `--options`, `--deterministic`. **Two gate lines are open: the Linux job has never run, and `v0.18.0` is not tagged** | A consumer could not tell an invalid brief from an unsupported request or a crash. Breaking: an invalid brief now exits with 3, not 2, and a search without a result with 6, not 1. `cpsat` with one worker, no interleaved search and no LP repeats under load (6 fixtures, 3 runs each) at 0.6 to 2.9 times the time, so the 2026-12-04 finding was about the interleaved search; a corpus still stores its layouts |
| 2026-12-29 | **M43 done: tall rooms (`serves` for any space but a corridor), `site.coverage_max`, `export --per-space`** | Tall rooms on `cpsat` only; the beam would need changes in `multilevel.py`. The solver's coverage bound is safe, not exact, so it can miss a layout just under the limit (with one budget, limit 205 m² found nothing and 195 did); the checks use the exact area. Models are unchanged without the new keys. A tall room in a brief with `access: graph` has no generator yet, and is refused with both reasons |
| 2026-12-30 | **Wave 1 closed: F4, M30 A and B, the graph layer, M18a and M43 joined on one branch.** `orient.py` imports the `Placement` type for checking only | Every test outside M6 passes on the joined code (791 collected), and so does the browser suite, mocked and against the live API. Joining found one fault: `placement` now imports TGraph, so `orient` loaded topologicpy against its own rule. The test stayed and the import changed; no geometry kernel was involved. Not done: M6 (no torch in the environment), the Linux job of M18a, the `v0.18.0` tag |
| 2026-12-30 | **The exit codes of contract 1 are adopted** (0 to 7, `docs/CONTRACT.md`). The Linux job also runs on `python-312` | The architect's decision. Programs that read spacetope can tell a wrong brief (3) from an unsupported request (4), a proven impossibility (5), an empty search (6) and a time limit (7). From here a code changes only with the contract version. The branch is added to the job because it otherwise runs only on `main` and on pull requests |
| 2026-12-30 | **M31 C1 and C2: the search looks ahead for doors** (`spacetope/solve/ahead.py`, `BeamParams.doors_ahead`). On under `access: graph`; off elsewhere unless asked for | Every kernel-free failure of the beam is a door failure. After a move, each link the brief asks for must exist or still be possible: every unplaced space needs a free position that reaches everything placed it needs, and each placed space needs wall for all that wait for it and for its front door. Only the best-ranked states are tested, so the search takes no longer. With it on, over 17 fixtures (seeds 0–4) and 160 programme briefs, options failing on doors go from 148 of 1,960 (7.6 %) to 71 of 1,958 (3.6 %), and `school_l_corridor` from 6 of 40 passing to 40. It refused none of 1,095 good layouts and called 119 of 121 failing ones broken before their last move. C2 needs no code of its own: a plan that keeps every link is as connected as its brief. **Left:** 55 of the 71 are `housing`, where two flats and a corridor are deeper at nominal size than the plot; the beam does not shrink rooms, `cpsat` does. **Not measured:** the 392 failing layouts of the trained model, which are kept in another repository |
| 2026-12-30 | **M31 A and B: circulation as a network** (`spacetope/network.py`; `circulation.network` with `kind`, `nodes`, `links`, `round`, `court`; `grow: network`; the `span` move; the `network` check; the D3 measures in `analysis.network`) | Six kinds (`tree`, `ring`, `hubs`, `enfilade`, `courtyard`, `open`), one brief each in `fixtures/network/`: 144 of 144 options verify in the kernel, seeds 0–2. All passages are placed before the first room, or rooms take the wall a passage needs. **`span` differs from docs/M31.md:** built as written (a passage between two spaces that face each other) it was never used, because a passage also has to run past its neighbour and round the corner. It now lies along one space with each end at a corner, a corner plus a passage's width, or a neighbour's face. With uneven passage lengths, briefs with at least 6 of 8 passing, without and with `span`: ring 12 and 16 of 16, courtyard 2 and 16 of 16, hubs joined twice 15 and 16 of 16. Where a wrong length is held to ±15 %: ring 11 and 9 (`span` does not help there), courtyard 1 and 6. A passage's length no longer counts as deviation while searching. Two linked passages do not run side by side when another move exists: seen by eye in `tree_house`, not by any check. A search that look-ahead brings to a dead end starts again in another order, up to three; with look-ahead on everywhere, options failing on doors go from 3.6 % to 2.8 %, all `housing`. **Not built:** a `ring` or a `courtyard` over several levels is untested; `cpsat` still refuses `access: graph` (part E); sampled networks and `network: auto` (part H) |
| 2026-12-30 | **The door look-ahead comes in when a plan fails** (`multilevel.doors_if_needed`; `doors_ahead: None`, the default). The beam searches as before; when it finds nothing, or a plan fails the kernel-free checks, it searches once more with look-ahead and keeps the result with more passing plans. Under `access: graph` it is always on | On the 16 fixtures, seeds 0–4: 583 to 640 of 640 plans pass, 70 of 80 runs keep their plans exactly, 113 to 122 s of computing. Always on also gave 640 but changed most plans, and missed three gate limits narrowly (M15c: a 2.3 m gap in `house_ground`; M21: facade 0.795 in `school_three_levels`, 0.967 in `house_ground`). The older references are kept and tested with `doors_ahead: false`. **M21 facade floor of `house_ground` lowered from 0.97 to 0.96** (user, 2026-12-30): 0.9667 now, 0.975 before; the 0.975 counted a plan that failed its door check |
| 2026-12-30 | **`cpsat` can use its warm start.** Two faults made CP-SAT reject the beam's layout it starts from: identical rooms were not in the left-to-right order its symmetry rule asks for, and a stretched corridor was hinted as rotated | Found when a different warm start made `school_l_corridor` run out of time on two of three seeds. With the hinted layout fixed in place the model was infeasible on most fixtures; now it accepts all that pass the kernel-free checks (8 fixtures, seeds 0–2) |
| 2026-12-30 | **Values for M31 C3–C6** (user): the windows of a room come to at least 10 % of its floor area; clear widths as proposed in docs/M31.md C3 (door 0.9 m, wide 1.2–1.8 m, open at least 1.2 m, entrance 1.0 m) | Defaults a brief can change. Building codes are left out for now, so no plan is said to meet one |
| 2026-12-30 | **Three checks brought over from `paper-experiments`: the brief's required contacts, the size bands, and the height rules** (`preverify.check_required_contacts`, `check_bands`; `Space.height_mode`; nothing below 2.2 m) | They were built on 2026-11-03 and never merged, so on `main` a room 6 m wide passed where the brief asked for 4 m. Of 657 passing plans measured before the change, none from `beam`, `cpsat` or `dual` breaks them; all 5 from `treemap` do. The M2 line on `treemap` now says that it fails exactly these two checks. New since the paper: a minimum height over several levels is accepted with `serves` (M43) |
| 2026-12-30 | **Benchmark tools brought over:** `bench.py` writes a row per option, saves placements and resumes; `bench/validate.py` injects faults; `spacetope planted` and `bench/planted_run.py` use briefs with a known solution; `bench/discrimination.py` | They judge any generator, not only the paper's runs. The recorded runs and the paper's own scripts stay on their branch. Rows name the kind of computer, never its host name. Ports move to 5273 (canvas) and 8100 (API) so that AFlow can keep 5173 and 8000 |
| 2026-12-30 | **M16 stays closed.** Its test of the gap to the beam is measured with the checks it was written for | The annealer keeps only plans that pass the pre-check, so with `required_contacts` it searches on until every contact is made: `eight_rooms_corridor` now gives 4 plans on each of three seeds, adjacency 1.0. Sizes are still behind (deviation 0.003 to 0.009, the beam 0.0), and `clinic` and `house_ground` still give nothing |
| 2026-12-30 | **`field` removed; `volume` is rebuilt on grouped cells (M49)**, before M31 C3. Departments enter the brief as `groups` | The architect found the field plans poor. In `volume`, 98 of 189 solves pass and rooms are 38 to 60 % off their areas, because the void is filled by stretching rooms; in a prototype that groups units and gives the spare ground to circulation, 18 to 21 of 22 rooms are within 10 %. Doors and windows then need writing once, for walls of any direction |
| 2026-12-30 | **Every group is one maximal cell; small groups may share a corridor; storeys may hang over** (architect). Departments are laid out as wings of exact rectangles, not by the search over small units | Rooms get exactly their area and bend round what stands in their corner, and a wing takes 1 to 3 s. The overhang is reported, not limited |
| 2026-12-30 | **Sets, not departments** (architect): a set is spaces that share a property, a space may be in several, loose sets are tolerated and some must be whole. Circulation follows from what must be reached | The wing layout knew one building type. One key per set gives overlapping maximal cells from one complex. The search over units, set aside for M49 C, is right once walls can slide afterwards: the units decide who touches whom, linear programmes decide the sizes |
| 2026-12-31 | **An option of `rooms` is the beginning of the search in `volume`, not only its brief.** Opening moves nothing; moving a unit from its room has a price | From the option 22 of 22 briefs pass, among them some that fail when `volume` starts from nothing. Without the price identical rooms trade places for no gain |
| 2026-12-31 | **Non-orthogonal walls come from stretching the plan over the site**, not from diagonal units first | The search and the linear programmes stay as they are, every wall stays straight and every contact holds. Diagonal units would give 45 degrees only, and the sliding of walls would have to be written anew |
| 2026-12-31 | **Sites with more than four sides are cut into blocks with four sides**, each stretched on its own | Everything built for four sides stays; walls bend only between blocks. Cutting a square grid along the edge was the other way: simpler, but rooms at the edge get slanted ends and corners of 30 to 60 degrees |
| 2026-12-31 | **Edits by hand work on outlines, not on units** (M49 F): a drag hands floor over, the storey is cut exact again, then the other walls settle | The units are gone once walls slide, and a bent corridor has no units. Outlines take any direction. A plan that breaks a check is shown with it, because the way to a better plan may lead through a worse one |
| 2026-12-31 | **Engines before saving (M50)** (architect): one brief gives several coherent buildings that keep its adjacency. In `volume` a form of circulation may be asked for; it is a price and a rough beginning, not a template | On briefs with a known answer `volume` kept every contact, but its corridors were swollen and it offered one plan. Saving plans waits until both engines are good |
| 2027-01-01 | **Corridors before rooms (M50 C)**: in the engine of boxes every arrangement of the corridor pieces is listed and the ones that leave most wall for rooms are tried first. The beam places the rooms, `cpsat` mends its near misses. A named contact is a door's width of wall, not a touch | The beam laid corridors where that was compact, and the rooms then had no wall to stand on. Its near misses lacked one to three walls. Ten to fifteen in a hundred contacts were a millimetre wide |
| 2027-01-02 | **Large units first, small ones after, and one storey at a time (M50 E)**: `volume` searches twice and repairs a storey while the others stand still; `rooms` solves one storey after another. A room entered through another is allowed but costs a plan its place | In a full void a corridor of 2.4 m units left the rooms too little floor, and one narrow room cost the whole building. The first version got shorter corridors by hiding rooms behind rooms; only the drawings showed it |

## 6. Open questions (answer as they become blocking)

00000. (2026-09-27, licensing; narrowed 2026-10-16) Does `topologic_core` go before the first closed build or commercial licence? The AGPL release may now carry it. It declares no licence and is AGPL-3.0 upstream. The plan is the project's own Rust core; the stopgap is `pythonocc-core`, which 0.9.71 already prefers. Whichever lands, the switch is a verify-everything task: the kernel is what `realise` and `verify` stand on.

0000. (2026-09-21, from the failed M16) Does §D get another decoder or get dropped? Sequence pair plus bottom-left packing is wrong for corridor-served briefs, measured. The alternative that fits is the M12 dual's sizer: walls are variables and nothing compacts toward an origin, so a contact holds because a constraint says so. That would be "sequence pair for the search space, dual dimensioning for the decoder". Against doing anything: the beam already solves the 51- and 64-space briefs in seconds since M15a, so there is no brief in the repository that needs §D.

000. **Answered 2026-09-21 by the architect: not an issue.** Rows of unequal depth and ragged ends "might actually turn into an architectural feature depending on the building", so the outline is left alone: no squaring-off term, no penalty. `tests/gates/test_m15c.py` keeps watching what does matter, empty ground *enclosed* by spaces. Original note: the outline, not gaps, is where a plan's empty ground goes: up to a third of a large brief's bounding box, from rows of unequal depth and ragged ends. Is that worth acting on? It is partly real (an awkward building shape) and partly an artefact of measuring against a rectangle a building need not fill. Options: score the outline separately from holes so an architect can see which they have; let the beam trade room depth within tolerance to square a row off (the dual enumerator's void ring is the same idea from the other direction); or accept it and measure compactness only against the realised envelope.

00. **Answered 2026-09-20 by taking option (a)** (see §5). Chained corridors: a room's required contact becomes "touches either segment". Options: (a) drop explicit room–corridor contacts when `segments > 1` and rely on the access rule (every room's door opens onto some corridor on its level), scoring adjacency on room–room wishes only; (b) add a disjunctive contact form `[[corridor_0a, corridor_0b], room]` to the brief. (a) is smaller and matches rule D8; (b) keeps adjacency meaningful. Taken: (a). Revisit (b) if an architect needs to say *which* segment a room belongs to, or if the beam's unreliability on chained spines has to be fixed by scoring rather than by search.
0. **Answered 2026-10-03: the premise was wrong, and the generator now explains itself instead.** The blind spot is not the triangulation. Voids instead of chords inside faces was built and never fired (§5), and the sizing is what fails: a rectangular plan leaves no slack, so a brief whose rooms chain to each other cannot tile within ±10 %. `dual` now raises with the tolerance that would clear it. Still open if anyone wants it: enumerating staircase directions instead of sampling them, and interior filler cells, which are blocked by the separating-triangle rule.

1. Is the tolerance band symmetric and per-side, or should area be preserved (aspect free within a range)? Default per-side; revisit in M2 with real briefs.
2. Minimum contact overlap for "adjacent but no door" vs "access": propose 0.5 m vs 1.0 m (door 0.9 m + clearance).
3. Corridor width band and maximum length; dead-end policy.
4. Do stairs need a sloped cell or is a stacked box per level enough for this stage? Plan says box.
5. Envelope representation for M3: AABB first; extruded polygon later via `Vertex.IsInternal` checks.
6. Level height: single band for all levels, or per space `h` drives the level height (max of the level)? Proposal: level height = max `h` on the level; shorter spaces get a `void` cell above them so the complex stays a valid partition — decide in M3.
7. Licensing: settled 2026-10-16 as AGPL-3.0-or-later + commercial (§5); topologicpy 0.9.71 is LGPL. Record provenance whenever code is adapted from elsewhere.

## 7. Risks

- **Combinatorial explosion** in beam search on 30+ rooms → hierarchical zoning (Wu 2018), cores-first, canonical relation signatures for dedupe.
- **topologicpy build cost** (~10 ms/cell, 4× with dictionary transfer) → verify only survivors; selectors with `numWorkers=1`.
- **Multiprocessing on macOS** → never rely on library-spawned workers; own `ProcessPool` with plain specs, rebuild per worker.
- **Face dictionaries do not survive `ByCells`** → keep wall-node semantics in the graph; re-derive faces by plane/centroid lookup after the build.
- **Library version drift** (an earlier project's venv ran 0.9.21 for months unnoticed) → pin-assert test in the smoke suite.

## 8. References

`docs/ALGORITHM_SURVEY.md` (full list, scores, citations) · `docs/TOPOLOGICPY_NOTES.md` (verified API).
