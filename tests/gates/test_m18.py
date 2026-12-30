"""M18 gate: step environment and derivation tracer (PLAN §4.9). One test per gate line.

The rule of this milestone is that the beam's results do not change. Line 1 compares the scoreboard rows with the
ones recorded on the commit before M18 (`bench/history/2026-12-04_redim_deterministic.csv`, timings excluded) and,
stricter, the placements themselves (`tests/gates/m18_beam_reference.json`, `python -m bench.m18_beam_reference`).
Both were recorded on 5d83090 with only `redim.redimension` made deterministic (one worker, fixed seed), the one
change to results M18 makes on purpose (PLAN §4.9 M18, decided 2026-12-04): before it, re-dimensioning returned
different layouts for the same input when optima tied. Line 2 replays 1,000 recorded `offsets_for` calls
(`python -m bench.m18_offsets_record`).
"""
import csv
import gzip
import importlib.util
import json
import os
import random
import subprocess
import sys
from pathlib import Path

import pytest

from bench.beam_reference import placement_hash
from spacetope.brief import load
from spacetope.circulation import prepare
from spacetope.placement import assembly_from_placement
from spacetope.solve import beam as B
from spacetope.solve.grid import Box
from spacetope.solve.registry import GENERATORS

pytestmark = [pytest.mark.gate_m18, pytest.mark.slow]
ROOT = Path(__file__).resolve().parent.parent.parent
BEFORE_CSV = ROOT / "bench" / "history" / "2026-12-04_redim_deterministic.csv"
BEAM_REF = ROOT / "tests" / "gates" / "m18_beam_reference.json"
OFFSETS_REF = ROOT / "tests" / "gates" / "m18_offsets_reference.json.gz"
FIXTURES = sorted(p.stem for p in (ROOT / "fixtures").glob("*.yaml"))
SEEDS = (0, 1, 2, 3, 4)
TIMING = {"t_gen", "t_realise"}


def brief_of(name):
    return prepare(load(ROOT / "fixtures" / f"{name}.yaml"))[0]


def as_box(v) -> Box:
    return Box(*v)


def replay(brief, seed, d):
    """Step a derivation through StepEnv; return the env when done."""
    from spacetope.step import StepEnv

    env = StepEnv(brief, seed=seed)
    env.reset()
    for lv in d["levels"]:
        for m in lv["moves"]:
            assert not env.done
            env.step(m)
    assert env.done
    return env


# --- line 1: results unchanged -----------------------------------------------------------------------------------
def beam_before_m31(brief, params=None, seed=0, **kw):
    """Without the door look-ahead, which since M31 comes in when a plan fails (its own lines are in test_m31)."""
    return GENERATORS["beam"](brief, {"doors_ahead": False, **(params or {})}, seed, **kw)


def test_results_unchanged(tmp_path):
    ref = json.loads(BEAM_REF.read_text())["fixtures"]
    for name in FIXTURES:
        brief = brief_of(name)
        for seed in SEEDS:
            pls = beam_before_m31(brief, None, seed)
            assert placement_hash(pls) == ref[f"{name}/{seed}"]["sha256"], f"{name} seed {seed}: placements changed"

    # the scoreboard rows: bench.py at the root is a script (the `bench` package is the folder), so load it by path
    spec = importlib.util.spec_from_file_location("bench_script", ROOT / "bench.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    before = list(csv.DictReader(BEFORE_CSV.open()))
    assert len(before) == len(FIXTURES) * len(SEEDS)
    cwd = os.getcwd()
    os.chdir(ROOT)
    try:
        rows = mod.run(Path("unused"), tuple(FIXTURES), {"beam": beam_before_m31})
    finally:
        os.chdir(cwd)
    # write the new rows the way bench.py writes the scoreboard (None becomes an empty field), then compare the files
    # row by row, matched on (generator, fixture, seed)
    out = tmp_path / "scoreboard.csv"
    mod.write(out, rows)
    after = {(r["generator"], r["fixture"], r["seed"]): r for r in csv.DictReader(out.open())}
    assert len(after) == len(before)
    for old in before:
        new = after.get((old["generator"], old["fixture"], old["seed"]))
        assert new is not None, f"{old['fixture']} seed {old['seed']}: row missing"
        for col in mod.COLUMNS:
            if col in TIMING:
                continue
            assert new[col] == old[col], f"{old['fixture']} seed {old['seed']}: {col} {old[col]!r} -> {new[col]!r}"


# --- line 2: offsets unchanged -----------------------------------------------------------------------------------
def test_offsets_unchanged():
    with gzip.open(OFFSETS_REF, "rt") as f:
        calls = json.load(f)["calls"]
    assert len(calls) == 1000
    for c in calls:
        plane = tuple(c["plane"]) if c["plane"] is not None else None
        out = B.offsets_for(as_box(c["target"]), [as_box(b) for b in c["others"]], c["axis"], c["length"],
                            c["min_overlap"], plane)
        assert out == c["out"]
        named = B.named_offsets_for(as_box(c["target"]), [as_box(b) for b in c["others"]], c["axis"], c["length"],
                                    c["min_overlap"], plane)
        assert [o for o, _, _ in named] == c["out"]  # one name per offset, same offsets


# --- line 3: replay ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", FIXTURES)
def test_replay(name):
    brief = brief_of(name)
    for seed in SEEDS:
        ders: list = []
        pls = GENERATORS["beam"](brief, None, seed, derivations=ders)
        assert len(ders) == len(pls), f"{name} seed {seed}: one derivation per option"
        for pl, d in zip(pls, ders, strict=True):
            env = replay(brief, seed, d)
            before = env.placement_before_redim()
            assert before == {n: as_box(v) for n, v in d["placement"].items()}, f"{name} seed {seed}: placement"
            after = env.option()
            assert after == pl, f"{name} seed {seed}: option after re-dimensioning"
            sig = [list(c) for c in assembly_from_placement(brief, after).signature()]
            assert sig == d["signature"], f"{name} seed {seed}: signature"


# --- line 4: legal moves match the beam -----------------------------------------------------------------------------
@pytest.mark.parametrize("name", FIXTURES)
def test_legal_moves_match_beam(name):
    from spacetope.step import StepEnv

    brief = brief_of(name)
    rng = random.Random(0)
    for walk in range(50):
        env = StepEnv(brief, seed=walk % 5)
        env.reset()
        while not env.done:
            legal = env.legal()
            if not legal:
                break  # a dead end: the walk stops
            if legal[0][0].pass_ != "seed":
                ref = B.moves(brief, env.state, env.space_to_place, env.params, **env.move_context())
                assert [pl for _, pl in legal] == ref, f"{name} walk {walk}: legal moves differ from beam.moves"
            env.step(rng.choice(legal)[0])


# --- line 5: step and undo -----------------------------------------------------------------------------------------
def test_step_undo():
    from spacetope.step import StepEnv

    rng = random.Random(1)
    steps = 0
    names = [n for n in FIXTURES]
    while steps < 1000:
        env = StepEnv(brief_of(names[steps % len(names)]), seed=steps % 5)
        env.reset()
        while not env.done and steps < 1000:
            legal = env.legal_moves()
            if not legal:
                break
            snap = env.snapshot()
            env.step(rng.choice(legal))
            env.undo()
            assert env.snapshot() == snap, "undo did not restore the state"
            steps += 1
            env.step(rng.choice(env.legal_moves()))


# --- line 6: multi-level -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["two_levels_stair", "three_levels_core", "school_three_levels"])
def test_multilevel(name):
    brief = brief_of(name)
    ders: list = []
    pls = GENERATORS["beam"](brief, None, 0, derivations=ders)
    assert ders and len(ders) == len(pls)
    for pl, d in zip(pls, ders, strict=True):
        assert len(d["levels"]) == (brief.levels or 1)
        placed: dict = {}
        for lv in d["levels"]:
            for n, v in lv["fixed"].items():
                assert n in placed, f"{name}: core {n} fixed on level {lv['level']} before it was placed"
                b = placed[n]
                if brief.space(n).is_shaft:
                    assert as_box(v) == b, f"{name}: shaft {n} moved between levels"
                else:  # a legacy stack member inherits the footprint of the one below
                    assert (as_box(v).x, as_box(v).y, as_box(v).w, as_box(v).l) == (b.x, b.y, b.w, b.l)
            placed.update({n: as_box(v) for n, v in lv["placed"].items()})
        env = replay(brief, 0, d)
        assert env.option() == pl


# --- line 7: no kernel ---------------------------------------------------------------------------------------------
def test_no_kernel_import():
    code = "import sys, spacetope.step; print([m for m in sys.modules if m.split('.')[0] in ('topologicpy', 'topologic_core', 'topologic')])"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, check=True).stdout
    assert out.strip() == "[]", out
