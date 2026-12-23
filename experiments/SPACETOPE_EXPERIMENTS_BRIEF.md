# SpaceTope paper experiments: brief for Claude Code

You are working in the `spacetope` repository (Adventurous-Systems/spacetope, default branch `m9-stretch`). The
goal is to produce every number the journal paper needs, from one tagged commit on one named machine, with as
little repeated computation as possible. The paper targets Advanced Engineering Informatics. Its experiments are
numbered E1–E14; this brief covers the **must-run set** and lists the optional ones at the end.

Read `README.md`, `STATUS.md` and `docs/PLAN.md` (§4 gates, §5 decisions, §6 open questions) before changing
anything. Two pilot scripts come with this brief, `pilot_validation.py` and `discrimination.py`: copy them into
`bench/` and build on them rather than starting again.

---

## 1. Why the code has to change first

Two pilots run on 2026-10-16 changed what the paper can claim.

- **The verifier checks a placement against itself.** `verify()` takes its intent from
  `assembly_from_placement(brief, placement)`, so a required contact that a fault removes leaves the intent with
  it, and no check reads the size bands. On 70 placements (7 beam options, `eight_rooms_corridor` and
  `two_levels_stair`, seed 0), geometry and hard-constraint faults were rejected 13 of 13, but brief faults only
  4 of 21: a room grown 30 % out of its band passed every time, and a room moved 1 mm off a required contact was
  caught only when it also lost its door. The adjacency score saw all 7 lost contacts. The pre-verifier agreed
  with the kernel on all 70. Metamorphic relations held on 22 of 22.
- **Three of the eight scores never vary.** Across 27 runs (beam and CP-SAT, 14 fixtures, seed 0, 204 options),
  adjacency, vertical and daylight were 1.00 for every option. Deviation did not vary within 20 runs, and on
  `clinic` and `hotel_floor` all eight beam options shared one score vector. Options also touch far more pairs
  than the brief asks for (on `school_three_levels` about 190 touching pairs per option, 75 required, about 110
  room-to-room pairs nobody asked for), and nothing scores or checks those.

So the verifier gains two checks before any experiment runs, and the benchmark records per-option data so that
the verifier, metamorphic and score experiments reuse the generated options instead of generating again.

---

## 2. Ground rules

1. Work on a new branch `paper-experiments` from the latest `m9-stretch`. Sign off every commit (`git commit -s`;
   the repo uses a DCO). One commit per step below, with a message saying what changed and why.
2. Do not change the pins: Python 3.11, `topologicpy==0.9.71`, `topologic_core==8.0.0`. Record the OR-Tools,
   networkx and z3 versions you actually have.
3. Never loosen a gate threshold or a tolerance, and never nudge geometry to make something pass. If a gate fails
   after a change, follow the iteration rule in PLAN §4.0: measure, fix the cause, and if the rounds run out,
   write the failing number into PLAN §5 and stop to report.
4. Any new behaviour sits behind a flag or parameter whose default keeps today's behaviour, except the two new
   verifier checks, which are meant to change verdicts.
5. Every gate stays green after each code step. Run the slow gates **one marker at a time** (the README warns
   that running them together can exhaust memory). Add new gate tests for each new check.
6. Long runs go in the background, log to a file, write rows to CSV as they finish (not at the end), and can
   resume: on restart, skip rows already written.
7. Timing-sensitive runs (E2, E3, E8, E14) run one at a time with nothing else heavy on the machine. Work that
   only verifies saved placements (E1, E1b, E1d, E10) may use a process pool. Use your own `ProcessPool` with
   plain specs, rebuilding the brief in each worker (PLAN §7: do not rely on library-spawned workers).
8. Report negative results as they are. If a result contradicts this brief, say so and keep the evidence.
9. Stop and ask before: changing verifier semantics beyond the two checks below; changing any generator's
   default behaviour; deleting data or history; pushing, tagging on the remote, or editing licence files.

---

## 3. Step 0: set up and measure the machine

1. Create the venv as in the README, run `pytest -m "not slow"` and the M0, M1 and M10 gates. Stop if any fail.
2. Write `bench/paper/machine.json`: CPU model, physical and logical cores, RAM, OS and version, Python version,
   every package version above, the git commit, and the CP-SAT worker count you will use (default
   `CpsatParams.workers = 8`).
3. Dry run: one seed of the current `bench.py` on `three_rooms`, `clinic` and `school_three_levels`, so that every
   later step can give a time estimate before it launches. Report the estimates.

---

## 4. Code changes (Steps 1–6), each with its own commit and tests

### Step 1: two new verifier checks (E1)

In `spacetope/verify.py`, add two checks after the existing seven, so the report has nine:

- **`required_contacts`**: every pair in `brief.required_pairs()` (on the expanded brief) shares at least one
  realised face (`r.realised_contacts()`, any side). The message lists the missing pairs. Keep the existing
  `contacts` check as it is; it tests that the kernel realised what was placed (H1a), the new one tests the
  brief (H1b).
- **`bands`**: every space lies within its tolerance band, in either plan orientation, for width and length; height
  within its band unless the space is a shaft. Mirror `bands_violated()` in `pilot_validation.py`. Before
  writing it, read `circulation.prepare()` and the brief loader to see how bands are set for generated spaces:
  the README says a corridor's width is fixed and its length is free, so exempt exactly what the brief format
  declares free, name the exemption in the check's message, and do not exempt rooms.

Add the same two checks to `spacetope/preverify.py` at box level, so the pre-verifier still screens what the
kernel would reject. Update every place that says "seven checks" (README, STATUS, docs, UI text).

Tests: a new gate module `tests/gates/test_m18.py` (register the `gate_m18` marker in `pyproject.toml`) with one
test per pilot fault, asserting the right check
fails, and one asserting the incidental-gap control still passes. Then rerun every gate. Expect the treemap to
lose verified options on `three_rooms` and `eight_rooms_corridor`, where its rooms leave their bands (1 of 3 and
6 of 9 rooms on seed 0). Record any gate that changes, and why, in PLAN §5.

### Step 2: per-option logging and saved placements in `bench.py`

This is what makes the rest efficient. Add to `bench.py`:

- `--seeds` (default 0–4), `--fixtures all`, and `--params-json` to pass generator parameters (for E8).
- `--per-option PATH`: one CSV row per option: generator, fixture, seed, option index, a placement hash,
  pre-verifier verdict, verifier verdict, the list of failed checks, all eight scores, topology class id,
  touching pairs, required pairs, and room-to-room pairs not asked for (from `discrimination.py`).
- `--save-placements DIR`: every placement as JSON (integer-mm boxes) with the fixture, generator, seed and
  commit, so that E1, E1b, E1d and E10 work from the saved files.
- `--resume`: skip generator, fixture and seed combinations already in the output.
- Write the scoreboard rows as they finish. Add `git_commit` and `machine` columns.

### Step 3: ablation flags (E8)

Both already exist as parameters, so this step is mostly wiring and a check:

- Beam without its final CP-SAT re-dimensioning: `BeamParams(redim=False)`. Note that `beam_multilevel` already
  calls `beam_search(..., redim=False)` per level, so check whether multi-level briefs get any re-dimensioning;
  if not, E8a applies to single-level fixtures only, and say so.
- CP-SAT without the beam warm start: `cpsat_generator(params={"warm_start": False})`.

Confirm that each flag changes behaviour (a test on one small fixture), and that the defaults do not.

### Step 4: deterministic CP-SAT mode (E14)

Add `CpsatParams.deterministic: bool = False`. When true, set `num_workers = 1` and use
`max_deterministic_time` instead of `max_time_in_seconds`, with a budget you calibrate so that one worker gets
roughly the same search as the 20 s bench budget (report the calibration). Expose it as `bench.py --deterministic`.
Test: two runs of one fixture and seed give byte-identical placements.

### Step 5: planted briefs (E9)

New module `spacetope/planted.py` and CLI `spacetope planted`. It builds a placement first and writes it back as
a brief, so at least one exact solution exists by construction. Two families:

- **Family A, no circulation.** Cut a rectangle into n rooms: guillotine cuts (slicing) or with pinwheel
  inserts (non-slicing). Required contacts are a fraction ρ of the realised room-to-room contacts, keeping the
  contact graph connected; mark about half of them as doors.
- **Family B, corridor-served.** A corridor of fixed width 1.8 m, straight or L-shaped (two segments), with rooms
  on one or both sides, every room touching the corridor. Room depth and width set the frontage ratio: the
  share of the corridor's two sides that the rooms' narrow sides need (the beam's `tight_ratio` is 0.75, so the
  sweep should cross it). Optional extra levels stack the same corridor, with a stair and a lift through every
  level, written with the `circulation:` section from the README.

For each space write nominal size = planted size × (1 + u), u drawn uniformly from (−t/2, t/2), with band ±t, so
the planted solution sits inside the band but not at its centre. Save the planted placement next to the brief.

Sanity gate: every planted placement must pass all nine checks; if one fails, the bug is in `planted.py`. Also
assert that the planted topology class is computable with `placement.topology_classes`.

### Step 6: metamorphic relations and the fault set (E1, E1b)

Generalise `pilot_validation.py` into `bench/validate.py`, reading saved placements from Step 2:

- Faults (one per placement): room pushed 50 mm into a neighbour; shaft at half height; layout moved out of the
  envelope; room moved 1 mm off a required contact; room width to 75 %; room grown 30 % into free space; **new:**
  room slid along its corridor wall until the overlap is below the door width plus jambs (expect `doors`).
  Control: room moved 1 mm off an incidental contact (must pass).
- Metamorphic relations: translation (no envelope), mirror in x and in y, 90° rotation (square or no envelope),
  reordered space list, **new:** swap of two identical spaces (same programme, nominal size and level wish).
  Verdict, topology class and every score except `envelope_fit` must not change.
- Optionally, a Hypothesis property test (`hypothesis` package) that generates random small placements and
  shrinks any metamorphic failure to a minimal case. Add it to `tests/`, not to the benchmark.

---

## 5. Freeze

When Steps 0–6 are committed and every gate is green, tag the commit locally as `paper-v1` (do not push the tag;
ask first). Every CSV row from here carries this commit. If a bug forces a code change mid-run, fix it, retag
as `paper-v2`, and rerun everything that depends on the changed code. Do not mix commits in one table.

---

## 6. Runs, in this order

Put all outputs under `bench/paper/`. Estimate each run's time from the dry run before launching it.

| Order | Experiment | What to run | Output |
|---|---|---|---|
| 1 | **E2, E3** main comparison and scaling | `bench.py --fixtures all --seeds 0-4 --per-option --save-placements`, all four generators, bench budgets unchanged (`BENCH_PARAMS`: CP-SAT and dual 20 s total, 5 s per CP-SAT solve; beam width 16, K = 8). Treemap and dual skip multi-level fixtures by design | `scoreboard_e2.csv`, `options_e2.csv`, `placements/` |
| 2 | **E1d** pre-verifier against kernel | From `options_e2.csv` plus the E1 mutants | `e1d_confusion.csv` |
| 3 | **E1** faults | `bench/validate.py` on saved placements. At least 100 placements per fault type, stratified across fixtures and generators (seed 0 and 1 options are enough) | `e1_faults.csv` |
| 4 | **E1b** metamorphic | Same script, same sample | `e1b_metamorphic.csv` |
| 5 | **E10a, E10c** scores and unasked contacts | From `options_e2.csv`; unasked contacts also counted by programme pair | `e10_discrimination.csv`, `e10c_pairs.csv` |
| 6 | **E5** solver cross-check | `pytest -m gate_m13 -v` (it drives `bench/z3check.py`); add a print of the counts if the test does not show them | `e5_z3.txt`: expect identical sets (16 of 16, 64 of 64 when recorded) and both INFEASIBLE on the contradictory brief |
| 7 | **E8** ablations | E2 grid with `--params-json` for beam `redim=False` and CP-SAT `warm_start=False`, seeds 0–4 | `e8_ablation.csv` |
| 8 | **E9** planted briefs | One factor at a time around a base, 20 briefs per point (seeds 0–19). Family A base n = 9, t = 0.10, ρ = 0.5, slicing; vary n ∈ {4, 6, 9, 12, 16}, t ∈ {0.02, 0.05, 0.10, 0.20}, ρ ∈ {0.25, 0.5, 0.75, 1.0}, slicing or not. Family B base 16 rooms, t = 0.10, frontage 0.75, straight, double-loaded, 1 level; vary rooms ∈ {8, 16, 24, 32, 48, 64}, t ∈ {0.05, 0.10, 0.20}, frontage ∈ {0.6, 0.75, 0.85, 0.95}, straight or L, levels ∈ {1, 2, 3}. Generators: beam, CP-SAT, dual where it runs, treemap on Family A | `e9_planted.csv`, `planted/` |
| 9 | **E14** reproducibility | E2 on seeds 0–1 twice with `--deterministic`, then three repeats of seed 0 in default mode. If a second machine is available, repeat the deterministic run there | `e14_repro.csv` |

E9 measures per brief: solved (at least one option passes all nine checks), verified share, whether the planted
topology class is among the options, and generation time.

---

## 7. Analysis and what to hand back

Statistics: mean and standard deviation over seeds; Wilson 95 % intervals for every proportion; paired Wilcoxon
signed-rank tests between generators on the same fixture and seed; never pool fixtures of different sizes into
one mean. Use `scipy.stats` and write the intervals yourself if `statsmodels` is missing.

Write `bench/paper/RESULTS.md` with, for each experiment: the exact command, the commit, the run time, the
table, and a two-line reading of it. Use these tables, in Markdown, so they can be pasted into the paper:

- **Table 6.1, faults:** fault, kind (geometry, hard constraint, brief, control, metamorphic), placements,
  rejected with Wilson interval, checks that failed, adjacency below 1, placements out of band. Show the pilot
  (seven checks) and the new run (nine checks) side by side.
- **Table 6.2, core fixtures** (`three_rooms`, `eight_rooms_corridor`, `two_levels_stair`): mean ± SD over five
  seeds per generator of verified/options, adjacency, deviation, topology classes, t_gen, t_realise.
- **Table 6.3, all fixtures by generator:** one cell per fixture and generator, "verified/options · classes ·
  t_gen", plus the reason when a generator declines a brief.
- **Table 6.4, score spread:** distinct score vectors per options, scores that vary with their largest spread,
  touching pairs, required pairs, room-to-room pairs not asked for.
- **Table 6.5, ablations:** E8 against E2, with the paired test.
- **Figures** (SVG and PNG, matplotlib): E3 generation and realise time against space count per generator, log
  scale; E9 success rate against each swept parameter, one panel per parameter, with Wilson bands; E10 spread per
  score.

At the end of `RESULTS.md`, list every place where you departed from this brief and why, every gate that
changed, and anything that looked wrong.

---

## 8. Optional, if time allows (run during review)

- **E1c, kernel differential:** realise the E2 placements and E1 mutants with a second back end (find out
  whether topologicpy 0.9.71 can run on `pythonocc-core`; if not without changing pins, skip and report) and
  compare cell counts, non-manifold faces and contact areas to 1 mm².
- **E9b, exhaustive ground truth:** for briefs of up to 6 spaces, enumerate every side assignment with Z3 (as in
  `bench/z3check.py`), size each with CP-SAT, take classes up to plan symmetries, and report each generator's
  recall of those classes.
- **E4, generality:** `spacetope programme <name> --seeds 0-99` for each programme, beam and CP-SAT, share that
  verify, with frontage ratio as a predictor.
- **Release:** once the results are final, bump `version` in `pyproject.toml` and `spacetope/__init__.py`, and
  prepare a `CITATION.cff` (author Theodoros Dounas, ORCID https://orcid.org/0000-0002-2731-0493). Do not create a
  GitHub release: the Zenodo connection has to be switched on first, by hand.
