# Integrated plan: growth, networks, doors and biological methods (M30–M38)

Written 2026-12-20. Replaces three separate proposals with one sequence:

| Source file | What it proposes | Written as |
|---|---|---|
| `docs/M30.md` | Door-graph access, ways of growing, units and copies, a programme library, `derive` | M30 A–E |
| `docs/M31.md` | Circulation networks, doors and openings as designed elements, graded scores, kernel and step-environment fixes | M31 A–G |
| `docs/BRIEF_M20-M25_bio_methods.md` | Pair relations, alphabet and splits, frontier pruning, CP-SAT priors and frozen spaces, inpainting, network analysis | **renumbered M32–M37** here; SpaceFill M26 becomes M38 |

This file is a plan, not a spec. The three source files stay the specifications for their parts; where this file
and a source file disagree, **this file wins** (§3 lists every disagreement and how it was settled). Nothing here
changes `docs/PLAN.md`; §8 gives the rows to add when Theo approves.

**Assumption to confirm.** The request named "M31, M32 and the BRIEF M20–M25". The tree holds `M30.md`, `M31.md`
and the brief; there is no M32 file. I treated the three as M30, M31 and the brief. If a fourth proposal exists, send it and §3 gets
another column.

---

## 1. Numbering

The brief was written against `main` at `6a9fed1` and numbered its milestones M20–M25 "provisionally". Those
numbers are taken on `m25-field` (M19–M21 affinity and site, M25–M29 field and volume; M22–M24 reserved for curves
in PLAN §4.10). M30 and M31 were already renumbered for the same reason. The brief's own rule is "renumber and say
so", so:

| Brief | Now | Branch name (suggested) | Gate |
|---|---|---|---|
| M20 Pair relations | **M32** | `m32-pairs` | `gate_m32` |
| M21 Alphabet, similarity, splits | **M33** | `m33-alphabet` | `gate_m33` |
| M22 Frontier pruning | **M34** | `m34-frontier` | `gate_m34` |
| M23 Relation priors and frozen spaces | **M35** | `m35-priors-frozen` | `gate_m35` |
| M24 Inpainting and connected orders | **M36** | `m36-inpaint` | `gate_m36` |
| M25 Network analysis | **M37** | `m37-structure` | `gate_m37` |
| M26 SpaceFill (optional) | **M38** | `m38-spacefill` | not planned |

The brief's references to "M18 / M19 win on overlap" read as **M18 and M30** here. Inside the brief's text,
translate its numbers with this table before reading any gate line.

## 2. Where the code stands (checked 2026-12-20)

```
m9-stretch ─ … ─ m25-field (M19–M21, M25–M29) ─ m18-step-tracer (M18 done, gate 39/39)
                                                        └─ m30e-derive (M30 part E: derive, beam-then-cpsat fallback)
```

- `m25-field` is the base the M30 text names. `m18-step-tracer` adds `spacetope/step.py` (`StepEnv`, the legal
  moves per step) and `tests/gates/test_m18.py`. `origin/m30e-derive` adds `derive` and the fallback order, with
  `tests/gates/test_m30.py`.
- **M30 parts A–D are not in the tree.** Only part E is built. Door-graph access, `grow`, units, copies and the
  twelve programmes are all still to do.
- The working branch now (`paper-experiments`) comes from `m9-stretch` and has none of M19–M29, M18 or M30 E.
  Every milestone below branches from `m30e-derive` (or from `main` after the three branches above are merged;
  see decision 3 in §9).
- The brief's measured numbers (250 tests, 63 fast) belong to `6a9fed1`. The M30 and M31 measurements were taken
  on `m9-stretch` and on the transformer repository. All of them are re-run in Wave 0 before anything is built.

## 3. Where the three proposals overlap or collide, and how it is settled

| # | Collision | Settled by |
|---|---|---|
| 1 | **What counts as a door and as access.** The brief's `door`/`hops` (M32) read `plan_doors` and `access_graph`, which assume "every room has one door to a corridor". M30 A replaces that with door pairs and `through` spaces; M31 C adds link kinds (`door`, `wide`, `open`, `none`) and several doors per room. | M32 is split. **M32a** (side, area, Allen relations, `dz`, symmetries, `violations`) depends on geometry only and starts now. **M32b** (`door`, `hops`, a new `link` channel) is built after M30 A and reads the door graph M30 A defines. Rows carry `pairs_version: 1` until M31 C lands, then `2` (adds link kind and door count). The brief's channel list gains `link`. |
| 2 | **Network measures.** M31 D3 defines `corridor_share`, `linearity`, `branching`, `rings`, `depth`, `through_rooms`. The brief's M25 (now M37) defines betweenness, articulation points, minimum-cut zones, Gaussian-network hinges, contact order and enrichment. Two modules called `network.py` would clash. | One module, `spacetope/network.py`, created by **M31 D3**, and extended by M37. `analysis["network"]` has two sub-keys: `circulation` (M31: what shape the circulation is) and `structure` (M37: where it is fragile, where it splits). Neither goes into `METRICS` or ranking. `depth` (M31) and `contact_order` (M37) share one door-graph walk. |
| 3 | **Order of growth.** M31 F4 makes "which space next" an optional decision in `StepEnv`. The brief's M24 (now M36) generates many connected growth orders. M30 E has `derive`, which finds one order that rebuilds a placement. | M36 `orders()` is defined on the **link graph** (M30 A door pairs, M31 links), not on `access_graph` alone, and **every emitted order must replay in `StepEnv`** (a new gate line). M31 F4 is built **after** M36's orders, and consumes them: the legal set in decision mode is the placeable spaces, the same set `orders()` walks. `derive` stays the way a stored layout enters the corpus; `orders()` multiplies a building into many sequences. |
| 4 | **Ties and copies.** The brief says "ties are out of scope; accept M19's unit records later". M30 C defines units and copies. | M36 `inpaint` accepts M30 C unit records from the start (M30 C is built before M36). Freeing one flat re-grows that unit and re-applies its copy operation; freeing a room inside a copy frees the same room in every copy, or the move is refused with a message. Added to the M36 gate. |
| 5 | **Both edit the CP-SAT access rule.** M31 E rewrites `solve/cpsat.py:421-439` (replace "every room touches a corridor" with door-graph access and link widths). The brief's M23 (now M35) adds `frozen`, `relation_prior`, `hint_prior` to `CpsatParams` and the model. | Serialised: **M31 E first, then M35**. M35's prior format becomes `[a, b, side, weight]` plus an optional fifth field, the link kind. M35's gate line "M4, M7 (cpsat), M11 and M13 still green at defaults" extends to the M30/M31 cpsat gates. |
| 6 | **Beam hosts.** M34 (frontier pruning) learns which placed spaces are worth attaching to. M30 B lets rooms attach to all four sides of a hub; M31 A–B adds turns, branches, `span` moves and two-host rooms. A classifier trained now would be trained on the corridor world (91 % of attaching moves have a corridor host, M31's table). | M34 moves to **after M31 B** and trains on the Tier 2 corpus. Features gain `passable`, `grow` mode, hub or network node, and the label's "door-width contact" reads the door graph. `span` moves are never filtered. |
| 7 | **Alphabet roles.** M33's alphabet uses `role` (room, corridor, stair, elevator, void) and starts its BFS "from the stair, else the largest corridor". Under `access: graph` the circulation is a hall, a landing or a ring. | **Alphabet v2** (written once, not patched later): the role component adds `passable` (through space) and `link kind` of the largest contact; the BFS start is the entry, then the stair or core, then the hub, then the largest corridor, then the largest space. M33 is built after M32b. `ALPHABET_VERSION = 2`; there is no v1. |
| 8 | **Copies make near-duplicates.** Mirrored and stacked units produce near-identical strings and pair tensors; M33's greedy clustering at τ = 0.8 would put whole tenement floors in one cluster and flats from the same building in different splits if clustering looked only at one flat. | M33 clusters **buildings, not units**, and its report adds the near-duplicate rate **with and without** copy-made rows. Held out in `test_ood`: one programme **and** one network kind (M31's `courtyard` suggestion). Added to the M33 gate. |
| 9 | **Row schema.** M30 records `access`, `grow`, order, `unit`, copy operations. M31 records links, door positions and swings, windows, network measures. The brief adds `contacts_area`, `doors`, `pairs_version`, `row_id`, `orders`. Three milestones editing `learn/dataset.py` separately will conflict. | One schema document, `docs/ROW_SCHEMA.md`, written in Wave 0, with one version number for the rows (`row_schema`). Every field is additive and optional; `read_rows` loads every older file. `row_id` (the brief's definition, sha1 of the brief and signature) is added first, in Wave 0, so every later change keeps stable ids. |
| 10 | **"Defaults unchanged" and "results unchanged".** The brief says new parameters default to off; M30 and M31 each have `test_results_unchanged`. | Same rule, one meaning: the `beam` scoreboard rows on every pre-existing fixture, seeds 0–4, are identical to the commit before the milestone. Each milestone saves `bench/history/<date>_m{N}.csv`. Anything behind `access: graph`, a `grow` value other than `corridor`, `units`, or a new parameter is exempt. |
| 11 | **New scores and ranking.** M31 D2 adds graded scores "recorded per option". The brief forbids any ranking change. | Recorded, **not ranked**, until Theo decides (decision 4 in §9). The brief's rule stands in the meantime. |
| 12 | **Corpus.** The brief's cache is 1,000 rows from four programmes, built before M32. M30 D adds twelve programmes; M31 G adds seven more. | Staged: **tier 0** (four programmes, 1k rows) in Wave 0 for M32 and M33 development; **tier 2** (the twelve plus M31's network programmes, plus the five existing) after M30 D and M31 G, for M33's final gate numbers, M34 and M35 oracle and corpus priors. Gate tests skip with the exact build command when their cache is missing, as the brief says. |
| 13 | **Experiments overlap networks.** The brief's E-SCA (space colonisation, a corridor skeleton from the stair) and E-PHY (Physarum, loops where flow is high) are ways to make circulation networks. M31 A needs a sampler for network shapes. | Both stay optional and are **reordered after M31 A**: they test whether a grown skeleton beats the sampler's declared kinds. E-CPM (Cellular Potts) stays aimed at M30's tenement briefs. E-T1 (vertex-model swap) waits for M36. |
| 14 | **SpaceFill (M38) and units.** Transplanting verified parts is close to what a copy already does inside one brief. | Not planned. Re-decide after M30 C is measured: if copies cover the repeated parts, M38 is dropped; if the corpus needs parts shared **across** briefs (a stair core into any school), it stays. |

## 4. Order of work

```mermaid
flowchart TD
  W0["Wave 0 · baseline: row_id and schema, tier-0 corpus, re-run measurements"]
  A["M30 A door graph"] --> B["M30 B ways of growing"]
  W0 --> A
  W0 --> P1["M32a pair geometry"]
  A --> P2["M32b door, hops, link"]
  P1 --> P2
  B --> C["M30 C units and copies"]
  B --> L["M31 C1–C2 door look-ahead"]
  L --> N["M31 A–B network, span moves"]
  N --> D["M31 C3–C7, D checks, windows, scores"]
  P2 --> AL["M33 alphabet v2, similarity, splits"]
  D --> AL
  C --> DL["M30 D programmes"]
  D --> G["M31 G network programmes"]
  DL --> T2["tier-2 corpus"]
  G --> T2
  N --> E["M31 E cpsat networks, offset moves"]
  E --> PR["M35 priors and frozen"]
  N --> FR["M34 frontier pruning"]
  T2 --> FR
  T2 --> PR
  C --> IN["M36 inpainting, orders"]
  P2 --> IN
  PR --> IN
  IN --> F4["M31 F4 order as a decision"]
  D --> ST["M37 structure analysis"]
  P2 --> ST
  IN --> ST
  T2 --> SGT["transformer repo: tokens, retrain, rollouts"]
  F4 --> SGT
```

| Wave | Work | Estimate | Notes |
|---|---|---|---|
| **0** | Baseline. Merge or stack the three branches (§2). Re-run the M30 prototype and the M31 measured table on `m30e-derive`. Add `row_id` and `docs/ROW_SCHEMA.md`. Build `spacetope/learn/corpus.py` and the tier-0 cache (1,000 rows, four programmes, seeds recorded). Measure M31 D2 and D3 on today's fixtures: this sets the *proposed* thresholds. Run every earlier gate once and record counts and wall time. | 3–5 days | Brief §3 and M31 "Order of work" 1. Numbers that do not reproduce are reported before anything is built. |
| **1** | **M30 A** door graph, **M30 B** ways of growing. In parallel, **M32a** pair geometry. | ≈ 2 weeks | The critical path starts here. M32a is pure Python on integer boxes and touches none of M30's files. |
| **2** | **M31 C1–C2** door look-ahead and kept reachability (largest expected gain per change). **M30 C** units and copies. **M32b** (door, hops, link channel). | ≈ 2.5 weeks | C1–C2 need M30 A and B. M32b needs A. Replay the 392 failing layouts (M31 C1) as soon as C1 exists. |
| **3** | **M31 A–B** networks and `span` moves; **M31 C3–C7, D** link kinds, door positions and swings, windows, voids, checks, graded scores and network measures (creates `network.py`); **M31 H** network choice, recipes and variety selection (§10, §11); canvas Circulation panel; `gate_choose` and `gate_rich` first run. **M33** alphabet v2, similarity, splits. | ≈ 7 weeks | M33 can run beside M31 once M32b is in; it re-indexes after D3 adds link kinds. |
| **4** | **M30 D** programmes (twelve), **M31 G** programmes (seven), tier-2 corpus. **M31 E** cpsat with networks and offset moves. | ≈ 3 weeks | Room lists are Theo's: ask before writing each programme. |
| **5** | **M34** frontier pruning. **M35** priors and frozen. | ≈ 3 weeks | M34 needs the tier-2 corpus and M31 B. M35 needs M31 E. Independent of each other. |
| **6** | **M36** inpainting and connected orders. **M31 F** (kernel worker lifetime, re-dimensioning map, verification cost, space order as decision, reasons for empty briefs). **M37** structure analysis. | ≈ 4 weeks | F1–F3 and F5 can be done any time; F4 after M36 orders. M37 `contact_order` uses M36 orders. |
| **7** | Transformer repository: token spec v0.4, new corpus, retrain or extend, rollout evaluation (M31 "Then, in this repository"). | outside spacetope | Needs Theo's approval of every new token (that repository's working rules). |

**Total.** (Add about 2 weeks for §10 and 2 for §11.) The three documents give about 5 weeks (M30), 10–11 weeks (M31, including M30 A–B), and 8–10 weeks
(the brief). The overlap of M30 A–B counted once, the sum is about **20–23 weeks** on one track. The critical path
is M30 A → B → M31 C1–C2 → A–B → C3–D → E → M35 → M36 ≈ **15–17 weeks**; M32, M33, M34, M37 and the programme
writing fit beside it. These are plan estimates from the source documents plus my sequencing, not measurements.

## 5. What each source document gains or loses by being merged

**M30** is unchanged in content. Added: its `derive` (part E, built) is the entry for stored layouts into the
tier-2 corpus; part C's unit records are the thing M36 `inpaint` accepts; part D's programmes feed tier 2.

**M31** is unchanged in content, with three scope notes. `network.py` is shared with M37 (collision 2). Part E's
`offset` share (about 33 % of `cpsat` derivations) is reported per programme; M36's CP-SAT inpainting reuses the
same `offset` alignment. F4 waits for M36 (collision 3).

**The brief** changes more:

- Numbers M20–M26 become M32–M38 (§1).
- M32 is split into M32a and M32b (collision 1).
- M33 uses alphabet v2 and clusters buildings (collisions 7, 8).
- M34 moves from "after M20, in parallel" to Wave 5.
- M35 follows M31 E (collision 5).
- M36 gains two gate lines: every order replays in `StepEnv`; unit-aware inpainting (collisions 3, 4).
- M37 shares its module and `analysis` key with M31 D3 (collision 2).
- Its base commit (`6a9fed1`, `main`) is replaced by `m30e-derive`; its test counts are re-measured in Wave 0.
- Its rule "ask before touching M19's territory" becomes "ask before touching M30 or M31 files outside the milestone
  you are on".

## 6. Gates and house rules (one set)

- One marker per milestone (`gate_m30` … `gate_m37`), one pytest module under `tests/gates/`, slow tests marked
  `slow`, run **one marker per process** (README).
- Every milestone: a branch, a `bench/history/<date>_m{N}.csv`, a PLAN §5 decisions row, a `STATUS.md` update, a
  report in the format of the brief §13. A milestone is done only when its gate and every earlier gate are green.
- **Iteration rule** (PLAN §4.0): a failing gate line gets at most three rounds of "measure what it names, fix,
  rerun". Then the number and the options considered go into PLAN §5 and the line is reported as failed. A failed
  gate is a result (M6, M16). Never lower a share to pass.
- Thresholds marked *proposed* or *provisional* are set after the Wave 0 baseline, frozen in a decision row, and
  not loosened afterwards. A threshold may be revised only after recording the measured value and the reason
  first.
- Defaults unchanged (collision 10). Integer millimetres in everything that decides contact. Seeded
  `random.Random`. CP-SAT gate lines hold for any valid solution and compare medians at equal budgets.
- No new required dependency (numpy, scipy, networkx, ortools only). Do not add torch. Ask first.
- Commits signed off (`git commit -s`); `CONTRIBUTORS.md` is not edited. Algorithms are implemented from their
  papers, never copied from other projects (licence: AGPL-3.0-or-later and commercial).
- The kernel flake on macOS 14.6 (M31 F1): until the worker-lifetime setting and the self-test exist, verification
  gates run with a worker lifetime of one brief.

## 7. Risks specific to the merged plan

| Risk | Why | Mitigation |
|---|---|---|
| Door model changes twice | M30 A first, M31 C later; M32b, M33 and the corpus rows depend on it | M32b reads one `link` abstraction from the start (kinds `door`, `none` only until C3); `pairs_version` and `row_schema` bump once at C3; alphabet v2 includes link kind from day one |
| `span` moves and look-ahead slow the beam | M31 B adds a move that touches two hosts; C1 checks free wall for links not yet made | Gate on per-option time as well as share verified; report beam seconds against Wave 0 baseline; the beam stays unchanged behind `access: graph` |
| 14.5 % of beam options already fail a check | M31 table | M31 C1–C2 targets it first; Wave 0 re-measures on `m30e-derive` before anything else |
| Corridor-only training data hides the learned parts' value | 91 % of moves have a corridor host | M34 and M35's corpus prior train on tier 2 only; tier-0 numbers are reported as development numbers, not gate numbers |
| The transformer's tokens change while its rows change | Token spec v0.3.1 has 70 spare ids; M30 and M31 together add several | One approval request listing every token (grow, entry, units, link kinds, `span`, `offset`, network kind) before the transformer repository's v0.4 |
| Three milestones in `learn/dataset.py` and `solve/cpsat.py` | Merge conflicts, silent behaviour changes | `ROW_SCHEMA.md` first; M31 E before M35; one branch per milestone, reviewed in order |
| Accessibility and egress values | M31 C3 and D1 propose widths and distances | Defaults are placeholders; `egress` stays off; nothing is claimed against Approved Document M or B until Theo confirms the values against the current text |

## 8. Rows to add to `docs/PLAN.md` when approved

Add a section **§4.12 Growth, networks and structure M30–M38 (planned 2026-12-20)** after §4.11:

| # | Milestone | Why now | Status |
|---|---|---|---|
| M30 | Ways of growing, door-graph access, units and a programme library | only rooms off one corridor per level verify reliably | planned 2026-12-01; part E built on `m30e-derive`; A–D open |
| M31 | Circulation networks, doors and openings | 91 % of attaching moves have a corridor host; every model failure is a door failure | planned 2026-12-20 |
| M32 | Pair relations (M32a geometry; M32b doors, hops, links) | one exact, symmetry-aware description of how two spaces relate | planned 2026-12-20 |
| M33 | Alphabet v2, similarity, clustering and splits | search, de-duplication and leak-free splits for a published dataset | planned 2026-12-20 |
| M34 | Frontier pruning in the beam | fewer hosts tried per step | planned 2026-12-20, after M31 B |
| M35 | Relation priors and frozen spaces in CP-SAT | predicted relations as soft objectives; "freeze these, re-solve the rest" | planned 2026-12-20, after M31 E |
| M36 | Inpainting and connected orders | the architect's edit; many growth orders per building | planned 2026-12-20 |
| M37 | Structure analysis (bottlenecks, zones, hinges, contact order, enrichment) | reported, not ranked | planned 2026-12-20 |
| M38 | SpaceFill: transplant verified parts | optional; re-decide after M30 C | not scheduled |

Add `gate_rich` (§10.3) and `gate_choose` (§11.6) to the M31 rows. Add to §5 one decisions row: *2026-12-20 — three proposals merged; the biological-methods brief renumbered
M20–M26 → M32–M38; collisions 1–14 settled as in `docs/INTEGRATED_PLAN_M30-M38.md` §3.* Add to §6 the open
questions of §9 below as they become blocking.

## 9. Decisions needed from Theo

1. **Is there a fourth proposal ("M32")?** I found `M30.md`, `M31.md` and the brief only.
2. **Renumbering.** M32–M38 for the brief's M20–M26 (§1). Alternatively, any other free block; M22–M24 are
   reserved for curves.
3. **Base and merge order.** Stack `m25-field` → `m18-step-tracer` → `m30e-derive` and branch from the top, or
   merge those three into `main` first. The branch called main in the git config is `m9-stretch`; `main` itself is
   a separate branch.
4. **Ranking and selection.** M31 D2 adds `daylight_graded`, `adjacency_graded`, `circulation_share`,
   `circulation_reach`: recorded only (this plan), or ranked once they spread layouts apart? And §10.2: for
   `access: graph` briefs, drop `circulation` as a ranking term in favour of a within-class comparison, with options
   chosen by one-per-circulation-class first? This is the change that most affects whether the architect sees variety.
5. **Door, window and egress values** (M31 C3, C6, D1): the widths, the glazing ratio, the distance limits. Which
   code and edition applies?
6. **Room lists** for the twelve M30 programmes and the seven M31 programmes (ask before each, as both documents say).
7. **Transformer token spec v0.4**: approve the combined list of new tokens (§7).
8. **M38 and the four experiments.** Go-ahead, drop, or decide after M30 C and M31 A.
9. **Wave 0 scope.** Approve Wave 0 as the first piece of work, and the tier-0 corpus build (about 1,000 rows from
   four programmes, roughly an hour of compute at 5,500 rows an hour).
10. **Devices and defaults** (§11.1–11.2). Is the device list right (corridor, lobby, landing, core, gallery or deck,
    atrium, courtyard, arcade, hall)? Should a brief with no `choose` block get `vary: rooms` or stay as today?
11. **Added circulation spaces** (§11.2). May a recipe add a courtyard or lobby the brief did not list, with the
    rooms unchanged and the addition reported? What size range for an added courtyard void?
12. **Shared-use spaces** (§11.3). Default `circulation_share` per kind of space (foyer, hall, atrium); and whether
    the architect sets it per space or it comes from the programme.

## 10. Making sure the output is not one linear corridor (added 2026-12-20)

The goal: the generators return cell complexes whose circulation is varied in **shape** (turns, branches, rings,
hubs, enfilades, courtyards, open-plan) and in **distribution** (where it runs, how many cores, how deep the rooms
sit), and a set of options for one brief shows that variety. M30 and M31 supply the shapes. Reading them against
the code (`pipeline.py`, `score.py`, `beam.py`, checked on `m25-field` today) shows five places where the output
would **still** drift back to one corridor. Each has a fix, a measure and a gate.

### 10.1 Gaps found

| # | Gap | Evidence | Consequence |
|---|---|---|---|
| G1 | **Ranking prefers the leanest circulation.** `RANK_WEIGHTS["circulation"] = -1` rewards the lowest circulation area ÷ room area. A single straight corridor is the cheapest network. | `spacetope/pipeline.py:54` | Even when a ring option exists, the top of the list is the thin corridor. |
| G2 | **Option selection removes copies of a placement, not copies of a circulation idea.** `evaluate_top` keeps the best `keep` options by score and skips only identical placement signatures. | `pipeline.py:85-92` | The K options offered can all be the same network shape with rooms shuffled. |
| G3 | **Nothing picks the network for an architect's brief.** M31 describes a network in the brief (declared) or draws one from a programme (sampled). An architect's brief is a list of spaces. | M31 Part A | Generation under `access: corridor` stays the default and stays linear unless someone writes the network. |
| G4 | **Variety is measured per option, not across the set.** M31's `test_less_linear` asks for a median `corridor_share` below 0.3 and 30 % of options with a branch or a ring. | M31 gate | A corpus can pass while every brief still gets one shape. |
| G5 | **Vertical circulation is not varied.** Stairs and lifts stack straight through; the count and spread of cores, and a different network on each level, are not generated or measured. `vertical_routes` counts paths between corridors only. | `score.py:200-211`; M31 C7 only adds voids | A tall building is the same linear floor repeated round one core. |

Two weaker ones: learned parts (M34 host filter, M35 corpus prior) trained on a corridor-heavy corpus pull the
search back to corridors (already handled by training on tier 2 only, collision 6); and `tight_corridors`,
`frontage_shortfall` and "rooms do not cap a corridor's ends" stay corridor-only by design, so they must be
off under `access: graph` (M31 A says so; the gate below checks it).

### 10.2 Additions

**M31 H: network choice and variety selection (≈ 1 week, after M31 A–D; new part of M31).**
1. **`network: auto`.** For a brief with `access: graph` and no declared network, the pipeline proposes one
   network per candidate from the kinds that fit the brief (room count, levels, envelope aspect, presence of a
   void or courtyard) and builds each. Kinds that cannot fit are skipped with a reason. `access: corridor`
   briefs are unchanged. The option records the `network_kind` it came from.
2. **Circulation class.** A canonical key of an option's circulation: the passable-space graph with node kinds
   (hall, landing, corridor segment, core, void), link kinds and cycle count, taken up to the eight plan symmetries.
   Reported as `circulation_classes` beside the existing `distinct_topologies`.
3. **Quota selection.** Choose the K options in two steps: first the best option of each circulation class
   (up to K), ordered by rank; then fill the rest by rank. A brief that can only produce one class says so.
4. **Ranking.** For `access: graph` briefs, `circulation` stays in the options' record and stops being a
   ranking term; it is replaced by a **within-class** comparison (lean beats fat inside one class, never across
   classes). Decision 4 in §9 is widened to cover this. For `access: corridor` briefs the weights are unchanged.

**M31 D3 gains vertical measures** (recorded, not ranked): `cores` (number of stair and lift stacks),
`core_spread` (mean pairwise distance between cores ÷ the plan's diagonal), `levels_distinct` (number of different
circulation classes across a building's levels), and `routes_between_levels` over the whole circulation graph,
not corridors only. M31 A–B allow a level to take a different network from the level below; the shafts stay fixed
across levels (as the multi-level beam does today).

**M36 gains a circulation-regrow operator.** `free_region` may free the passable spaces of a level and keep the
rooms fixed (the reverse of today's inpainting). On a verified option it asks for a different circulation class
for the same rooms. This is the cheapest way to turn one good room arrangement into several circulation ideas,
and it makes a ring or a hub out of a layout that came back as a spine.

**Tier 2 corpus** is built with a **target mix**, not whatever the programmes give: at most 40 % of rows in any
one network kind, at least 10 % in each of ring, hubs, enfilade and courtyard (open and tree fill the rest),
corridor programmes capped at 30 %. The manifest reports the mix and the D3 distributions per programme.

### 10.3 Gate: `tests/gates/test_rich.py` (marker `gate_rich`)

Thresholds are *proposed* and set from the Wave 0 baseline, then frozen. Run after M31 H, after M35 (learned
priors must not undo it) and after M36.

1. **Shape variety per brief.** On 20 sampled briefs from each of the seven new programmes and `house_ground`,
   `gallery_rich`, `office_30`, `school_wing` written with `access: graph, network: auto`: the 8 options returned
   contain at least 3 circulation classes in at least 70 % of briefs, and at least 2 network kinds in at least 85 %.
2. **Not one spine.** Over those options, the median `corridor_share` is below 0.3, the share with `branching ≥ 1`
   or `rings ≥ 1` is at least 60 % (M31's 30 % raised), and no single `network_kind` is more than 50 % of all
   options.
3. **The top of the list is not always the corridor.** In at least 40 % of briefs the first-ranked option is
   not a `tree` or corridor class. This fails today because of G1.
4. **Distribution across levels.** On the multi-level fixtures and programmes (`school_three_levels`,
   `apartments_four_levels`, `tenement`, `office_core`): at least 2 cores in at least 50 % of options where the plan
   is large enough to need them, and `levels_distinct ≥ 2` in at least 25 % of options.
5. **Still verified.** Every option counted above passes all checks; variety is never bought with unverified
   layouts. The Wave 0 share verified on each fixture does not fall by more than 0.05.
6. **Regrow adds variety.** On 50 verified options, circulation regrow (M36) returns a verified option of a
   different circulation class in at least 60 % of cases.
7. **Old behaviour kept.** `access: corridor` briefs return the same ranked options as before (M31's
   `test_results_unchanged`).
8. **The corridor assumptions are off.** Under `access: graph`, a test that `tight_corridors`, the corridor
   frontage cut and the "no room caps a corridor end" rule are not applied to hubs, landings and rings.

### 10.4 What to look at by eye

A gate counts classes; it cannot say whether the plans are good. At the end of M31 H, the canvas shows for six
programmes the 8 options of one seed side by side, each labelled with its network kind, rings and branching, with
the wall-node graph behind the 3D view as today. Theo reviews them before the thresholds in 10.3 are frozen.

### 10.5 Cost and order

M31 H ≈ 1 week, in Wave 3 after M31 D; the vertical measures ≈ 2 days inside D3; the regrow operator is inside M36's
estimate (≈ + 3 days); the tier-2 mix is part of the corpus build. Total ≈ + 2 weeks on the critical path of §4.

## 11. The architect chooses the circulation, or asks for variations of it (added 2026-12-20)

Three requests, one mechanism. (a) The architect picks the kind of circulation, as a combination: for example a
lobby with corridors, or a stair hall with a gallery. (b) The architect asks spacetope to vary the circulation
itself over the same rooms: one option on a central corridor, another round a courtyard. (c) Some spaces carry
circulation **and** an activity: a university foyer that is also a break-out area, a hall used for exhibitions, an
atrium with teaching spaces off it. M30 and M31 have the parts (`through`, `open` links, `void`, network kinds) but
not these three controls, and not a space that is both room and route.

### 11.1 Vocabulary

| Term | Meaning |
|---|---|
| **Device** | One kind of passable space: `corridor` (straight or chained), `lobby` (a hall where several routes meet), `landing`, `core` (stair and lift stack), `gallery` or `deck` (a passage open on one side), `atrium` (a void with galleries round it), `courtyard` (a void open to the sky with a walk round it), `arcade`, `hall` (a large space that is also a room, §11.3). |
| **Network kind** | How devices connect: M31's `tree`, `ring`, `hubs`, `enfilade`, `courtyard`, `open`. |
| **Recipe** | One concrete choice of devices and kind, for example *central corridor + lobby + two cores* or *courtyard ring + four cores*. A recipe is what M31 H's "circulation class" is built from, and what the architect sees as a label. |

### 11.2 Brief format and modes

```yaml
circulation:
  access: graph
  choose:
    devices:                      # per device: required | allowed | no   (default: allowed)
      lobby: required
      corridor: allowed
      courtyard: allowed
      atrium: no
      gallery: no
    kinds: [tree, courtyard]      # or: any
    vary: circulation             # fixed | rooms | circulation
```

| `vary` | What spacetope does | Example |
|---|---|---|
| `fixed` | The architect named one network (M31 A, declared). Only the rooms vary. | "A lobby with two corridors." Options differ in where rooms sit. |
| `rooms` | One recipe is drawn from the choices and kept; options differ in room arrangement. | Today's behaviour, with a lobby required. |
| `circulation` | Every recipe the choices allow is built over the **same rooms**; options differ in circulation, and are grouped by recipe. | Option A central corridor, option B courtyard ring, option C hubs, all with the same offices and labs. |

- A brief with no `choose` block keeps today's rules (`access: corridor`) or M31's `network: auto` (§10).
- `required` becomes a check: the built option contains that device (extends M31 D1 `network`).
- `no` is a hard exclusion in the sampler; `allowed` is a candidate.
- A recipe that cannot be built (no room for a courtyard, one level but a core on every level) is skipped with a
  stated reason (M31 F5), never silently.
- Options are chosen one per recipe first, then by rank (§10.2). With `vary: circulation` the grouping is shown
  to the architect as headed sets of cards.
- **Same rooms.** Recipes may add circulation spaces (a lobby, a courtyard void, extra segments). Every option
  lists which spaces came from the brief and which were added; `cell_count` is checked against both lists; the
  architect's rooms keep their sizes and tolerance bands in every option, so options are comparable. Added
  circulation area is reported per option (`circulation_share`, M31 D2).
- **Courtyard size.** An added courtyard void is sized from the rooms round it (frontage of the rooms that must
  touch it, within a brief range, default to be set). Decision 11 in §9.

### 11.3 Spaces that are rooms and routes

`Space` gains two optional fields, both off by default:

```yaml
- {name: foyer, w: 12, l: 9, h: 4, program: room, tags: [social],
   passable: through, circulation_share: 0.4, links: {min: 3}}
- {name: great_hall, w: 18, l: 14, h: 6, program: room, height_mode: minimum,
   passable: through, circulation_share: 0.3}
```

- `passable: through | edge | no`. `through` is M30's `through: true`. `edge` is a space that a route passes
  along but not across (a gallery with seats on one side).
- `circulation_share` in [0, 1]: the share of the space's floor area counted as circulation in scores. A foyer 0.4,
  a hall 0.3. Corridors are 1.0 and ordinary rooms 0.0 as now. The score `circulation` and M31 D2's
  `circulation_share` use it; the classification `program` is unchanged, so affinities, tolerance bands and
  heights behave as for any room.
- **Rules checked in verify** (extend M31 D1): a `through` space has at least two links on different walls, or
  links at least one door width plus jambs apart on one wall, so it is a thoroughfare and not a dead end; links
  to other passable spaces are of kind `wide` or `open` where the brief asks for it (a hall is entered by double
  doors, not a 0.9 m door); every room reaches an entry through passable spaces as before.
- **Beam and CP-SAT.** The space is placed like any room in the order of `grow` (a `hub` may be a foyer). Its
  free wall for links is reserved by M31 C1 look-ahead, as for a hub.
- **Counting.** M33's alphabet letter adds `hybrid` (passable and activity) so a foyer is not a hall nor a
  corridor; M37 treats a hybrid as a node like any passable space and reports it if it is a bottleneck; the row
  schema records `passable` and `circulation_share` per space.
- **Egress and fire.** Nothing is claimed. A space used as a route is not accepted as a protected route anywhere
  in spacetope; M31 D1's `egress` stays off until the code and values are confirmed (decision 5).

### 11.4 Programme and fixtures

Added to M31 G (room lists are Theo's to set; ask before writing):

| Programme or fixture | Shows |
|---|---|
| `university_teaching` | A foyer or atrium that is also a break-out area, lecture theatres and seminar rooms off it, a teaching ring behind, two or three cores; recipes: atrium hub, courtyard ring, central spine with a lobby |
| `university_campus_block` | Two blocks joined by a shared hall used as a street; `hubs` |
| `exhibition_hall` (fixture) | A hall with `circulation_share` 0.3 and an enfilade of rooms off it |
| `lobby_corridors` (fixture) | Lobby required, corridors allowed; shows `vary: rooms` and `vary: circulation` on the same rooms |
| `same_rooms_three_circulations` (fixture) | The 12-room brief for §11.2: central spine, courtyard ring, hubs |

### 11.5 The canvas (M5 layer)

- A **Circulation** panel: a row per device (Required / Allowed / No), the network kinds as chips, and a
  three-way switch for `vary` (Fixed, Rooms only, Circulation too). Defaults show today's behaviour.
- Option cards grouped under recipe headings, each with its network kind and the D3 measures (rings, branching,
  corridor share, cores).
- The API takes `circulation.choose` in the brief; the response carries `recipe` on each option and the
  reasons for recipes that were skipped.
- Browser gate: a Playwright test that sets lobby = required, courtyard = allowed, `vary` = circulation, and finds
  at least two recipe headings; a mocked and a real-backend run, as for M5.
- The recipe is also a **steering input** for the transformer repository: it is recorded on every dataset row
  (`recipe`) and is the value the steerable model is conditioned on at generation time.

### 11.6 Gates: `gate_choose` (tests/gates/test_choose.py), plus lines added to `gate_rich`

Thresholds *proposed*, frozen after the Wave 0 baseline.

1. **The choice is honoured.** On `lobby_corridors` with lobby required: every verified option contains a lobby; with
   `courtyard: no` no option contains a courtyard void; a `required` device that cannot be built gives a
   stated reason and no option.
2. **Mix.** With corridor and lobby both allowed and `vary: circulation`, at least 2 recipes appear among 8
   options in at least 85 % of sampled briefs.
3. **Same rooms, different circulation.** On `same_rooms_three_circulations`, central spine, courtyard ring and hubs each
   verify at least 6 of 8 options on each of seeds 0–2; every option contains every one of the brief's rooms
   inside its tolerance band; the three recipes give three circulation classes.
4. **Shared-use spaces.** On `exhibition_hall` and `university_teaching`: each hybrid space has at least two links on
   different walls; every room reaches an entry through passable spaces; a hybrid space with its links removed
   fails the check; changing `circulation_share` from 0 to 0.5 changes `circulation_share` the score and not
   the verified share.
5. **Hybrid is not a corridor.** In `university_teaching`, the median `corridor_share` is below 0.3 and at least
   30 % of rooms open onto a hybrid space.
6. **The panel works.** The browser test of §11.5, mocked and real.
7. **Defaults unchanged.** A brief without `choose`, `passable` or `circulation_share` gives byte-identical ranked
   output to the commit before (M31 `test_results_unchanged`).

### 11.7 Where it sits in the order

- `passable`, `circulation_share` and the hybrid rules go into **M31 A and C5** (vocabulary and several doors
  per room) and **D1–D2** (checks and score), about 3 days.
- `choose`, recipes, the `vary` modes and quota selection by recipe widen **M31 H** from 1 week to about 2.
- The canvas panel and its browser test: about 1 week in Wave 3, once recipes exist in the API.
- The two programmes and three fixtures: inside **M31 G**.
- M33 (alphabet v2) gets the `hybrid` letter component from the start; M36 regrow can change recipe (free the
  circulation, keep the rooms, ask for another recipe); M37 reports hybrids among bottlenecks.

Together about **2 more weeks** on the critical path, beyond §10.

## 12. Report format

At the end of each milestone, the brief's §13 report: branch and PR; gate lines passed and failed with measured
values and rounds used; scoreboard diff against the previous history file; the numbers the milestone asked for;
the PLAN §5 row; thresholds changed with the measurement behind each; surprises; what comes next and what is needed
from Theo.

## 13. The diagram track and the affinity front end (added 2026-12-24)

The diagram and zone work of `docs/DIAGRAMS_AND_COMPLEX_BUILDINGS_PLAN.md` takes three numbers after this plan: **M39 diagram
editor** (BriefGraph and sidecar, edited on the canvas), **M40 zones** (declared or clustered), **M41 diagram import** (stages a, b, c).
M39 follows the front-end stages F1 to F5 of `docs/AFFINITY_EVALUATION_AND_FRONTEND_PLAN.md`, because the sentence editor shows how
architects write wishes before a diagram editor is built. **M42 affinity pursued by CP-SAT** (`near`, `exterior`, `facade`) comes
before F1 labels those wishes as pursued; it can run in Wave 0 beside M30 A. Zones (M40) need the circulation networks of M31.

Since 2026-12-30 the brief section for zones is `groups` of `docs/M49.md` part C; M40 keeps the two-stage solve.
