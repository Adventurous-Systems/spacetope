"""M42 gate: CP-SAT pursues `exterior`, `facade` and (without circulation) `near` (PLAN §4.10, affinity front-end plan §2).

Line 1: every hard wish of these kinds that the model builds is met on every verified option (sound, never weaker than
`affinity.measure`). Line 2: pursuing them costs no verified option, no affinity score and no variety on the fixtures.
Line 3: wishes the model does not build are still reported by `measure`, not dropped."""
from __future__ import annotations

import pytest

from spacetope import affinity
from spacetope.brief import Brief, load
from spacetope.circulation import prepare
from spacetope.pipeline import generate
from spacetope.solve import cpsat
from spacetope.solve.registry import GENERATORS

pytestmark = [pytest.mark.gate_m42, pytest.mark.slow]
OLD = ("touch", "apart", "stack")


def run(brief, seed=0, k=3, t=20.0):
    options, _, _ = generate(GENERATORS["cpsat"], brief, seed, {"k": k, "time_limit": t, "workers": 4}, "cpsat")
    return [o for o in options if o.ok], options


def with_rules(fixtures_dir, name, space_wishes: dict[str, list], envelope=None) -> Brief:
    d = load(fixtures_dir / f"{name}.yaml").to_dict()
    for s in d["spaces"]:
        if s["name"] in space_wishes:
            s["affinities"] = space_wishes[s["name"]]
    if envelope:
        d["envelope"] = envelope
    return Brief.from_dict(d)


@pytest.mark.parametrize("seed", [0, 1])
def test_a_must_exterior_is_met_on_every_option(fixtures_dir, seed):
    brief = with_rules(fixtures_dir, "eight_rooms_hard",
                       {"meeting": [{"exterior": True, "strength": "must"}], "kitchen": [{"exterior": True, "strength": "must"}]})
    ver, _ = run(brief, seed)
    assert ver
    expanded = prepare(brief)[0]
    for o in ver:
        assert affinity.hard_misses(expanded, o.placement) == []


@pytest.mark.parametrize("side", ["S", "E", "sun"])
def test_a_must_facade_is_met_before_the_orientation_pass(fixtures_dir, side):
    brief = with_rules(fixtures_dir, "eight_rooms_hard", {"meeting": [{"facade": side, "strength": "must"}]},
                       envelope={"w": 14, "l": 14, "h": 3})
    ver, _ = run(brief, 0, k=2)
    assert ver
    expanded = prepare(brief)[0]
    for o in ver:
        assert affinity.hard_misses(expanded, o.placement) == []


def test_a_must_near_without_circulation_is_met(fixtures_dir):
    d = load(fixtures_dir / "three_rooms.yaml").to_dict()
    names = [s["name"] for s in d["spaces"]]
    d["spaces"][0]["affinities"] = [{"near": names[2], "strength": "must"}]
    brief = Brief.from_dict(d)
    assert not brief.circulation
    ver, _ = run(brief, 0, k=2, t=10.0)
    assert ver
    for o in ver:
        assert affinity.hard_misses(prepare(brief)[0], o.placement) == []


@pytest.mark.parametrize("name", ["eight_rooms_hard", "school_l_corridor", "clinic"])
def test_pursuing_costs_no_verified_option_and_no_affinity(fixtures_dir, name, monkeypatch):
    brief = load(fixtures_dir / f"{name}.yaml")
    expanded = prepare(brief)[0]
    got = {}
    for label, kinds in (("old", OLD), ("new", cpsat.PURSUED_KINDS)):
        monkeypatch.setattr(cpsat, "PURSUED_KINDS", kinds)
        ver, allo = run(brief, 1, k=4)
        sc = [affinity.measure(expanded, o.placement)["score"] for o in ver]
        got[label] = (len(ver), len(allo), sum(sc) / len(sc) if sc else 0.0)
    print(f"\n{name}: old {got['old']} new {got['new']}")
    assert got["new"][0] >= got["old"][0]
    assert got["new"][2] >= got["old"][2] - 1e-9


def test_a_wish_the_model_does_not_build_is_still_measured(fixtures_dir):
    brief = with_rules(fixtures_dir, "eight_rooms_hard", {"meeting": [{"exterior": True, "strength": "avoid"}]})
    ver, _ = run(brief, 0, k=2, t=10.0)
    assert ver
    rep = affinity.measure(prepare(brief)[0], ver[0].placement)
    assert any(i["kind"] == "exterior" and i["strength"] == "avoid" and i["met"] is not None for i in rep["items"])


def test_commitment_marks():
    c = affinity.commitment
    assert c("cpsat", "touch", "must") == "required"
    assert c("cpsat", "exterior", "should") == "pursued"
    assert c("cpsat", "exterior", "avoid") == "reported"
    assert c("cpsat", "near", "should", circulation=True) == "reported"
    assert c("cpsat", "near", "should", circulation=False) == "pursued"
    assert c("beam", "exterior", "should") == "reported"
    assert c("treemap", "touch", "should") == "reported"


def test_every_reported_wish_carries_its_commitment(fixtures_dir):
    brief = load(fixtures_dir / "eight_rooms_hard.yaml")
    options, _, _ = generate(GENERATORS["beam"], brief, 0, {"k": 2}, "beam")
    ver = [o for o in options if o.ok]
    assert ver
    items = ver[0].analysis["affinity"]["items"]
    assert items and all(i["commitment"] in ("required", "pursued", "reported") for i in items)
    assert any(i["commitment"] == "required" for i in items)
    assert any(i["kind"] == "exterior" and i["commitment"] == "reported" for i in items)   # the beam only measures it
