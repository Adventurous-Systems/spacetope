"""M30 gate, part E first (PLAN §4.9 M30; order decided 2026-12-04): any verified placement as a derivation, and
the pipeline's fallback order. The lines of parts A-D are added when those parts start.

Lines here: results unchanged (the beam, as in M18), `test_derive` (every beam option re-derives; >= 90% of verified
`cpsat` placements on `school_l_corridor`, `house_ground` and `gallery_rich` re-derive and replay to the same
signature; the share of `offset` moves is recorded), `test_stored_layouts_reproduce` (a stored `cpsat` layout gives
the same derivation in two runs at once, so under load) and `test_wings` (`school_l_corridor` has a verified option
on each of seeds 0-4 through the fallback order).

`cpsat` itself is not deterministic under load (OR-Tools 9.15 returns different tied optima; measured 2026-12-04),
and no solver setting fixed it. Decided 2026-12-04 (option a): a corpus stores each `cpsat` layout and is reproduced
from the stored layouts; `derive` and everything after it is deterministic, which the line above checks.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from spacetope.brief import load
from spacetope.circulation import prepare
from spacetope.solve.grid import Box
from spacetope.solve.registry import GENERATORS

pytestmark = [pytest.mark.gate_m30, pytest.mark.slow]
ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURES = sorted(p.stem for p in (ROOT / "fixtures").glob("*.yaml"))
SEEDS = (0, 1, 2, 3, 4)
DERIVE_CPSAT = ("school_l_corridor", "house_ground", "gallery_rich")


def brief_of(name):
    return prepare(load(ROOT / "fixtures" / f"{name}.yaml"))[0]


# --- results unchanged -------------------------------------------------------------------------------------------
def test_results_unchanged(tmp_path):
    """The beam's placements and scoreboard rows, against the same baseline as M18 (part E changes no beam code)."""
    from tests.gates.test_m18 import test_results_unchanged as m18_results_unchanged

    m18_results_unchanged(tmp_path)


# --- derive ------------------------------------------------------------------------------------------------------
def _rederives(brief, placement, seed) -> tuple[bool, int, int]:
    """(replays to the same signature, offset moves, moves)."""
    from spacetope.step import contacts, derive, replay

    d = derive(brief, placement, seed=seed)
    if d is None:
        return False, 0, 0
    moves = [m for lv in d["levels"] for m in lv["moves"]]
    env = replay(brief, d)
    same = contacts(env.placement_before_redim()) == contacts(placement)
    return same, sum(m.align == "offset" for m in moves), len(moves)


@pytest.mark.parametrize("name", FIXTURES)
def test_derive_beam(name):
    brief = brief_of(name)
    for seed in SEEDS:
        ders: list = []
        GENERATORS["beam"](brief, None, seed, derivations=ders)
        for i, d in enumerate(ders):
            pl = {n: Box(*v) for n, v in d["placement"].items()}
            ok, _, _ = _rederives(brief, pl, seed)
            assert ok, f"{name} seed {seed} option {i}: the beam's option does not re-derive"


def test_derive_cpsat():
    from spacetope.pipeline import evaluate_placements

    total = derived = offsets = moves = 0
    per: dict = {}
    for name in DERIVE_CPSAT:
        brief = brief_of(name)
        for seed in (0, 1):
            pls = GENERATORS["cpsat"](brief, None, seed)
            verified = [o.placement for o in evaluate_placements(brief, pls, "cpsat", seed) if o.ok]
            for pl in verified:
                ok, off, n = _rederives(brief, pl, seed)
                total += 1
                derived += ok
                offsets += off
                moves += n
                per.setdefault(name, [0, 0])
                per[name][0] += ok
                per[name][1] += 1
    share = offsets / moves if moves else 0.0
    print(json.dumps({"derived": derived, "verified": total, "per_fixture": per, "offset_share": round(share, 4)}))
    assert total > 0, "cpsat verified no placement"
    assert derived / total >= 0.90, f"{derived} of {total} verified cpsat placements re-derive ({per})"


# --- stored layouts reproduce ------------------------------------------------------------------------------------
_RUN = """
import hashlib, json, sys
from pathlib import Path
from spacetope.brief import load
from spacetope.circulation import prepare
from spacetope.solve.grid import Box
from spacetope.step import derive
stored = json.loads(Path(sys.argv[1]).read_text())
out = []
for fx, pls in stored.items():
    b = prepare(load(Path("fixtures") / f"{fx}.yaml"))[0]
    for raw in pls:
        d = derive(b, {n: Box(*v) for n, v in raw.items()}, seed=0)
        moves = None if d is None else [m.to_dict() for lv in d["levels"] for m in lv["moves"]]
        out.append(hashlib.sha256(json.dumps(moves, sort_keys=True).encode()).hexdigest()[:16])
print(" ".join(out))
"""


def test_stored_layouts_reproduce(tmp_path):
    """`cpsat` layouts, stored once, give the same derivations in two processes at once (each loads the machine for
    the other)."""
    from spacetope.solve.beam import box_list

    stored = {fx: [{n: box_list(b) for n, b in pl.items()} for pl in GENERATORS["cpsat"](brief_of(fx), None, 0)[:3]]
              for fx in DERIVE_CPSAT}
    path = tmp_path / "stored.json"
    path.write_text(json.dumps(stored))
    cmd = [sys.executable, "-c", _RUN, str(path)]
    procs = [subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, text=True) for _ in range(2)]
    outs = [p.communicate()[0].split() for p in procs]
    assert all(p.returncode == 0 for p in procs)
    assert len(outs[0]) == sum(len(v) for v in stored.values())
    assert outs[0] == outs[1], "a stored cpsat layout gave different derivations in two runs"


# --- wings: the fallback order -----------------------------------------------------------------------------------
def test_wings():
    from spacetope.pipeline import generate_with_fallback

    brief = brief_of("school_l_corridor")
    for seed in SEEDS:
        options = generate_with_fallback(brief, seed, cpsat_seconds=60.0)
        ok = [o for o in options if o.ok]
        assert ok, f"school_l_corridor seed {seed}: no verified option through beam then cpsat"
        assert all(o.generator in ("beam", "cpsat") for o in options)
