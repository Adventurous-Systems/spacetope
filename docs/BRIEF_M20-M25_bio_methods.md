# SpaceTope — development brief M20–M25: spatial methods from protein folding and biology

**For:** the implementing developer, working in `github.com/Adventurous-Systems/spacetope`
**Owner:** Theo (Adventurous Systems) · **Written:** 20 Dec 2026 · **Base commit:** `main` @ `6a9fed1` (20 Oct 2026)
**Background:** the report "Spatial algorithms from protein folding and biology for SpaceTope". You do not need
to read it; everything you need is here.

Milestone numbers are provisional. M18 and M19 are already specified in the `steerable-grammar-transformer`
kit (`handoff/spacetope/M18.md`, `M19.md`); if those numbers or later ones are taken when you start, renumber
these and say so.

---

## 0. Read first, in this order

1. `README.md`, `STATUS.md` (where the engine stands, measured limits).
2. `docs/PLAN.md` §0 (the idea), §4.0 (gate infrastructure, scoreboard, iteration rule), §5 (decisions).
3. `docs/ALGORITHM_SURVEY.md` (what was already considered; do not re-propose it).
4. If present in this repo or next to it: `handoff/spacetope/M18.md` and `M19.md`. **Where they overlap with
   this brief (door rule, placement order, growth modes, units and copies, `derive`), they win.**
5. This brief, all of it, before writing code.

## 1. Goal

Add six capabilities to SpaceTope, each borrowed from a method that works in structural biology, each behind
a pytest gate, none of them changing what the engine already does by default:

| # | Milestone | Borrowed from | What SpaceTope gains |
|---|---|---|---|
| M20 | Pair relations | AlphaFold pair representation, Voronoi contact areas | One exact, symmetry-aware description of how every two spaces relate; the data contract for the space transformer |
| M21 | Space alphabet, similarity, splits | Foldseek 3Di, CAD-score, CATH splits | Fast search, de-duplication, clustering and leak-free train/test splits for the published dataset |
| M22 | Frontier pruning in the beam | Pocket2Mol frontier and focal atoms | The beam tries fewer hosts per step without losing verified options |
| M23 | Relation priors and frozen spaces in CP-SAT | trRosetta restraints, AlphaFold relaxation | CP-SAT can take predicted relations as soft objectives and hints, and can hold spaces fixed |
| M24 | Inpainting and connected orders | ProteinMPNN fixed positions, RFdiffusion motif scaffolding | "Freeze these rooms, re-solve the rest", on both engines; many valid growth orders per building for training |
| M25 | Network analysis | Residue networks, domain parsing, Gaussian network model, contact order, neighbourhood enrichment | Bottlenecks, zones, hinge spaces, growth locality and room-type statistics, reported but not ranked |

Optional, only on Theo's go-ahead: **M26 SpaceFill** (transplant verified parts, after AlphaFill) and four
one-off experiments (§12).

**Out of scope here:** the space transformer and its pair track (closed, in the `sgt` repo; Appendix A gives
the contract SpaceTope must serve); anything in M19's territory; any change to ranking.

---

## 2. The repository as it stands (verified at `6a9fed1`)

- Python `>=3.11,<3.12`. Pinned `topologicpy==0.9.71`, `topologic_core==8.0.0`. Other deps: networkx, ortools,
  shapely, scipy, numpy, pyyaml, plotly, trimesh. Dev extra: pytest, httpx, squarify, z3-solver, fastapi.
- `spacetope/learn/gnn.py` imports `torch` and `torch_geometric`, which are **not** declared dependencies (M6,
  parked). Do not add torch anywhere new.
- 250 tests, 63 fast. Gates are `tests/gates/test_m{N}.py` with markers `gate_m{N}` registered in
  `pyproject.toml`; `slow` marks anything that builds topologic geometry.
- Solvers work in **integer millimetres** on `spacetope.solve.grid.Box(x, y, z, w, l, h)`;
  `Placement = dict[str, Box]` (`spacetope/placement.py`). Metres only in briefs and geometry (`units.py`).
- The search layer never imports topologicpy. `tgraph.py` is the only module that imports `TGraph`.
  `preverify.py` is pure and may be imported by the search layer.

Hooks you will reuse:

| Where | What exists | Used by |
|---|---|---|
| `solve/grid.py` | `touches(a, b, side) -> (u, v)`, `contact_area(a, b, side) -> int` (mm²) | M20, M25 |
| `placement.py` | `_symmetries()` (the 8 plan symmetries as side relabellings), `side_graph()`, `topology_classes()` (labelled isomorphism under symmetry and identical-space swaps) | M20, M21 |
| `spacegraph.py` | `AssemblyGraph`, `Contact`, `signature()` | M20, M21 |
| `score.py` | `access_graph(brief, placement)` (door-width contacts + stacked cores), `analysis(r)`, `cheap_scores()`; `METRICS`, and `RANK_WEIGHTS` in `pipeline.py` | M20, M25 |
| `doors.py` | `plan_doors(brief, placement) -> (list[Door], problems)`; `Door(a, b, kind, level, side, …)` | M20 |
| `levels.py` | `level_height_mm(brief)` | M20 |
| `solve/beam.py` | `BeamParams`; `beam_search(…, spaces=, fixed=, normalise_output=, trace=, scorer=, batch_scorer=)`; `moves()` builds a `targets` list of host spaces before calling `_moves_to()` | M22, M24 |
| `solve/multilevel.py` | `beam_multilevel()` passes shafts to each level as `fixed` | M24 |
| `solve/cpsat.py` | `CpsatParams`; `solve_cpsat(…, hint=)` already calls `AddHint` on x, y, w, l, rot and stacking literals; `_touch_literal(m, a, b, side, need, name)`; symmetry breaking over groups of identical spaces | M23, M24 |
| `learn/dataset.py` | `placement_row()`, `rows_from_programme()`, `check_row()`, `write_rows()`, `read_rows()` | M20, M21, M24 |
| `programme.py` | four programmes: `office`, `secondary_school`, `clinic`, `housing`; `sample(name, seed)` | all corpus work |
| CLI | `spacetope generate\|realise\|floors\|export\|programme`; `programme NAME --seeds 0-99 --dataset rows.jsonl` | M21 |
| `bench.py` | scoreboard over fixtures × seeds 0–4; history in `bench/history/` | all gates |

Fixtures: `three_rooms`, `eight_rooms_corridor`, `two_levels_stair`, `three_levels_core`, `house_ground`,
`gallery_rich`, `office_30`, `clinic`, `hotel_floor`, `apartments_four_levels`, `school_l_corridor`,
`school_three_levels`, `school_wing`, `small_hospital`; placed: `fixtures/placed/three_rooms.json`,
`eight_rooms_corridor.json`.

---

## 3. Setup and commands

```bash
git clone https://github.com/Adventurous-Systems/spacetope && cd spacetope
python3.11 -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
pytest -m "not slow"                 # 63 fast tests, must stay green
pytest                               # all 250, slow ones build geometry
pytest -m gate_m17                   # one gate
python bench.py --out bench/scoreboard.csv
spacetope programme clinic --seeds 0-99 --dataset /tmp/clinic.jsonl
```

Tested platforms: macOS on Apple Silicon (the hub machine) and Linux x86-64. Before the first milestone, run
the full suite once and record the baseline (pass count, wall time, scoreboard) in your first report.

### Corpus cache for gates

Gates that need a corpus must not generate one inline (rows come at about 5,500 an hour). Add
`spacetope/learn/corpus.py` with:

```bash
python -m spacetope.learn.corpus build --rows 1000 --out .cache/corpus/tier0_1k.jsonl   # beam, 4 programmes, fixed seeds
```

Gate tests read `.cache/corpus/tier0_1k.jsonl` and `pytest.skip` with that exact command in the message when it
is missing. Add `.cache/` to `.gitignore`. Spread rows evenly across the four programmes; record the seeds used.

---

## 4. House rules

1. **Licence and sign-off.** SpaceTope is AGPL-3.0-or-later or commercial (`COMMERCIAL.md`). Every commit:
   `git commit -s` under Theo's identity as configured. Do not edit `CONTRIBUTORS.md`. Do not copy code from
   other projects; implementing a published algorithm from its paper is fine (cite it in the docstring).
2. **No new required dependencies.** numpy, scipy, networkx and ortools cover everything here. Anything else:
   ask Theo first.
3. **Defaults unchanged.** Every new parameter defaults to off. `METRICS`, `RANK_WEIGHTS`, the door rule, the
   placement order, brief validation and existing gate thresholds do not change. New measures go into
   `analysis()` output, never into ranking.
4. **Layering.** New modules in this brief are pure Python unless stated. Only realise/verify-side code may
   touch topologicpy.
5. **Integers.** Solvers and relations stay in integer mm. No floats in anything that decides contact.
6. **Determinism.** Seeded `random.Random` everywhere. CP-SAT is not seed-deterministic: gate assertions on
   CP-SAT must hold for any valid solution, and comparisons use medians over seeds at equal time budgets.
7. **Gates.** Each milestone adds `tests/gates/test_m{N}.py` with marker `gate_m{N}` registered in
   `pyproject.toml`, one test per gate line below. Mark kernel-using tests `slow`. Thresholds marked
   *provisional* may be revised once measured: record the measured value and the reason in `docs/PLAN.md` §5
   before changing one.
8. **Iteration rule** (PLAN §4.0): when a gate line fails, measure what it names, fix, rerun; at most 3 rounds
   per line. Then stop, write the number and the options considered into PLAN §5, and report. A failed gate is
   a result, as M6 and M16 were.
9. **Per milestone:** a branch `m{N}-<slug>`, a PR to `main`, `bench/history/<date>_m{N}.csv`, a PLAN §5
   decisions row, a `STATUS.md` update. Never push to `main` directly.
10. **Ask Theo before:** adding a dependency, publishing or uploading any corpus, changing a fixture, touching
    M19's territory, or starting M26 or any §12 experiment.

---

## 5. M20 — Pair relations

**Why.** AlphaFold reasons over an N × N pair representation and keeps it consistent with triangle updates;
Voronoi-based tools weight contacts by shared-face area. SpaceTope has exact boxes, so it can compute both
exactly. This is also the label set the space transformer's pair track will learn from (Appendix A).

**New module `spacetope/pairs.py`** (pure):

```python
HOPS_MAX = 8
ALLEN = ("before", "meets", "overlaps", "starts", "during", "finishes", "equals",
         "finished_by", "contains", "started_by", "overlapped_by", "met_by", "after")   # index 0..12
# inverse (swap a and b): 12 - k.  REVERSE (reflect the axis): see gate line 2.

@dataclass(frozen=True)
class PairRel:
    a: str; b: str        # canonical: a < b by name
    side: str | None      # side of a that touches b ("+x", "-x", "+y", "-y", "floor", "ceiling"), None if no contact
    area_mm2: int         # shared-face area (contact_area), 0 if none
    door: bool            # a door is planned between a and b (plan_doors; see below)
    dz: int               # level(b) - level(a), levels from z // level_height_mm(brief) (lowest level for shafts)
    rx: int; ry: int      # Allen relation of a's x-interval to b's, and of the y-intervals (index into ALLEN)
    hops: int             # shortest path a→b on score.access_graph, capped at HOPS_MAX; -1 if unreachable

def allen(a0: int, a1: int, b0: int, b1: int) -> int: ...
def pair_relations(brief, placement, doors=None) -> list[PairRel]          # all N(N-1)/2 pairs
def pair_tensor(brief, placement, order: list[str]) -> dict[str, np.ndarray]  # N×N int arrays per channel, both directions
def transform(placement, sym: int) -> Placement                             # apply plan symmetry 0..7, re-normalise to origin
def side_map(sym: int) -> dict[str, str]                                    # same order as placement._symmetries()
def violations(brief, rels) -> list[str]                                    # Allen path-consistency over all triples, per axis
```

- `door`: from `plan_doors(brief, placement)` when the brief has a circulation section; otherwise an
  `access_graph` edge. Record which source was used in the row.
- `pair_tensor` fills both (i, j) and (j, i): side is mirrored with `OPPOSITE`, Allen with its inverse
  (`12 - k`), `dz` negated. Channels: `side` (0 = none, 1..6), `area_bin` (0 = none, then log2 bins of m²,
  8 bins), `door`, `dz` (clipped to ±3), `rx`, `ry`, `hops` (0..8, 9 = unreachable). For a **partial**
  placement, pairs involving an unplaced space get the value `MASK = -1` in every channel.
- `violations()` implements Allen's composition table on each axis (path consistency over every triple).
  Integer boxes always pass. The function exists to check **predicted** relations (M23, Appendix A).
- **Dataset rows.** Everything except doors can be derived from the placement, so rows grow by two fields
  only: `contacts_area` (`[[a, b, side, area_mm2], …]` for touching pairs) and `doors`
  (`[[a, b, kind, side], …]`), plus `"pairs_version": 1`. Add a stable `row_id`: the first 16 hex characters of
  sha1 over the canonical JSON of `brief` and `signature`. Old rows without these fields must still load.

**Gate `gate_m20`:**

1. Every relation is the inverse of its reverse: opposite side, `12 - rx`, `12 - ry`, `-dz`; same area, door
   and hops. All fixtures × beam × seeds 0–4.
2. For every one of the 8 symmetries, relations of `transform(p, s)` equal the relations of `p` with sides
   mapped by `side_map(s)`, `rx`/`ry` swapped for 90° and 270° turns, and an axis that is reflected mapped by
   `REVERSE` (before↔after, meets↔met_by, overlaps↔overlapped_by, starts↔finishes, started_by↔finished_by;
   during, contains and equals unchanged; note this is **not** the Allen inverse `12 - k`). Area, door, dz and
   hops unchanged. Same placements as line 1.
3. *(slow)* Contact areas match the kernel: for `three_rooms`, `eight_rooms_corridor`, `two_levels_stair` and
   `school_three_levels`, the realised shared-face area per pair equals `area_mm2` within 1 mm².
4. `hops` equals `nx.shortest_path_length` on `score.access_graph` for every pair (capped, −1 if no path).
5. `violations()` is empty on every generated placement, and catches 200 of 200 planted corruptions (one
   pair's `rx` or `ry` replaced by an incompatible relation).
6. `pair_relations` on a 64-space placement runs in ≤ 100 ms on the hub machine *(provisional; record the
   number)*.
7. `check_row` passes on new rows; `read_rows` loads a pre-M20 row file without error.

**Effort:** 3–5 days.

---

## 6. M21 — Space alphabet, similarity, clustering and splits

**Why.** Foldseek turns each residue's relation to its neighbour into one of 20 letters, so structures can be
searched with sequence tools; CAD-score compares two structures by their contact areas; protein models are
split by fold class, not at random, so test sets are new. SpaceTope's dataset is meant to be published and
used by others, so it needs the same three things.

**New modules** `spacetope/alphabet.py`, `spacetope/similarity.py`, `spacetope/learn/splits.py`; CLI
`spacetope corpus index|search|cluster|split|enrich ROWS.jsonl` (`enrich` arrives in M25).

**Alphabet v1 (hand-defined, versioned; no learning in this milestone).** One letter per space, a tuple of:

| Component | Values |
|---|---|
| role | room, corridor, stair, elevator, void (from `Space.program`) |
| size class | floor area < 10, 10–25, 25–60, > 60 m² |
| horizontal contacts | 0–1, 2, 3, ≥ 4 |
| largest contact on | long side, short side, none |

Encode each tuple as one character of a fixed 240-symbol table (store the table in the module; version it as
`ALPHABET_VERSION = 1`). Substitution score between two letters: role equal +3, size class equal +2 (±1 class
+1), contact bucket equal +1, largest-side equal +1.

**Serialisation.** A building becomes one string per level, bottom-up, joined by `|`. Within a level: BFS over
`access_graph` from the level's stair (else the largest corridor, else the largest space); neighbours visited
in order of (letter, then position after canonicalising the plan). Canonical form: compute the string under
all 8 symmetries (`pairs.transform`) and keep the lexicographically smallest.

**Similarity.**

- `contact_score(brief, p, q) -> float`, for two placements of the **same** brief, after CAD-score:
  `1 - Σ_ij |A_p(i,j) - A_q(i,j)| / Σ_ij max(A_p(i,j), A_q(i,j))`, over pairs touching in either. Areas do not
  depend on orientation, so no symmetry search is needed. Identical spaces (same program and size) may swap:
  maximise over swaps within each group exactly up to group size 6, greedily (Hungarian on contact-area
  profiles) above that.
- `align(s, t) -> float`: Smith–Waterman local alignment with the substitution scores above, gap open −3,
  extend −1, normalised by `min(self(s), self(t))` to [0, 1]. Levels align as one string with `|` scoring
  +2 against `|` and −5 against a letter.
- `index`: inverted index of 3-mers; candidates must share ≥ 2 k-mers before alignment (the Foldseek/MMseqs
  prefilter).

**Clustering and splits.**

- Greedy clustering: sort rows by string length, longest first; each unassigned row becomes a representative
  and takes every unassigned row with `align ≥ τ` (default 0.8). Report cluster counts at τ = 0.6, 0.7, 0.8, 0.9.
- `split(rows, hold_out=("housing",), fractions=(0.8, 0.1, 0.1), seed=0)`: whole clusters go to train,
  validation or test; held-out programmes go only to a separate `test_ood`. Output `splits.json` mapping
  `row_id → split`, with the τ, alphabet version and seed used.

**Gate `gate_m21`:**

1. A placement scores 1.0 against itself on `contact_score` and `align`.
2. All 8 symmetries of a placement give the identical canonical string (fixtures × beam × seeds 0–4).
3. Placements in the same `topology_classes()` class give the same canonical string in ≥ 95 % of pairs
   *(provisional; list every miss in the report)*.
4. No cluster spans two splits; held-out programmes appear only in `test_ood`; `splits.json` is identical
   across two runs with the same seed.
5. Retrieval on the 1k corpus: for 200 query rows, the best hit other than the query itself is from the same
   programme in ≥ 90 % of queries *(provisional)*.
6. Indexing 1,000 rows takes ≤ 60 s; median query ≤ 50 ms *(provisional; record both)*.

**Report:** near-duplicate rate at τ = 0.9 in the 1k corpus, cluster-size histogram, and how many distinct
`topology_classes` collapse to one string.

**Effort:** 1–2 weeks. **Depends on:** M20 (`transform`, `row_id`).

---

## 7. M22 — Frontier pruning in the beam

**Why.** Pocket2Mol grows a molecule by first predicting which atoms are still frontiers, then placing the
next atom next to one of them. The beam today tries every placed space as a host (`targets` in `moves()`).
M6 tried to learn a whole-state scorer and never beat the hand-tuned beam; this milestone learns something
smaller: which hosts are worth trying.

**Labels.** For each verified placement in the 1k corpus and the beam's placement order (`order_spaces` +
`pair_adjacent` with the row's seed; per level with seed + 100·k on multi-level briefs, as `beam_multilevel`
does): at step t, a placed space h is a **frontier** if some space placed after
step t has a door-width horizontal contact with h in the final placement (same test as `access_graph`).

**Features per (h, t)**, all integers or small floats: role of h; free horizontal wall length of h at step t
(mm, from `touches` against placed boxes); remaining required partners of h; remaining spaces as a fraction;
h's level; h's contact count so far; whether h is a corridor that `tight_corridors` marked tight.

**New module `spacetope/learn/frontier.py`** (numpy only): logistic regression with L2, fitted by
`scipy.optimize.minimize` (L-BFGS); `fit(rows) -> FrontierModel`; `FrontierModel.save/load` as JSON
(weights, feature names, version); `FrontierModel.prob(features) -> np.ndarray`.

**Hook.** `BeamParams.host_filter: Callable | None = None` and `BeamParams.host_keep: int = 0`. In `moves()`,
when both are set, keep the `host_keep` hosts with the highest probability, **always** keeping required
partners when `restrict` is true. The fallbacks after an empty result stay as they are.

**Gate `gate_m22`** (train on corpus seeds disjoint from test seeds; test on `school_three_levels`,
`small_hospital`, `office_30`, `clinic` and 20 programme seeds per family):

1. Every brief with ≥ 1 verified option at baseline still has ≥ 1 with the filter on.
2. Mean adjacency ≥ baseline − 0.01.
3. Candidate states evaluated (count them via `trace`) ≤ 0.6 × baseline *(provisional)*.
4. With `host_filter=None`, scoreboard columns are identical to baseline on bench fixtures and seeds.

**Report:** the precision–recall of the frontier classifier, the `host_keep` sweep (2, 3, 4, 6), and wall time.

**Effort:** 1 week. **Independent** of M20/M21 except for the corpus cache.

---

## 8. M23 — Relation priors and frozen spaces in CP-SAT

**Why.** trRosetta predicts every pairwise distance and orientation, then lets an exact minimiser build the
structure under those restraints; AlphaFold lets its network violate geometry and restores it with a final
relaxation. SpaceTope already has the exact half. This milestone gives CP-SAT a way to take predicted relations,
and adds the freeze mode noted as missing in the TPY generator plan ("freeze these rooms, re-solve the rest").

**Changes in `solve/cpsat.py`:**

```python
@dataclass
class CpsatParams:
    ...
    frozen: dict[str, dict] | None = None        # name -> Box.to_dict(); held exactly
    relation_prior: list[list] | None = None     # [[a, b, side, weight], ...]; side of a facing b
    w_prior: int = 2000                          # objective reward per unit weight when the touch literal holds
    hint_prior: bool = False                     # AddHint(touch literal, 1) for each prior with weight > 0.5
```

- **Frozen.** Fix x, y, z, w, l and rot of each frozen space with equalities. Exclude frozen spaces from the
  symmetry-breaking groups (a frozen space can contradict an ordering constraint). If the rest cannot be
  placed, return no solutions and say why; never return a solution that moved a frozen space.
- **Priors.** For each `[a, b, side, weight]`, reuse `_touch_literal` for that side and add
  `w_prior * weight` to the reward. Priors are soft: they never constrain.
- **Sources of priors** (`spacetope/learn/priors.py`):
  1. `oracle_prior(brief, placement)`: from a verified placement of the same brief (M20 relations), weight 1.0
     for each touching pair. This measures the ceiling.
  2. `corpus_prior(rows, brief)`: P(a touches b on a long or short side | role pair, size classes, programme),
     counted from the corpus with Laplace smoothing (α = 1); keep the top 3 per space; weight = probability.
  3. Learned priors come later from the `sgt` repo in the same `[[a, b, side, weight], …]` format. Write the
     format into `docs/PROGRAMMES.md` or a new `docs/PRIORS.md`.

**Gate `gate_m23`** (4 programme families × 10 seeds; same time budget per comparison; medians):

1. Frozen: on 50 verified rows, freeze all but 1, 3 and 5 spaces; every returned placement keeps every frozen
   box identical; a solution is found in ≥ 90 % of cases at k = 1 *(provisional)*.
2. Oracle prior: median time to first verified option ≤ 0.5 × cold start, adjacency not lower.
3. Corpus prior: verified options per minute ≥ cold start, adjacency ≥ cold start − 0.01. Report time to first.
4. Gates M4, M7 (cpsat), M11 and M13 still green with all new parameters at their defaults.

**Effort:** 2 weeks. **Depends on:** M20.

---

## 9. M24 — Inpainting and connected orders

**Why.** ProteinMPNN decodes in a random order, which lets it skip fixed positions and decode tied ones together;
RFdiffusion holds a motif fixed and generates the scaffold around it. For SpaceTope this is the architect's
edit: keep what is good, re-solve a region. The same idea gives the transformer many valid growth orders per
building instead of one.

**New module `spacetope/inpaint.py`:**

```python
def free_region(brief, placement, k: int, rng, connected: bool = True) -> set[str]
    # k spaces forming a connected subgraph of access_graph; never a shaft unless k covers its whole stack
def inpaint(brief, placement, free: set[str], engine: str = "beam", seed: int = 0,
            params: dict | None = None) -> list[Placement]
    # beam: per level, beam_search(spaces=<free on that level>, fixed=<everything else on that level + shafts>,
    #       normalise_output=False)   <- required, or frozen boxes shift
    # cpsat: CpsatParams(frozen=<everything not free>, hint=<the original placement>)
    # every result goes through preverify; return only those that pass
def orders(brief, placement, n: int, rng, seed_space: str | None = None) -> list[list[str]]
    # random connected growth over the contact graph (horizontal contacts with door width, plus vertical
    # contacts between stacked cores): each prefix is connected and each new space shares a face with a placed one
```

- Rows gain an optional `orders` field (`--orders N` on `spacetope programme … --dataset`). If M19's
  `derive(brief, placement)` exists by then, also emit a move sequence per order through it; if not, names only.
- **Ties (copies) are out of scope here.** M19 part C defines units and copies; when it lands, `inpaint` should
  accept its unit records rather than a second representation.

**Gate `gate_m24`:**

1. Frozen boxes are identical in 100 % of returned placements, both engines.
2. Over 100 verified corpus rows, freeing k = 1, 3, 5 connected spaces yields ≥ 1 verified placement in
   ≥ 95 %, 90 %, 80 % of cases *(provisional; record per engine)*.
3. Locality: contacts change only on pairs that include a freed space.
4. Every emitted order is connected with face contact at each step; `orders(…, n)` is deterministic for a
   given rng seed and returns n distinct orders whenever the contact graph allows that many.
5. *(slow)* A sample of 20 inpainted placements passes `verify`.

**Report:** success and seconds per regrow by k and engine; how many topology classes the k = 5 regrows reach.

**Effort:** 2–3 weeks. **Depends on:** M23 for the CP-SAT path; the beam path can start after M20.

---

## 10. M25 — Network analysis

**Why.** Biology reads structure off contact networks: residues on most shortest paths carry long-range
signals; domains are where the contact graph cuts most cheaply; the slow modes of a spring network show hinges;
contact order says how local a fold's contacts are; spatial omics tests which cell types touch more than
chance. Each has a direct building reading.

**New module `spacetope/network.py`** (pure; networkx, numpy, scipy). Add its output to `score.analysis()`
under a `network` key. **Not** to `METRICS` or ranking.

| Function | Method | Building reading |
|---|---|---|
| `bottlenecks(brief, p)` | node and edge betweenness on `access_graph`; articulation points; bridges | circulation chokepoints and single points of failure |
| `zones(brief, p, max_parts=6)` | recursive Stoer–Wagner minimum cut (`nx.stoer_wagner`) on the contact graph weighted by shared area, door contacts × 4; stop when cut weight ÷ smaller side's internal weight > 0.25 *(provisional)*; Fiedler-vector split as a second method | zones, compartments, phases |
| `hinges(brief, p, modes=3)` | Gaussian network model: Kirchhoff Γ = D − A with A = shared area (m²); `scipy.linalg.eigh`; per-space mobility Σₖ uₖ²/λₖ over the slowest non-zero modes; hinge = spaces where mode 1 changes sign | where a plan could split or flex; an adaptability descriptor |
| `contact_order(p, order)` | (1 / (L·N)) Σ over touching pairs of the gap between their positions in `order`; L = spaces, N = contacts | how local a growth order is: corridor-first versus coalescing |
| `enrichment(rows, by="programme", n_perm=1000, seed=0)` | role-pair contact counts against permutations of role labels within each placement; z-scores | room types that touch more than chance, per programme; compare the corpus with real plans (ModRes) |

CLI: `spacetope corpus enrich ROWS.jsonl --by programme --out enrich.json`.

**Gate `gate_m25`** (synthetic placements built in the test, no new fixture files):

1. Two clusters of four rooms joined through one corridor: `zones` cuts at the join; `bottlenecks` names the
   joining spaces; the join is an articulation point.
2. A straight chain of 7 equal rooms: mode 1 of `hinges` changes sign at the middle room.
3. `contact_order` on a 3-space hand example matches the formula; a corridor-first order on
   `eight_rooms_corridor` scores lower than a scattered order.
4. `enrichment`: a synthetic corpus where kitchen always touches dining gives z > 5 for that pair; a
   label-shuffled corpus gives |z| < 3 for ≥ 95 % of pairs.
5. Ranking unchanged: scoreboard ranking columns identical on bench fixtures and seeds.

**Effort:** 1 week. **Depends on:** M20 (areas); M24 for `orders` in `contact_order` (until then, use the
beam's own order).

---

## 11. Order of work

```
M20 pair relations ──┬─> M21 alphabet, similarity, splits
                     ├─> M23 priors + frozen (CP-SAT) ──> M24 inpainting, orders
                     └─> M25 network analysis
M22 frontier pruning   (independent; needs only the corpus cache)
```

Suggested sequence: corpus cache → M20 → M22 (in parallel if convenient) → M21 → M23 → M24 → M25.
Total about 8–10 weeks of effort. Report at the end of each milestone (§13); do not start the next one before
Theo has seen the report for the current one, unless he says otherwise.

---

## 12. Optional, only on Theo's go-ahead

### M26 — SpaceFill (after AlphaFill)

AlphaFill copies ligands into predicted structures from close relatives: sequence search, global
superposition, local superposition on the backbone within 6 Å, a duplicate rule (same compound within 3.5 Å),
and a JSON provenance record per transplant. SpaceFill would do the same with verified parts:

- `extract_parts(rows, spec)`: a part spec (YAML) names member roles, e.g. stair + elevator + lobby corridor
  segment; each part is stored relative to its own origin with its **ring** (spaces touching it) as an
  alphabet string (M21).
- `transplant(brief, p, part, site)`: try the 8 symmetries × grid offsets (100 mm steps within a window);
  fit = mean |Δ| between the part's ring wall planes and the site's, in mm; skip if an equal part already sits
  there; accept below a threshold, then `preverify` and `verify`.
- Provenance per transplant: `{source_row_id, part_id, symmetry, offset_mm, fit_mm, verify}`, compatible with
  the TopologicPy provenance work.
- Gate idea: a stair-and-lift core transplanted across 100 school rows; report the verify rate; every
  provenance record resolves to its source row.

### Experiments (not gated; `docs/experiments/2026-12-*.py`; ≤ 2 days each; stop if nothing is gained)

| ID | Method | Test on | Measure |
|---|---|---|---|
| E-CPM | Cellular Potts on a 300 mm lattice, one level: energy = Σ adhesion J(type, type) over unlike neighbours + λ Σ (area − target)²; J low for required pairs; Metropolis; bounding boxes as a CP-SAT hint | M19's tenement and flat-round-a-hall briefs, if available; else `house_ground` | verified rate and time against cold-start `cpsat` |
| E-T1 | Vertex-model T1 as an edit: free the four spaces round a junction (M24) and solve with a prior that swaps which pair shares the wall (M23) | `eight_rooms_corridor`, `office_30` | success, locality |
| E-SCA | Space colonisation: attraction points at rough room centroids (from `treemap`), corridor skeleton grown from the stair, kill distance = half a room depth; skeleton as fixed corridor boxes for the beam | three or four flats per landing | verified rate |
| E-PHY | Physarum (Tero et al. 2010) on a grid of candidate corridor segments: conductance grows with flow; keep loops where flow is high | `school_wing`, `small_hospital` | independent routes (`vertical_routes`) against circulation area |

---

## 13. Report back at the end of each milestone

```markdown
## M{N} report — <date>
- Branch / PR:
- Gate: <passed lines> / <total>; failed lines with measured value and rounds used
- Scoreboard diff against the previous history file (table)
- Numbers the brief asked for (table)
- Decisions row added to PLAN §5 (paste it)
- Thresholds changed, with the measurement behind each
- Surprises, and anything that touches M18/M19
- What you would do next, and what you need from Theo
```

---

## Appendix A — Contract for the space transformer's pair track (built in `sgt`, not here)

SpaceTope is the open engine; the model stays closed in `steerable-grammar-transformer` (package `sgt`).
SpaceTope provides, from M20 and M24:

- `pairs.pair_tensor(brief, placement, order)` for full and partial placements (MASK = −1 for unplaced).
- `pairs.transform(placement, sym)` for the 8 plan symmetries (data augmentation; no SE(3) machinery is needed
  because buildings have gravity and a grid).
- `pairs.violations()` to check relations a model predicts.
- `inpaint.orders()` (and M19's `derive`) for training on many connected growth orders per building.
- `learn/priors.py` format for predicted relations going back into CP-SAT.

In `sgt` (for reference only): a pair embedding per space pair summed from the M20 channels; triangle
multiplicative updates, outgoing and incoming, without triangle attention (Pairmixer, 2025); the pair vector
projected to a per-head bias on attention between tokens of those two spaces (entity ids map tokens to spaces);
door-graph distance as a Graphormer-style bias; linear probes from pair vectors to `hops` and `side` to measure
whether the space graph is encoded in the token space; an ablation on the 0.34 M toy grammar with and without
the pair track.

## Appendix B — Sources for the methods

- AlphaFold 2: Jumper et al., Nature 596 (2021). AlphaFold 3: Abramson et al., Nature 630 (2024).
  Pairmixer: arXiv 2510.18870.
- Pocket2Mol: Peng et al., ICML 2022, arXiv 2205.07249. Pocket Crafter: Shen et al., J Cheminform 16:33 (2024).
- AlphaFill: Hekkelman et al., Nature Methods 20 (2023).
- ProteinMPNN: Dauparas et al., Science (2022). RFdiffusion: Watson et al., Nature (2023).
- trRosetta: Yang et al., PNAS 117 (2020).
- Foldseek: van Kempen et al., Nature Biotechnology (2023). VoroMQA and CAD-score: Olechnovič and Venclovas.
- Graphormer: Ying et al., NeurIPS 2021. Allen's interval algebra: Allen, CACM 26 (1983).
- DomainParser: Xu, Xu and Gabow, Bioinformatics 16 (2000). Residue networks: del Sol et al., Mol Syst Biol (2006).
- Gaussian network model: Bahar, Atilgan and Erman (1997). Contact order: Plaxco, Simons and Baker, J Mol Biol 277 (1998).
- Squidpy (neighbourhood enrichment): Palla et al., Nature Methods (2022).
- Cellular Potts / CompuCell3D: Swat et al. Vertex models and T1: Spencer, Jabeen and Lubensky.
- Space colonisation: Runions, Lane and Prusinkiewicz (2007). Physarum networks: Tero et al., Science 327 (2010).
