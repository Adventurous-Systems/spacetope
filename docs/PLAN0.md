# PLAN0 — move spacetope to the current topologicpy

2026-12-28. Branch `plan0-topologicpy-097`. This comes before every other open plan (M25–M38, the networkx to
TGraph move, the Rust core): they all build on the library, and the library has changed underneath them.

## 1. Why now

| | Pinned today | Current release |
|---|---|---|
| topologicpy | 0.9.71 | **0.9.97** (26 releases later) |
| Kernel | `topologic_core` 8.0.0 (AGPL-3.0 upstream, no licence in its metadata) | **PythonOCC only** (`pythonocc-core` 8.0.1, LGPL-3.0); `topologic_core` is no longer a backend |
| Install | pip into a pyenv `.venv` | PythonOCC comes from conda-forge, not PyPI |
| `topologicpy.Graph` | used by `verify.py`, `io/graph.py` | **removed**; `TGraph` replaces it |

What this settles: the open licence item in the working notes §3. With PythonOCC the in-process AGPL kernel is gone, so a
closed or commercially licensed build no longer waits for the Rust core.

What it costs: a second environment manager, a kernel with different failure behaviour, and one module to migrate.

## 2. Scope

In: the environment, the pin, every behaviour change the smoke tests and gates find, the `Graph` to `TGraph` move
that the removal forces, and the documents that state the pin.

Out: replacing networkx (see `docs/2026-12-28_GRAPH_LAYER_GUIDE.md`; a later plan), the Rust core, any new feature.

## 3. Rules for this task

1. Same procedure as M14: a verify-everything task. Smoke tests first, notes second, code third, pins last.
2. The old `.venv` stays untouched until every gate is green on the new one. Rollback record:
   `docs/experiments/2026-12-28_pip_freeze_before_plan0.txt`.
3. No gate threshold is loosened to make it pass. A changed kernel fact is recorded in `TOPOLOGICPY_NOTES.md` and
   the code is fixed; a changed result is reported.
4. Exact integer-millimetre coordinates still hold (rule 1). No tolerance is widened to make a merge succeed.
5. Python stays at 3.11 for this step, so the kernel and the library are the only things that change. 3.12 is a
   separate, later step.

## 4. Steps

| # | Step | Done when |
|---|---|---|
| 0.1 | Environment `.venv-occ` from conda-forge: Python 3.11, `pythonocc-core` 8.0.1; then pip: topologicpy 0.9.97 and the project's other dependencies | `Core.Backend()` is `PythonOCCBackend` |
| 0.2 | Run the three smoke test modules; record every changed fact | `TOPOLOGICPY_NOTES.md` §15 written, smoke tests updated and green |
| 0.3 | Move the realised graph from `Graph` to `TGraph` in `verify.py`, `io/graph.py`, and the tests | no import of `topologicpy.Graph` remains |
| 0.4 | Fix what else the new library breaks in `realise`, `verify`, `cells`, `volume`, `score`, `io/` | fast suite green |
| 0.5 | Every gate, one marker per process, in the foreground | all gates green, counts recorded in §6 |
| 0.6 | Benchmark a few fixtures on both environments: build time per option, verified count | table in §6 |
| 0.7 | Pins and documents: `pyproject.toml`, the working notes §2 rule 1, §3, §6; `NOTICE`; `README.md` install; `PLAN.md` decision row | text matches what was measured |

## 5. Known risks before starting

- **Failed merges look different.** On PythonOCC a gap leaves every cell present with no shared face across it
  (the working notes rule 1). `realise` and `verify` must test that the cells form one group joined through shared faces.
- **Float noise.** PythonOCC coordinates carry noise in the 5th to 7th decimal (topologicpy's own source says so).
  Anything comparing coordinates for equality after the kernel must round to the millimetre grid.
- **Apertures and dictionaries.** Doors are apertures; dictionaries are the semantic layer. Both passed through
  `topologic_core` before and must be re-proved.
- **Speed.** Unknown. `evaluate_top` builds geometry only for survivors, so a slower kernel costs seconds, not minutes,
  but the timing gates (M10) may notice.
- **The learning track** imports `torch` and `torch_geometric`; they are installed in the new environment only if a
  gate needs them.

## 6. Results

Built on branch `plan0-topologicpy-097` on 2026-12-28 and 29. The old `.venv` is untouched.

**Environment.** `.venv-occ`: conda-forge Python 3.11.18, `pythonocc-core` 8.0.1 (OCCT 8.0.1), `topologicpy` 0.9.97,
networkx 3.6.1, ortools 9.15, shapely 2.2.0, numpy 2.4.6. `Core.Backend()` is `PythonOCCBackend`. About 1.2 GB.

**Tests.** Every module run in its own process on the new environment (46 modules): 43 pass, 577 tests.

| Module | Result | Cause |
|---|---|---|
| 12 fast modules | 169 passed | |
| 31 gate modules | 408 passed | M0 8, M1 12, M2 5, M3 6, M4 4, M5 8, M7 40, M8 12, M9 9, M10 11, M11 4, M12 11, M13 4, M14 5, M15 17, M16 14, M17 14, M18 39, M20 17, M21 34, M25 24, M26 24, M27 10, M29 19, M42 12, plus the passing tests of M19 and M30 below |
| M19 | 26 passed, 1 failed | **Not the kernel**: fails the same way on 0.9.71. The pipeline adds a `commitment` field (M42) to each affinity item, so the option's report no longer equals a fresh `affinity.measure`. A test to repair under M42. |
| M30 | 19 passed, 1 failed | **Not the kernel**: `test_derive_cpsat` needs 90 % of verified CP-SAT placements to re-derive and got 41 of 48 on 0.9.71, 35 and 36 of 48 on 0.9.97 in two runs. The count depends on what CP-SAT finds inside its time limit, so it moves with machine load. Open. |
| M6 | not collected | Needs torch. pip's torch clashes with the conda-forge OpenMP runtime (`OMP: Error #15`), so it is not installed. The learning track is parked; it needs torch from conda-forge when it resumes. |

M9 is 9 tests, not 10: the comparison with `topologicpy.Graph` is retired, because that class no longer exists.

**What the new kernel changed** (detail in `docs/TOPOLOGICPY_NOTES.md` §15).

1. `tolerance` is a healing distance. A gap or overlap up to the tolerance is closed by moving a face, and the cell volume changes.
2. A failed merge returns `None` again, not an empty complex.
3. `CellComplex.ByCells` drops cell dictionaries. spacetope already used selectors, so nothing broke.
4. `topologicpy.Graph` is gone. `verify.py` and `io/graph.py` lost their fallbacks and read graphs through `spacetope/tgraph.py` only.

**The one regression, and its fix.** M26 (tessellated cells) failed on two layouts: at the default tolerance of 0.1 mm the
kernel straightened sub-0.1 mm kinks in non-box walls, which moved volume between neighbours and in one case built nothing.
spacetope now merges at `realise.MERGE_TOLERANCE = 1e-6` (one micron). Exact contacts merge, a 0.05 mm gap gives `None`,
a 0.05 mm overlap gives a sliver. At 1e-7 tessellated layouts lose cells, so the value is not lowered either. No gate
threshold was changed.

**Old against new** (`docs/experiments/2026-12-28_plan0_bench.py`; beam, seed 0, four options per brief, the same branch code on both environments).

| Brief | Spaces | Verified old / new | Signatures and scores | Seconds per option old | new |
|---|---|---|---|---|---|
| three_rooms | 3 | 4 / 4 | identical | 0.118 | 0.183 |
| eight_rooms_corridor | 9 | 4 / 4 | identical | 0.281 | 0.088 |
| two_levels_stair | 12 | 4 / 4 | identical | 0.553 | 0.221 |
| clinic | 11 | 4 / 4 | identical | 0.467 | 0.178 |
| apartments_four_levels | 14 | 4 / 4 | identical | 0.703 | 0.271 |
| office_30 | 30 | 4 / 4 | identical | 1.760 | 0.429 |

Every score agrees to six decimals. Realise plus verify is 2.5 to 4 times faster from nine spaces up; the three-room
figure includes the kernel's start-up. The new version prints a harmless `Topology.Shells - Warning` line during builds.

**Graph checks for the next plan.** `TGraph.IsIsomorphic` with categorical keys agrees with networkx on 10,128 pairs,
and eight other algorithms agree on 60 random graphs, on both versions. `TGraph` built with `AddVertex`/`AddEdge` does not load the kernel.

**Left open.**

- ~~The M30 threshold~~ (older than this plan), repaired on 2026-12-29: see `docs/PLAN.md` §5. The M19 test was repaired on 2026-12-29: it now compares the measure without the `commitment` marks.
- torch from conda-forge, when the learning track resumes.
- A licence review of the whole conda environment before any redistribution (it carries, for example, `readline` under GPL-3.0-only).
- The browser tests (`e2e`) were not rerun.

**Python 3.12 (2026-12-29, branch `python-312`).** `.venv-occ` rebuilt on conda-forge Python 3.12.16 with the same
kernel and topologicpy; pip resolved networkx 3.7, numpy 2.5.5 and scipy 1.18.1. `requires-python` is now `>=3.12,<3.13`.
The same 46 modules, one process each: 44 pass, 578 tests. The only differences from the 3.11 run are M19 (repaired, 27 of 27)
and the M30 count (37 of 48, still under its line). M6 is not collected, as before. No source change was needed.
The 3.11 environment is kept beside it as `.venv-occ311`.
