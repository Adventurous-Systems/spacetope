# Plan: affinity diagrams as input, and more complex buildings (2026-11-02)

> **Renumbered 2026-12-24.** This plan was written on 2026-11-02, before the field programme took
> M25–M29 on `main`. Read its milestones under the new numbers: **M25 diagram editor → M39**, **M26 zones → M40**,
> **M27 diagram import → M41**. Its **M28 circulation networks is now M31** (`docs/M31.md`) and its **M29 graph
> post-processor** is a research item with no number. The integrated plan (`docs/INTEGRATED_PLAN_M30-M38.md`, §13)
> places the three remaining milestones in the order of work. Where the text below says M25–M29, apply this mapping.


This plan sits on top of the programme recorded in `STATUS.md` §2 (planned 2026-10-24). That programme
already carries **affinity** as M19–M21 — the vocabulary (`touch`, `near`, `apart`, `stack`, `same_level`,
`facade`, `exterior`, `ground`/`top`, with `must`/`should`/`avoid`/`never`), its expansion from tags, its
measurement, its entry into the generators, and site orientation. Nothing here re-plans that. What this
document adds are two tracks that the affinity vocabulary makes possible:

- **Track D — diagrams.** The affinity and adjacency *diagram* — the bubble diagram and the SLP
  relationship chart architects already draw — becomes a first-class input surface: drawn in the canvas,
  imported from files, and used again on the way out to show which wishes each option met.
- **Track X — complexity.** Buildings past the current window. Today's measured limits: the exact engine
  handles about 20 coupled rooms per level; `small_hospital` (51 spaces) and `school_three_levels` (64)
  need M15a's tight-corridor mode and ~300 s of CP-SAT; every brief has one corridor chain per level, one
  core, no departments, no loops, no atria, no mixed use.

The two tracks meet in the middle: the diagram is an assembly-graph *intent* drawn by hand, and the
decomposition that makes large briefs solvable falls out of clustering exactly that graph. Milestones here
are numbered M25–M29 so they do not collide with M18a–M24, but they do not all queue behind curves —
dependencies are stated in §3, and both M25 and M26 are pure Python on the cheap model (no kernel risk),
so they may jump the curves queue if the architect prefers.

## 1. Track D — the diagram as input

### 1.1 The model before any UI: a BriefGraph

A diagram is a graph, and it must have one canonical serialised form before an editor, an importer or a
report draws it. Call it the **BriefGraph**:

- **Nodes** are spaces or tagged groups. A bubble carries a **target area**, not a rectangle: architects
  at this stage know "40 m² of studio", not "5 × 8". It may carry `tags`, a program, per-space site
  affinities, and a nominal height.
- **Edges** come in the two families spacetope already distinguishes:
  - **adjacency** — today's `contacts`: hard, must become a shared face, optionally with a door;
  - **affinity** — the M19 vocabulary with strengths, including the negative ones (`apart`, `avoid`,
    `never`), which bubble diagrams traditionally draw as crossed or dashed lines.
- **Site nodes** `outside:N/E/S/W`, `ground`, `sky` appear on the diagram the way the `dual` generator's
  four outer vertices already do, so a `facade` or `ground` wish is an ordinary edge, not a special case.

The BriefGraph is intent, not geometry — the same stance the vocabulary table takes for the assembly graph. It
serialises as the existing compact brief YAML/JSON plus the `affinities:` section designed in M19, under
the M18a contract version (an additive change, so the major version holds). Node *positions* on the
canvas mean something to the author but nothing to the engine; they live in a **diagram sidecar**
(`<brief>.diagram.json`: positions, colours, collapsed groups), never in the brief. The brief stays the
single semantic source; deleting the sidecar loses a drawing, not a meaning.

**The one schema change the diagram genuinely forces: area-first spaces.** Today `Space` is `w, l, h`
± tolerance. Two readings, to be chosen in a decision row (the wet-rooms pattern):

1. **Square default, no solver change.** The exporter derives `w = l = √area` and leans on the existing
   ±10 % band. Ships with M25; dimensions are editable afterwards in the existing BriefEditor.
2. **Area-first in the solvers.** A space declares `area` plus an aspect band (say 1:1 to 1:2.5), and the
   solver picks `w × l`. CP-SAT has `AddMultiplicationEquality`, so `w·l ≥ area_min` is expressible on
   the mm grid (watch the model size — this squares the domain of one literal per room); the beam picks
   from a small set of factorisations per space. More truthful, more expensive, measurable.

Reading 1 is the M25 gate; reading 2 is its own milestone if the measured deviation scores justify it.

### 1.2 M25 — the diagram editor in the canvas (track D, ≈ 2–3 weeks)

The stack is already in place: `@xyflow/react` is a node-graph editor, the canvas already renders the
wall-node graph, `BriefEditor` and the zustand stores exist. M25 adds a `DiagramEditor` component:

- bubble nodes scaled by √area, coloured by program or tag, with site nodes pinned to the frame;
- an edge tool with the relationship palette: contact (with/without door) and the affinity kinds, with
  strengths entered as `must/should/avoid/never` or as SLP letters (A/E/I/O/U/X), imported by the M19
  mapping;
- a properties panel per node (area or w×l, height, tags, program) and per edge (kind, strength, k or d
  for `near`/`apart`);
- live validation through the existing `POST /api/brief` → `prepare()` round trip: a wish the rules
  cannot meet (compat, program rules) flags on the diagram as it is drawn, with the plain-language
  problems M7 already produces;
- auto-layout for briefs that arrive without a sidecar: networkx spring or Kamada–Kawai, seeded, so an
  imported fixture always draws the same way.

**Gate (sketch).**
- `house_ground` drawn from nothing in the editor exports a brief that beam and CP-SAT verify exactly as
  the fixture does today.
- Every fixture imports into a diagram and re-exports **semantically identical** (same spaces, contacts,
  affinities; order and positions free) — a round-trip identity test in `tests/gates/test_m25.py`.
- A `never` edge drawn between two spaces that a fixture forces together flags before generation.
- The sidecar round-trips: close, reopen, same drawing.
- Playwright covers draw → generate → option gallery in `e2e/`.

### 1.3 M27 — importing drawn diagrams (track D, staged)

Three stages, cheapest and most deterministic first. Each stage lands only when the one before is used.

| Stage | Source | Method | Risk |
|---|---|---|---|
| a | SLP relationship chart as CSV / spreadsheet | a parser mirroring `tgraph.py`'s CSV export; letters map by the M19 rule | none — deterministic, a day of work |
| b | Vector drawings: SVG, Excalidraw, draw.io | circles/ellipses → nodes sized by drawn area; lines/arrows → edges; line style → strength (shapely, pure geometry) | low — deterministic, needs a drawing convention documented in one page |
| c | Raster: photographed or hand-drawn bubbles | a vision model extracts a BriefGraph JSON **for review in the M25 editor**, never straight to generation | model-dependent; unusable without the editor as the repair surface |

The condition before starting (c) is that M25 exists — extraction without a review surface has no place
for its errors to go. The architect confirms or repairs the recognised graph in the editor; generation
only ever runs on a confirmed brief.

**Gate (sketch).** Stage a: three published SLP charts recover with graph edit distance 0. Stage b: five
drawn diagrams of known content, distance 0. Stage c: on ten hand-drawn diagrams, the median number of
manual corrections before confirmation ≤ 2 nodes + 2 edges, and zero unreviewed briefs reach a generator.

### 1.4 The diagram on the way out

The per-affinity report (M20: met, missed, and by how much) renders **on the architect's own drawing**:
met edges solid, missed edges flagged with the shortfall, per option. The diagram becomes the lens for
comparing options, not only the way in. This is cheap — the graph is the shared language on both sides —
and it is scheduled inside M25/M20 integration rather than as its own milestone: the first option card
that shows an affinity report should show it on the diagram.

## 2. Track X — more complex buildings

### 2.1 What "complex" means, measured

| Axis | Today | The step up |
|---|---|---|
| Count | ~20 coupled rooms/level exact; 51–64 spaces need M15a + ~300 s | 100+ spaces inside a time budget |
| Structure | one corridor chain per level, one core | departments/zones, corridor loops and hierarchies, several cores |
| Section | levels stack over one footprint | podium + tower, atria and voids spanning levels, split levels later |
| Programme | one use per brief | mixed use: retail under housing, clinic beside offices |
| Envelope | bounding box (M18b brings the rectilinear outline) | zones placed inside an outline, wings |

### 2.2 M26 — departments and zones, by declaration or by clustering (track X, ≈ 2–3 weeks)

The single move that beats the size wall is **hierarchy**: solve a building of zones, then rooms within
zones. The brief gains an optional `zones:` section — a zone is a named group of spaces with its own
circulation requirement — and when no zones are declared, they are **derived from the affinity graph** by
community detection (networkx Louvain / greedy modularity, seeded). This is where the two tracks meet:
the clusters in a bubble diagram *are* the departments the architect drew, and the derivation makes that
literal. A declared `zones:` section always wins over derivation.

Two-stage solve:

1. **Zone layout.** Zones become super-spaces (areas summed, heights per level band); affinities between
   zones are the aggregated pair affinities crossing the cut; the existing generators run on this brief of
   5–10 super-spaces in milliseconds.
2. **Rooms within zones, in parallel.** Each zone's envelope is fixed by stage 1; each zone solves as an
   independent brief (rule 4: plain specs across process boundaries, rebuild per worker). Inter-zone
   contacts become door or corridor contacts on the zone seam, checked in the stitch. The exact engine's
   ~20-room window now applies **per zone**, so five zones of twenty is a hundred-room brief inside budget.

Failure handling follows the beam's pattern: a zone that cannot realise inside its stage-1 envelope
reports which wish or dimension failed, and stage 1 re-runs with that zone's area inflated — a bounded
repair loop, not a silent nudge (rule 1 applies to zones too: fix the solver, never the geometry).

**Gate (sketch).**
- A new 100-space fixture (drawn from the M17 programme families, e.g. a secondary school with four
  departments) reaches ≥ 3 verified options inside a budget fixed in the decision row.
- `small_hospital` and `school_three_levels` beat their scoreboard times with zone solving on, and their
  verified counts hold (8 of 8).
- Derived zones are deterministic per seed, and a declared `zones:` section overrides derivation.
- All earlier gates green; briefs without zones take the old path untouched.

### 2.3 M28 — circulation networks (track X, ≈ 2–3 weeks)

Chains (M15b) grow into networks, in the order real typologies demand them:

- **Loops.** A racetrack corridor (hotel, ward): a chain whose last segment closes onto its first. In
  CP-SAT this is one extra closure contact on machinery M15b already has.
- **Hierarchy.** A spine with branches: corridor segments typed `spine`/`branch`, branches contacting the
  spine the way rooms contact a corridor today.
- **Several cores with coverage.** `cores: N` plus `max_stair_distance: d`: every room within walking
  distance d of a stair, measured on the door graph `tgraph.py` already builds, with metric edge lengths.
  **Measure first (the M19 rule):** coverage enters as a score and a report before it enters any solver —
  distance constraints are expensive in CP-SAT, and the measurement will say whether placement by beam
  plus core-stack seeding already satisfies them.
- **Atria.** A `void` spanning levels with rooms fronting it reuses the shaft expansion machinery — the
  same reading M20's riser option points at. Fronting is a contact edge to the void, so daylight through
  an atrium becomes measurable.

**Gate (sketch).** A `hotel_racetrack` fixture closes its loop on both generators; a two-core fixture
reports 100 % stair coverage at its declared d; a `museum_atrium` fixture realises the void across three
levels with fronting contacts verified; scoreboard times hold.

### 2.4 M29 — generation moves into the graph (track X, research until its conditions hold)

`docs/2026-09-14_PERFORMANCE_GRAPH_LEARNING_EXPLORATION.md` §3 set the conditions: a decoder at ≤ 5 ms
with ≥ 90 % success, a feasible-move ratio over 30 %, briefs past the exact window, a graph-computable
score. Complex buildings are condition 3 arriving, and **affinity supplies the fitness function the
rewriter lacked** — adjacency alone was nearly saturated on verified options; weighted affinity
satisfaction is not. The cheapest first product stays what that document said: a **graph post-processor**
— take beam or CP-SAT output, run a few hundred rewrites (swap rooms, reattach to another corridor, flip
a labelling 4-cycle) through a decoder, keep improvements, archive distinct signatures. With `pymoo`
NSGA-II over (deviation, affinity, circulation ratio, compactness) the archive is a Pareto front —
"options, not answers" at scale.

Two decoder candidates exist on paper (the dual's difference system B.5, the sequence-pair compaction
D.3). M16's packer failed its gate *as a generator* because bottom-left packing pulls rooms off their
corridor; as a post-processor's re-compactor, constrained to preserve verified contacts, it may still
serve — that is a decision row, not an assumption. **M29 does not start until a decoder measures at the
§3.1 thresholds**; the measurement itself is a one-week spike that can run any time after M26.

### 2.5 Fixtures and programmes first (groundwork, alongside everything)

Each complexity axis gets its fixture and its M17 programme family *before* its milestone, so the gate
has something to measure: `mixed_use_block` (podium + tower), `hospital_two_departments`,
`hotel_racetrack`, `museum_atrium`, and a 100-space `secondary_school_full`. Programme rows carry the
affinity sections from M19 onward, which means the parked L0 dataset gains affinity labels for free —
noted for the learning track, promised to nobody.

## 3. Order and dependencies

| # | Milestone | Track | Needs | Can start |
|---|---|---|---|---|
| M25 | Diagram editor + BriefGraph + sidecar | D | M18a (contract), M19 (vocabulary) | right after M19; independent of M20–M24 |
| M26 | Zones: declaration, clustering, two-stage solve | X | M19 (affinity graph to cluster); better after M20 | after M19; the clustering is better informed after M20's weights are tuned |
| M27 | Diagram import (a: SLP chart, b: vector, c: raster) | D | M25 (the review surface); stage a only needs M19 | stage a immediately after M19; b, c after M25 |
| M28 | Circulation networks: loops, hierarchy, cores, atria | X | M15b machinery; M20 for the coverage score | after M20 |
| M29 | Graph post-processor (then grammar search) | X | the §3.1 conditions, measured; M26 helps | decoder spike any time after M26 |

Both tracks are pure Python on the cheap model — no kernel calls, no curve risk — so they can interleave
with or jump ahead of curves (M22–M24) without touching that track's experiments. The bridge (M18a) stays
first regardless: every milestone above changes the brief or the report, and both must cross a versioned
contract.

## 4. Decisions needed from the architect

1. **Order:** do M25/M26 jump the curves queue (M22–M24), run after it, or interleave?
2. **Area-first spaces:** square-default export in M25 (reading 1), with solver-side area-first (reading 2)
   as a later milestone — or straight to reading 2?
3. **Zones:** is derivation-by-clustering wanted at all, or declared `zones:` only? (Derivation is what
   turns a loose bubble diagram into departments; declaration is more predictable.)
4. **Diagram sidecar:** positions kept per brief file as proposed, or embedded in the brief under an
   ignored key? (The sidecar keeps the brief clean; embedding keeps one file.)
5. **M27 stage c (raster/hand-drawn):** in scope at all, or parked like C3 until stages a–b are used?
6. **Mixed-use/podium fixtures:** which typology matters first — the gate fixtures in §2.5 are a proposal.
