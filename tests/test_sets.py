"""M49 J: sets of spaces: what is written, what is laid out, and what topologic says about it."""
from __future__ import annotations

import dataclasses
import random
from pathlib import Path

import pytest

from spacetope import gather, partition, sets
from spacetope.brief import Brief
from spacetope.circulation import BriefInvalid, prepare
from spacetope.layout import Table
from spacetope.storeys import VolumeInvalid

FIX = Path(__file__).resolve().parents[1] / "fixtures"


def brief(*rows, spaces=None, **more) -> Brief:
    return Brief.from_dict({"name": "t", "level_height": 3.0, "void": {"blocks": [{"boundary": [[0, 0], [14, 0], [14, 10], [0, 10]], "levels": [0, 0]}]},
                            "spaces": spaces or [{"name": "a", "area": 12, "tags": ["wet", "quiet"]}, {"name": "b", "area": 14, "tags": ["wet"]},
                                                 {"name": "c", "area": 16, "tags": ["quiet"]}, {"name": "d", "area": 18}], "sets": list(rows), **more})


def named(b: Brief) -> dict:
    return {s.name: s for s in sets.read(b)[0]}


# --- what is written

def test_a_tag_is_a_set_and_a_space_may_be_in_several():
    got = named(brief())
    assert got["wet"].spaces == ("a", "b") and got["quiet"].spaces == ("a", "c")
    assert not got["wet"].whole and not got["wet"].written


def test_the_algebra():
    got = named(brief({"name": "both", "all": ["wet", "quiet"]}, {"name": "either", "any": ["wet", "quiet"]}, {"name": "rest", "not": ["either"]},
                      {"name": "dry_quiet", "any": ["quiet"], "not": ["wet"]}, {"name": "more", "spaces": ["d"], "any": ["both"]}))
    assert [got[k].spaces for k in ("both", "either", "rest", "dry_quiet", "more")] == [("a",), ("a", "b", "c"), ("d",), ("c",), ("a", "d")]


def test_a_set_is_whole_when_it_says_so_or_when_its_spaces_ask_for_each_other():
    assert named(brief({"name": "x", "spaces": ["a", "d"], "cohesion": "whole"}))["x"].strength == "must"
    near = named(brief({"name": "x", "spaces": ["a", "d"], "near": True}))["x"]
    assert near.whole and near.strength == "should"
    rule = {"affinities": [{"tag": "wet", "rule": "cluster", "strength": "should"}]}
    assert named(brief(**rule))["wet"].whole and not named(brief(**rule))["quiet"].whole
    assert not named(brief({"name": "wet", "any": ["wet"], "cohesion": "loose"}, **rule))["wet"].whole     # what is written wins
    joined = named(brief({"name": "x", "spaces": ["a", "b", "c"]}, contacts=[["a", "b"], ["b", "c"]]))["x"]
    assert joined.whole and joined.strength == "must"
    assert not named(brief({"name": "x", "spaces": ["a", "b", "c"]}, contacts=[["a", "b"]]))["x"].whole      # c asks for nobody


@pytest.mark.parametrize("row, code", [
    ({"spaces": ["a"]}, "set_entry"), ({"name": "x", "spaces": ["z"]}, "set_space"), ({"name": "x", "any": ["dry"]}, "set_reference"),
    ({"name": "x", "colour": 1, "spaces": ["a"]}, "set_entry"), ({"name": "x", "spaces": ["a"], "cohesion": "firm"}, "set_cohesion"),
    ({"name": "x", "spaces": ["a", "b"], "near": True, "cohesion": "loose"}, "set_cohesion"), ({"name": "x", "spaces": ["a"], "strength": "never"}, "set_strength"),
    ({"name": "x", "spaces": 3}, "set_entry")])
def test_what_is_written_wrongly_is_said(row, code):
    assert code in {p.code for p in sets.read(brief(row))[1]}
    with pytest.raises(VolumeInvalid):
        gather.build(brief(row))


def test_a_whole_set_that_may_not_touch_is_refused_before_it_is_drawn():
    b = brief({"name": "x", "spaces": ["a", "b", "c"], "cohesion": "whole"},
              affinities=[{"between": ["c", "a"], "kind": "apart", "strength": "must"}, {"between": ["c", "b"], "kind": "touch", "strength": "never"}])
    bad = [p for p in sets.read(b)[1] if p.code == "set_conflict"]
    assert bad and bad[0].severity == "error" and "keep c away" in bad[0].message
    through = dataclasses.replace(b, affinities=b.affinities[:1])        # c can still join through b
    assert not [p for p in sets.read(through)[1] if p.code == "set_conflict"]


def test_atoms_and_suggestions():
    b = brief(contacts=[["a", "b"], ["b", "c"], ["a", "c"]])
    assert sets.atoms(sets.read(b)[0], ["a", "b", "c", "d"]) == {("wet", "quiet"): ["a"], ("wet",): ["b"], ("quiet",): ["c"], (): ["d"]}
    assert sets.suggest(b) == [{"name": "suggested_1", "spaces": ["a", "b", "c"], "near": True}]
    assert sets.suggest(dataclasses.replace(b, sets=[{"name": "x", "spaces": ["a", "b", "c"]}])) == []


def test_the_brief_keeps_its_sets_and_the_box_generators_send_it_on():
    b = Brief.from_path(FIX / "sets/properties.yaml")
    assert Brief.from_dict(b.to_dict()).sets == b.sets
    with pytest.raises(BriefInvalid, match="has sets"):
        prepare(b)


# --- the search

def test_the_bill_never_drifts_and_nothing_is_ever_in_two_pieces():
    for f in ("sets/terraces", "volume/stepped"):         # sets over storeys; a double-height room
        b = Brief.from_path(FIX / f"{f}.yaml")
        ss = gather.validate(b)[0]
        p = partition.search(b, ss, gather._start(b, ss, 3), 3, 4000)
        assert p.bill == pytest.approx(p.recount(), abs=1e-6)
        assert all(p.joined(a) for a in range(1, p.N) if p.cells[a])
        assert all(len(p.cells[p.ids[r.name]]) % r.storeys == 0 for r in p.rooms)


def test_a_move_that_is_taken_back_leaves_no_trace():
    b = Brief.from_path(FIX / "sets/ring.yaml")
    ss = gather.validate(b)[0]
    p = partition.search(b, ss, gather._start(b, ss, 0), 0, 500)
    rng = random.Random(1)
    rooms = list(range(p.first_room, p.N))
    for _ in range(40):
        own, bill = list(p.own), p.bill
        x, y = rng.sample(rooms, 2)
        p.swap(x, y)
        p.swap(x, y)
        assert p.own == own and p.bill == pytest.approx(bill, abs=1e-6)


# --- buildings

@pytest.mark.parametrize("name", ["overlap", "ring", "properties", "terraces"])
def test_overlapping_sets_are_laid_out_and_topologic_agrees(name):
    from spacetope.cells import check_sets, verify_layout
    b = gather.build(Brief.from_path(FIX / f"sets/{name}.yaml"), seed=1)
    ev = gather.evaluate(b)
    assert ev["ok"], {k: c["detail"] for k, c in ev["checks"].items() if not c["passed"]}
    assert all(r["met"] is not False for r in ev["sets"])
    rep = verify_layout(b.brief, b.layout)
    assert rep.ok, rep.checks
    ok, detail, solids = check_sets(b.brief, b.sets, rep.realised)
    assert ok, detail
    assert {s.name for s in b.sets if s.whole} <= set(solids)


def test_a_loose_set_may_be_many_bodies_and_a_broken_whole_one_fails():
    b = gather.build(Brief.from_path(FIX / "sets/properties.yaml"), seed=1)
    t = Table(b.layout, conformed=True)
    far = max((q for q in b.sets if not q.whole), key=lambda q: len(sets.pieces(q, b.brief, t)))
    assert len(sets.pieces(far, b.brief, t)) > 1
    assert sets.check(sets.report(b.brief, [far], t))[0]
    assert not sets.check(sets.report(b.brief, [dataclasses.replace(far, whole=True, strength="must")], t))[0]


def test_same_seed_same_building_with_or_without_workers():
    b = Brief.from_path(FIX / "sets/overlap.yaml")
    one, two = gather.build(b, seed=2, steps=60), gather.build(b, seed=2, steps=60, workers=2)
    assert {n: p.to_dict() for n, p in one.layout.items()} == {n: p.to_dict() for n, p in two.layout.items()}


def test_areas_are_the_walls_not_the_units():
    b = gather.build(Brief.from_path(FIX / "sets/overlap.yaml"), seed=1)
    off = [abs(b.layout[s.name].area / 1e6 / (s.w * s.l) - 1) for s in b.brief.spaces if s.program == "room"]
    assert sum(off) / len(off) < 0.03


def test_circulation_is_as_short_as_the_plan_allows():
    r = gather.solve(brief({"name": "x", "any": ["wet"], "cohesion": "whole"}), seed=0)
    assert r["ok"] and r["scores"]["circulation_share"] < 0.2


def test_the_volume_solver_reads_any_brief_as_sets():
    from spacetope import volume
    b = Brief.from_path(FIX / "volume/affinity_play.yaml")
    r = volume.solve(b, "sets")
    assert r["kind"] == "sets" and {s["name"] for s in r["sets"]} == {"noisy", "quiet"}
    assert volume.solve(b, "power")["kind"] == "power"


def test_doors_are_read_the_same_way_without_any_set():
    """A brief without tags or sets has none after it is laid out either, and its rooms still open onto the circulation that was found."""
    b = Brief.from_path(FIX / "sets/overlap.yaml")
    b = dataclasses.replace(b, sets=[], affinities=[], spaces=[dataclasses.replace(s, tags=()) for s in b.spaces])
    done = gather.build(b, 0, steps=60)
    g = Table(done.layout, conformed=True).walk(done.brief)
    rooms = {s.name for s in done.brief.spaces if s.program == "room"}
    asked = {frozenset(c) for c in done.brief.contacts}
    assert not done.brief.sets and all(frozenset(e) in asked for e in g.edges if set(e) <= rooms)
