"""M31 gate, parts C1 and C2 first (docs/M31.md, "Order of work" 3): doors are planned with the move. The lines of the
other parts are added when they start.

`test_results_unchanged`: without `access: graph` the beam is as before M31 (same baseline as M18).
`test_never_refuses_a_good_layout`: layouts made without look-ahead that pass every door check are never called broken on
the way. `test_doors_lookahead`: of those that fail, at least 90% are called broken before their last move (the line in
docs/M31.md; its 392 failing model layouts are kept in another repository, so the beam's own failures stand in).
`test_fewer_door_failures`: below 5% of the beam's options fail on doors with look-ahead, `housing` left out (see below).
`test_built`: options made with look-ahead verify in the kernel. `test_step_env`: `StepEnv` offers by the same rule, and
the beam's records replay through it.

Measured 2026-12-30 on 17 fixtures (seeds 0-4) and 160 programme briefs: options failing on doors 7.6% -> 3.6%; what is
left is mostly `housing` plots too shallow for two flats and a corridor at nominal size. 0 of 1,095 good layouts refused.
"""
import json
from functools import lru_cache
from pathlib import Path

import pytest

from spacetope.brief import load
from spacetope.circulation import prepare
from spacetope.preverify import preverify
from spacetope.programme import sample
from spacetope.solve.beam import BeamParams, look_ahead
from spacetope.solve.registry import GENERATORS
from spacetope.step import StepEnv, contacts, replay

pytestmark = [pytest.mark.gate_m31, pytest.mark.slow]
ROOT = Path(__file__).resolve().parent.parent.parent
GROWTH = sorted(p.stem for p in (ROOT / "fixtures" / "growth").glob("*.yaml"))
ON, OFF = {"doors_ahead": True}, {"doors_ahead": False}
CASES = ([(f, s) for f in ("apartments_four_levels", "gallery_rich", "house_ground", "school_l_corridor", "two_levels_stair",
                           *(f"growth/{g}" for g in GROWTH)) for s in (0, 1, 2)]
         + [(p, s) for p in ("housing", "clinic") for s in range(12)] + [("secondary_school", 1)])


def brief_of(name, seed):
    path = ROOT / "fixtures" / f"{name}.yaml"
    return prepare(load(path) if path.exists() else sample(name, seed)[0])[0]


def test_results_unchanged(tmp_path):
    from tests.gates.test_m18 import test_results_unchanged as m18_results_unchanged

    m18_results_unchanged(tmp_path)


def _watched(brief, seed, derivation) -> tuple[bool, int | None, int]:
    """Replay a layout made without look-ahead: (passes its checks, the move after which it is called broken, moves)."""
    env = StepEnv(brief, BeamParams(**OFF), seed, derivation["grow"])
    env.reset()
    first, n = None, 0
    for m in (m for lv in derivation["levels"] for m in lv["moves"]):
        ahead = look_ahead(brief, BeamParams(**ON), env.order, env.fixed, env.envelope, env.context, env.tight)
        env.step(m)
        n += 1
        if first is None and ahead.broken({k: b for k, b in env.placement.items() if k in ahead.names}):
            first = n
    pl = env.placement_before_redim()
    return preverify(brief, pl)[0] and brief.required_pairs() <= {frozenset((c[0], c[2])) for c in contacts(pl)}, first, n


@lru_cache(maxsize=None)
def watched():
    out = []
    for name, seed in CASES:
        brief, ders = brief_of(name, seed), []
        GENERATORS["beam"](brief, OFF, seed, derivations=ders)
        out += [(name, seed, *_watched(brief, seed, d)) for d in ders]
    return out


def test_never_refuses_a_good_layout():
    good = [r for r in watched() if r[2]]
    print(json.dumps({"good layouts": len(good)}))
    assert len(good) >= 200
    assert [r for r in good if r[3] is not None] == []


def test_doors_lookahead():
    bad = [r for r in watched() if not r[2]]
    early = [r for r in bad if r[3] is not None and r[3] < r[4]]
    print(json.dumps({"failing layouts": len(bad), "called broken before the last move": len(early)}))
    assert len(bad) >= 30
    assert len(early) / len(bad) >= 0.90


def test_fewer_door_failures():
    fails = {}
    for label, params in (("without", OFF), ("with", ON)):
        checks = [preverify(b, pl)[1]["doors"][0] for name, seed in CASES if name != "housing"
                  for b in [brief_of(name, seed)] for pl in GENERATORS["beam"](b, params, seed)]
        fails[label] = 1 - sum(checks) / len(checks)
    print(json.dumps(fails))
    assert fails["with"] < 0.05 and fails["with"] < fails["without"]


@pytest.mark.parametrize("name", ("school_l_corridor", *(f"growth/{g}" for g in GROWTH)))
def test_built(name):
    from spacetope.pipeline import generate

    options = [o for s in (0, 1) for o in generate(GENERATORS["beam"], load(ROOT / "fixtures" / f"{name}.yaml"), s, ON, "beam")[0]]
    ok = [o for o in options if o.ok]
    print(json.dumps({"brief": name, "verified": len(ok), "options": len(options)}))
    assert len(options) == 16 and len(ok) >= 15


@pytest.mark.parametrize("name", GROWTH)
def test_step_env(name):
    brief = brief_of(f"growth/{name}", 0)
    env = StepEnv(brief, seed=0)
    env.reset()
    while not env.done:
        ahead, legal = env.ahead, env.legal()
        assert ahead is not None or env.state is None
        assert all(ahead.broken(pl) is None for _, pl in legal) or not any(ahead.broken(pl) is None for _, pl in legal)
        env.step(legal[0][0])
    ders: list = []
    for pl, d in zip(GENERATORS["beam"](brief, None, 0, derivations=ders), ders, strict=True):
        assert d["params"]["doors_ahead"] is True
        assert contacts(replay(brief, d).option()) == contacts(pl)
