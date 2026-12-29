# spacetope — status

**Date:** 2026-10-16 · **Branch:** `m9-stretch` (7 commits ahead of `main`) · **Working tree:** clean

Turn an architect's list of spaces into candidate non-manifold cell complexes, verify them, score them, and
offer the architect a choice. Full context in `docs/PLAN.md`; that file's §0 explains the idea in plain words
and §4.9 holds the current programme.

---

## 1. Where the project stands

Everything through M15 is built and gated. Two milestones were attempted and failed their gates: M6 (learning
the proposal) and M16 (sequence pair). Both are recorded rather than quietly dropped, and neither is wired into
the engine.

| # | Milestone | State | Gate |
|---|---|---|---|
| M0 | Foundations | done | 17 |
| M1 | Realiser, verifier, scorer, viewer | done | 12 |
| M2 | Beam search, single level | done | 26 |
| M3 | Vertical movement, emergent levels | done | 6 |
| M4 | Exact engine (CP-SAT) | done | 4 |
| M5 | Web canvas and option selection | done | 8 |
| M6 | Learning the proposal | **gate failed** (allowed), parked | 4 |
| M7 | Vertical circulation and doors | done | 47 |
| M8 | Floor-count search | done | 12 |
| M9 | topologicpy on the pinned version | done | 10 |
| M10 | Measured engine fixes | done | 10 |
| M11 | Cross-level alignment in CP-SAT | done | 4 |
| M12 | Rectangular-dual generator | done | 8 |
| M13 | Z3 cross-check | done | 4 |
| M14 | topologicpy 0.9.71 | done | 5 |
| PLAN0 | topologicpy 0.9.97 on PythonOCC (`docs/PLAN0.md`) | done 2026-12-29; M19 and M30 each fail one test on both versions | 577 pass on the new environment |
| M15a | Beam on tight corridors | done | 17 (with b, c) |
| M15b | Chained (L, U) corridors | done with `cpsat` | ” |
| M15c | Gap-closing pass | **measured and dropped**: nothing to close | ” |
| M16 | Sequence pair + annealing | **gate failed**, not registered | 14 |
| M17 | Brief programmes and dataset L0 | done | 14 |
| M19 | Affinity: vocabulary, expansion and measurement | done | 27 (4 retired by M20) |
| M20 | Affinity in the generators: hard rules checked, soft wishes searched and ranked | done | 17 |
| M21 | Site orientation and sun: `site:` block, `facade: sun`, turn-or-mirror pass | done | 34 |
| M25 | One measure for boxes and cells (`layout.py`) | done | 23 |
| M26 | Five tessellations and one way into topologic (`tessellate.py`, `cells.py`) | done | 24 |
| M27 | Field briefs: site outline, paths, relaxation, stack-up, options per aspect (`field.py`) | done | 10 |
| M28 | Live field canvas and `/api/field/*` | done | 4 browser tests |
| M29 | Bodies on springs in a 3D void: storey cells, free-cell sketch (`volume.py`), `volume` canvas mode | done | 19, and 4 browser tests |

**430 tests** collected in total, 176 of them fast (2026-11-15, after M21). Every gate was rerun green after M20; after M21 the fast suite and the M1, M5, M7, M10, M19, M20 and M21 gates were rerun green. All green as of 2026-10-04 on topologicpy 0.9.71; on 2026-11-15
M19 added 66 (35 fast unit tests, 31 in the gate), and the fast suite and the M1, M3, M7, M8, M10, M11, M15 and M17
gates were rerun green with it.

2026-11-15, M19: a brief can now say what a space needs beside what it touches (`tags:`, `affinities:`; kinds
`touch`, `near`, `apart`, `stack`, `same_level`, `facade`, `exterior`, `ground`, `top`; strengths `must`, `should`,
`avoid`, `never`). Every option reports an `affinity` score and the wishes it missed. The generators do not use
it yet (M20), and `must`/`never` are reported, not enforced. Beam baseline: school 0.795, hospital 0.724, every
exterior-only fixture 1.0. Design and gate in `docs/PLAN.md` §4.10; M18a/M18b are not built.

2026-11-15, M20: the generators now use affinities. `must`/`never` are an eighth verification check
(`affinities`); an option that breaks one is not shown. `should`/`avoid` steer `beam` and `cpsat` for `touch`,
`apart`, `stack` and `same_level`, and `affinity` is a ranked score (weight 5). Beam, seeds 0–2, real verifier:
school 0.795 → 0.989, hospital 0.724 → 1.000, no fixture lower, verified counts unchanged. Limits: `near`,
`exterior` and `facade` are measured and ranked but not searched on; `treemap` and `dual` do not search on
affinities; wet stacking is plan overlap, with no riser shaft yet; CP-SAT's `stack` is sufficient, not exact.

2026-11-15, M21: a brief can carry `site: {north, hemisphere}`; a compass side is the wall within 45° of it and
`facade: sun` is the wall facing the equator (orientation only, no sun study). After generation each option is
turned or mirrored to the envelope-fitting symmetry that best meets its facade wishes. Facade wishes met on
`fixtures/site/`: school 0.19 → 0.81, hospital 0.44 → 0.60, house 0.82 → 0.97, clinic 0.51 → 0.60. On corridor
plans the pass only chooses the side of the corridor; moving rooms across it is not built. Mirror images count
as duplicates, so a brief can return fewer distinct options.

2026-11-23, M25–M28 (branch `m25-field`): a second kind of brief. A **field
brief** gives a site outline, one or more paths and a schedule of rooms with areas and affinities; contacts are
not written. Rooms settle as discs beside the path, each level's ground is tessellated among them (`voronoi`,
`power`, `slice`, `grid` or `hex`), and the result is a cell complex of planar-faced prisms. One measure
(`spacetope/layout.py`) now reads boxes and cells alike: on 76 box placements its affinity report equals
`affinity.measure` as a dictionary, and seven scores equal `cheap_scores`. A solve takes 0.07–0.35 s without the
kernel, so the canvas re-solves on every drag of a room or of the path; a kernel build takes 4–10 s and is done
only for the options chosen, one per aspect of the volume. On the club brief (22 rooms, two levels) 12 of 30
solves pass every check and every failure is a named room with no door-wide wall on the path; on the pavilion (a
path that climbs a stair) 20 of 20 pass. Design, gates and limits in `docs/PLAN.md` §4.11.

2026-11-23, M29: the original graph afloat. Each space node is the centre of a lens-shaped body, contacts and
affinities are springs (a spring between two wall nodes has a direction), and the bodies float in a void given as
stacked blocks. Storeys emerge, each is cut into cells with the M26 tessellations so that the void is full, and a
room twice the storey height stands through two. A body can be dragged, sent up a storey or inflated, and the
rest answer in about 0.2 s. On the stepped fixture 19 of 20 solves pass and no storey is asked more than 6 % over
its ground. Free polyhedral cells from the same bodies are a sketch mode: real topologic cells, 39 % of faces
sloping, not scored. Every existing box brief has a volume brief in `fixtures/volume/` (its corridor becomes a path,
its envelope a void sized to the rooms): 18 of 20 have a passing solve, the two three-level schools reach 95 % of
their rooms. `docs/PLAN.md` §4.11.

2026-10-16: the canvas opacity slider had no effect on large briefs (`school_three_levels`). A material first
drawn opaque keeps an opaque shader, and on a large GLB that first frame comes before the slider value is
applied; `ComplexScene.jsx` now recompiles a material when it switches between opaque and translucent.

---

## 2. What the engine does today

A brief lists spaces with nominal sizes, a tolerance band, a program, and wishes. It may declare an envelope, a
number of levels, and a compact circulation section (corridor template, stairs, lifts, door sizes). Expansion
turns that into concrete spaces; validation reports problems in plain sentences before anything is generated.

**Generators** — `(brief, params, seed) -> placements`, all verified by the same checks:

| Engine | Good for | Not for |
|---|---|---|
| `beam` | every brief first; multi-level with shafts; warm start for the others | guaranteeing a wish is met (wishes are scored, not enforced) |
| `cpsat` | rich room-to-room wishes; chained corridors; proving a brief impossible | a short time budget on a coupled level |
| `dual` | listing genuinely different plan topologies for a rich wish graph | multi-level; non-planar wish graphs; briefs without a corridor |
| `treemap` | a baseline and a seed | any wish, any band, more than one level |

**Then**: integer-millimetre dimensioning, realisation into a `CellComplex` with doors as apertures, eight
verification checks, scores, and a ranking. Options are exported as GLB, BREP with a selector sidecar, OBJ,
JSON, and (since M14) a single TPY archive that keeps dictionaries and doors.

**Interfaces**: `spacetope generate|realise|floors|export|programme|field|volume`, a FastAPI backend, and a React canvas
with `rooms`, `field` and `volume` modes.

**Programmes** (`docs/PROGRAMMES.md`) describe a *kind* of building rather than one building: office, secondary
school, clinic and housing ship with the project. `spacetope programme clinic --seeds 0-99 --out dir` draws a
hundred briefs; `--dataset rows.jsonl` turns them into training rows instead, at about 5,500 an hour across the
four families. `variations` perturbs a brief seven ways for robustness sweeps.

---

## 3. What was measured, and what it cost

Numbers are from seed 0 unless stated. Every claim here has a decisions row in `docs/PLAN.md` §5.

- **The beam used to fail on large briefs.** On a 51-space hospital and a 64-space school it verified nothing.
  M15a fixed that: a corridor whose rooms need more than three quarters of its two sides starts at the length
  they need and takes rooms narrow side on, and chains of rooms that must touch are placed as one run. Both
  briefs now verify, and the beam got faster: 37 s to 4 s, and 42 s to 16 s.
- **"Distinct" counted less than it looked.** The relation signature names rooms, so swapping two identical
  offices counted as a new option. Under exact labelled isomorphism the eight-room brief gives the beam 3 real
  topologies out of 8 options, CP-SAT 3 of 4, and the dual enumerator 8 of 8. `distinct_topologies` is now a
  column in the scoreboard and a plan letter on each option card.
- **topologicpy 0.9.71 changed a failure mode.** A failed merge now returns an empty complex, not `None`, and a
  sub-millimetre gap no longer heals. `realise` treats a complex without cells as a failed build on any version.
- **topologicpy 0.9.97 on PythonOCC changed it again (PLAN0, 2026-12-29).** `tolerance` is a healing distance that
  moves faces, a failed merge is `None` again, `ByCells` drops cell dictionaries and `topologicpy.Graph` is gone.
  spacetope merges at one micron (`realise.MERGE_TOLERANCE`). Options are identical to 0.9.71 and build 2.5 to 4 times faster.
- **Z3 agrees with CP-SAT.** On small briefs both enumerate identical sets of wall assignments (16 of 16, 64 of
  64) and both call the contradictory brief impossible, so the M10–M12 changes to the solver model neither
  removed nor invented arrangements.
- **There are no gaps to close.** Across seven fixtures and all three generators, enclosed empty ground is zero.
  The empty ground is the plan's outline, which the architect has confirmed is not a defect and may be a feature.

---

## 4. Known limits

These are measured and gated, not suspicions.

- **The beam on chained corridors** reaches a verified layout on one seed in four. `cpsat` finds the corner from
  feasibility alone. Use `cpsat` for briefs with `segments: N`.
- **The dual enumerator** reaches fewer topologies than the beam on briefs without a corridor, and none at all on
  `house_ground` or `gallery_rich`. The cause was measured on 2026-10-03: a rectangular plan is a perfect tiling,
  so those rooms cannot tile within ±10 % (they need about ±50 % and ±30 %). It is a property of the method, not a
  defect, and the generator now says so with the tolerance that would clear it instead of returning nothing.
- **CP-SAT is not seed-deterministic.** Speed was kept over reproducibility. Two runs of the same brief can give
  different plans, so gate assertions must hold for any valid solution.
- **Two shafts no longer guarantee two ways down** once a spine is chained: the stair and the lift can land on
  different segments, and the route between levels then passes through the opening they share. The option
  analysis reports the number of independent routes so this is visible.
- **`seqpair` is not registered.** Bottom-left packing pulls rooms off the corridor they must touch, so it
  returns nothing past about ten spaces on a corridor.
- **M6's learned scorers** never beat the hand-tuned beam and are not in the pipeline.
- **Field briefs** (M27): one path gives a double-loaded plan, and a room in a second row fails `reach` until the
  architect draws a branch. Doors are not placed on cells yet. `hex` cannot promise a 0.9 m straight shared wall.
  Upper levels may overhang lower ones. The emergent contacts are not yet handed to `beam` or `cpsat`.

---

## 5. Open questions (`docs/PLAN.md` §6)

1. **Does the sequence-pair approach get another decoder or get dropped?** The fit would be the dual's
   wall-segment sizer, where nothing compacts toward an origin. Against doing anything: since M15a no brief in
   the repository needs it.
2. **Rectangular duals for briefs with room-to-room doors**, and for briefs with no corridor: voids instead of
   chords inside a face, and enumerating the staircase directions instead of sampling them.
3. **Chained corridors, option (b).** Access is currently judged by the door rule. A disjunctive contact form
   would let an architect say which segment a room belongs to, and would let scoring rather than search fix the
   beam's unreliability.

Answered recently: ragged outlines are not a defect (2026-09-21); chained corridors take option (a) (2026-09-20).

---

## 6. Licensing

Since 2026-10-16 spacetope is **dual-licensed: AGPL-3.0-or-later, or a commercial licence** from
**Adventurous Systems** (`COMMERCIAL.md`). Versions up to `c419c33` were Apache-2.0 and stay so for whoever has
them. Adventurous Systems holds the copyright (by written assignment from the author, who held it personally
until then) and the CLA lets contributions be relicensed, so Adventurous Systems can use spacetope in a closed
product (AFlow) regardless of the public licence. topologicpy 0.9.97 is LGPL-3.0-or-later and is imported, not copied or modified, which suits
both licences. `NOTICE` carries the detail.

The kernel obligation is closed since 2026-12-29 (`docs/PLAN0.md`). `topologic_core`, AGPL-3.0 upstream, is no
longer used: topologicpy 0.9.97 runs on `pythonocc-core` (LGPL-3.0-or-later) over OCCT (LGPL-2.1-only), both
imported and not modified. What remains is a licence review of the whole conda environment before any
redistribution of it. **A Rust core owned by this project is still in development.**

## 7. Running it

```bash
pytest -m "not slow"                       # fast suite, 176 tests
pytest -m gate_m15                         # one milestone's gate
cd e2e && npx playwright test              # browser tests, mocked
python -m bench.dead_space                 # where a layout's empty ground goes
python bench.py --out bench/scoreboard.csv # the scoreboard
```

Run the slow gates **one marker at a time**. A batched run of all of them was killed for low memory on this
machine on 2026-09-20.

**Stack**: Python 3.11 from conda-forge in `.venv-occ`, `topologicpy==0.9.97` (LGPL-3.0-or-later) on
`pythonocc-core` 8.0.1, ortools, networkx, shapely; `z3-solver` as a development dependency. The old `.venv`
(0.9.71 with `topologic_core`) is the rollback, recorded in `docs/experiments/2026-12-28_pip_freeze_before_plan0.txt`.

---

## 8. A note on the documents

Every dated note under `docs/` is excluded by `.gitignore`, so the notes are local working documents and not
part of the upstream repository. That includes the design and exploration notes this status refers to:
the stretch-goal design, the performance and learning exploration, and the topologicpy options note. `docs/PLAN.md`,
`docs/TOPOLOGICPY_NOTES.md`, `docs/ALGORITHM_SURVEY.md` and this file are tracked.
