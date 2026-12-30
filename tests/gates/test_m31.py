"""M31 gate, parts C1, C2, A and B, with the `network` check of D1 and the measures of D3 (docs/M31.md). The lines of the
other parts are added when they start.

`test_results_unchanged`: without look-ahead the beam is as before M31 (same baseline as M18).
`test_doors_if_needed`: a brief whose plans all passed keeps them; the others get more passing plans, as recorded in
`m31_beam_reference.json` (`python -m tests.gates.test_m31` writes it again, for a change that is meant).
`test_never_refuses_a_good_layout`: layouts made without look-ahead that pass every door check are never called broken on
the way. `test_doors_lookahead`: of those that fail, at least 90% are called broken before their last move (the line in
docs/M31.md; its 392 failing model layouts are kept in another repository, so the beam's own failures stand in).
`test_fewer_door_failures`: below 5% of the beam's options fail on doors with look-ahead, `housing` left out (see below).
`test_built`: options made with look-ahead verify in the kernel. `test_step_env`: `StepEnv` offers by the same rule, and
the beam's records replay through it.

`test_network_kinds`: one brief per kind in `fixtures/network/` verifies at least 6 of 8 options on each of seeds 0-2.
`test_span_closes_rings`: every verified ring and courtyard has a loop, also when its passages are given uneven lengths.
`test_network_check_can_fail`: the check sees a missing link, a link of the wrong kind and a ring that is not closed.

Measured 2026-12-30 on 17 fixtures (seeds 0-4) and 160 programme briefs: options failing on doors 7.6% -> 2.8%; what is
left is all `housing` plots too shallow for two flats and a corridor at nominal size. 0 of 1,095 good layouts refused.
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


# --- parts A and B: networks ---------------------------------------------------------------------------------------
NETWORKS = sorted(p.stem for p in (ROOT / "fixtures" / "network").glob("*.yaml"))


@lru_cache(maxsize=None)
def built(name, seed):
    from spacetope.pipeline import generate

    return generate(GENERATORS["beam"], load(ROOT / "fixtures" / "network" / f"{name}.yaml"), seed, None, "beam")[0]


def test_every_kind_has_a_brief():
    from spacetope.network import KINDS, declared

    assert sorted(declared(load(ROOT / "fixtures" / "network" / f"{n}.yaml"))["kind"] for n in NETWORKS) == sorted(KINDS)


@pytest.mark.parametrize("seed", (0, 1, 2))
@pytest.mark.parametrize("name", NETWORKS)
def test_network_kinds(name, seed):
    options = built(name, seed)
    ok = [o for o in options if o.ok]
    print(json.dumps({"brief": name, "seed": seed, "verified": len(ok), "options": len(options), **options[0].analysis["network"]}))
    assert len(options) == 8 and len(ok) >= 6
    for o in ok:
        assert o.report.checks["network"][0]
        assert o.realised.brief.required_pairs() <= {frozenset((c[0], c[2])) for c in contacts(o.placement)}
        if name in ("ring_office", "court_house"):
            assert o.analysis["network"]["rings"] >= 1


@pytest.mark.parametrize("name", ("ring_office", "court_house"))
def test_span_closes_rings(name):
    """The lengths are uneven on purpose: no four passages close a loop as given, so the `span` move has to fit them."""
    import random

    from spacetope.brief import Brief
    from spacetope.network import measures
    from spacetope.doors import plan_doors

    raw = load(ROOT / "fixtures" / "network" / f"{name}.yaml").to_dict()
    spans = 0
    for i in range(6):
        rng = random.Random(i)
        d = json.loads(json.dumps(raw))
        for n in d["circulation"]["network"]["nodes"]:
            n["l"] = round(rng.uniform(5, 9.5), 1)
        brief, ders = prepare(Brief.from_dict(d))[0], []
        pls = GENERATORS["beam"](brief, None, 0, derivations=ders)
        ok = [pl for pl in pls if preverify(brief, pl)[0]]
        assert len(ok) >= 6, f"{name} {i}: {len(ok)} of {len(pls)}"
        assert all(measures(brief, pl, plan_doors(brief, pl)[0])["rings"] >= 1 for pl in ok)
        spans += sum(m.align == "span" for x in ders for lv in x["levels"] for m in lv["moves"])
        for pl, x in zip(pls[:2], ders):
            assert contacts(replay(brief, json.loads(json.dumps({**x, "levels": [{**lv, "moves": [m.to_dict() for m in lv["moves"]]}
                                                                                 for lv in x["levels"]]}))).option()) == contacts(pl)
    assert spans > 0


def test_network_check_can_fail():
    from dataclasses import replace

    from spacetope.network import check

    o = next(o for o in built("ring_office", 0) if o.ok)
    brief, pl, doors = o.realised.brief, o.placement, o.realised.doors
    assert check(brief, pl, doors)[0]
    i = next(i for i, d in enumerate(doors) if d.kind == "open")
    ok, why = check(brief, pl, doors[:i] + doors[i + 1:])
    assert not ok and "is missing" in why and "not closed" in why
    ok, why = check(brief, pl, [replace(d, kind="room") if j == i else d for j, d in enumerate(doors)])
    assert not ok and "should be of kind open" in why
    moved = {**pl, "stair": replace(pl["stair"], x=pl["stair"].x + 50_000)}
    assert "does not run along" in check(brief, moved, doors)[1]


# --- when the look-ahead comes in ----------------------------------------------------------------------------------
NEEDED_REF = ROOT / "tests" / "gates" / "m31_beam_reference.json"
PLAIN_FIXTURES = sorted(p.stem for p in (ROOT / "fixtures").glob("*.yaml"))


def needed(name) -> dict:
    """The seeds 0-4 on which `name` has a plan that fails without look-ahead: how many pass before and after, and the plans."""
    from bench.beam_reference import placement_hash

    brief, out = brief_of(name, 0), {}
    for seed in range(5):
        before, now = (GENERATORS["beam"](brief, params, seed) for params in (OFF, None))
        n_before, n_now = (sum(preverify(brief, pl)[0] for pl in pls) for pls in (before, now))
        if before and n_before == len(before):
            assert placement_hash(now) == placement_hash(before), f"{name} seed {seed}: every plan passed, yet they changed"
        else:
            out[f"{name}/{seed}"] = {"before": n_before, "now": n_now, "sha256": placement_hash(now)}
    return out


@pytest.mark.parametrize("name", PLAIN_FIXTURES)
def test_doors_if_needed(name):
    got = needed(name)
    assert got == {k: v for k, v in json.loads(NEEDED_REF.read_text()).items() if k.split("/")[0] == name}
    assert all(v["now"] > v["before"] for v in got.values()), got


if __name__ == "__main__":
    NEEDED_REF.write_text(json.dumps({k: v for n in PLAIN_FIXTURES for k, v in needed(n).items()}, indent=1) + "\n")
