"""Door-graph access and ways of growing (M30 A, B): the rules, without the kernel."""
from dataclasses import replace
from pathlib import Path

import pytest

from spacetope.brief import Brief, load
from spacetope.circulation import BriefInvalid, prepare
from spacetope.doors import access_problems, closed_entries, door_rule, outside_wall_mm, plan_doors, required_overlap_mm
from spacetope.pipeline import generate_with_fallback
from spacetope.preverify import preverify
from spacetope.solve.beam import BeamParams, start_lengths
from spacetope.solve.grid import Box
from spacetope.solve.multilevel import grown_ways
from spacetope.solve.registry import GENERATORS, GeneratorUnsupported
from spacetope.step import derive, replay

ROOT = Path(__file__).resolve().parent.parent
GROWTH = ROOT / "fixtures" / "growth"


def room(name, w=3, l=3, **kw):
    return {"name": name, "w": w, "l": l, "h": 3, **kw}


def small(contacts=(("hall", "a"), ("a", "b")), entry=({"space": "hall", "from": "exterior"},), a=None, **kw) -> dict:
    return {"name": "small", "levels": 1, "level_height": 3, "circulation": {"access": "graph", "entry": list(entry)},
            "spaces": [room("hall", through=True), room("a", **(a or {})), room("b")], "contacts": [list(c) for c in contacts], **kw}


def boxes(**at):
    return {n: Box(x, y, 0, 3000, 3000, 3000) for n, (x, y) in at.items()}


def messages(d) -> str:
    with pytest.raises(BriefInvalid) as e:
        prepare(Brief.from_dict(d))
    return str(e.value)


# --- the brief ------------------------------------------------------------------------------------------------------
def test_keys_survive_a_round_trip_and_expansion():
    d = small(contacts=(("hall", "a"), ("a", "b", {"door": False}), ("hall", "b")), grow="hub", order_variants=2)
    b = Brief.from_dict(d)
    assert Brief.from_dict(b.to_dict()).to_dict() == b.to_dict()
    e = prepare(b)[0]
    assert (e.access, e.grow, e.order_variants, e.no_doors) == ("graph", "hub", 2, [("a", "b")])
    assert Brief.from_dict(e.to_dict()).to_dict() == e.to_dict()


def test_a_brief_without_the_keys_writes_none_of_them():
    d = load(ROOT / "fixtures" / "clinic.yaml").to_dict()
    assert not {"grow", "order_variants"} & set(d) and not any("through" in s for s in d["spaces"])


def test_validation_messages():
    assert "b cannot be reached from an entry" in messages(small())             # only through a, which is not passable
    prepare(Brief.from_dict(small(a={"through": True})))
    assert "b has no contact" in messages(small(contacts=(("hall", "a"),)))
    assert "level 0 has no entry and no stair door" in messages(small(entry=()))
    assert "unknown space porch" in messages(small(entry=({"space": "porch"},)))
    assert "needs a contact between them" in messages(small(entry=({"space": "hall", "from": "b"},), a={"through": True}))
    assert "grow must be one of" in messages(small(a={"through": True}, grow="spiral"))
    assert "the brief has none" in messages(small(a={"through": True}, grow="core"))
    assert "order_variants" in messages(small(a={"through": True}, order_variants=9))
    d = small(a={"through": True})
    d["circulation"]["access"] = "doors"
    assert "circulation.access must be one of" in messages(d)


def test_graph_keys_under_the_corridor_rule_warn():
    d = load(ROOT / "fixtures" / "clinic.yaml").to_dict()
    d["spaces"][0]["through"] = True
    assert any(p.code == "graph_only" for p in prepare(Brief.from_dict(d))[1])


# --- one rule for doors -----------------------------------------------------------------------------------------------
def test_corridor_rule_is_the_default_case():
    b = prepare(load(ROOT / "fixtures" / "two_levels_stair.yaml"))[0]
    corridors = {s.name for s in b.spaces if s.program == "corridor"}
    rule = door_rule(b)
    assert {f.space for f in rule.fronts if f.any_of} == {s.name for s in b.spaces if s.program == "room" or s.is_shaft}
    assert all(set(f.targets) == corridors for f in rule.fronts if f.any_of)


def test_graph_rule_is_one_door_per_contact():
    b = Brief.from_dict(small(contacts=(("hall", "a"), ("a", "b", {"door": False}), ("hall", "b"))))
    assert door_rule(b).pairs == {frozenset(("hall", "a")), frozenset(("hall", "b"))}
    assert required_overlap_mm(b, "hall", "a") == 1100 and required_overlap_mm(b, "a", "b") == 1


def test_access_passes_only_through_passable_spaces():
    pl = boxes(hall=(0, 0), a=(3000, 0), b=(6000, 0))
    shut, opened = Brief.from_dict(small()), Brief.from_dict(small(a={"through": True}))
    for b, found in ((shut, ["b cannot reach an entry through doors and passable spaces"]), (opened, [])):
        doors, problems = plan_doors(b, pl)
        assert [d.pair for d in doors] == [frozenset(("hall", "a")), frozenset(("a", "b"))] and not problems
        assert [p.message for p in access_problems(b, pl, doors)] == found


@pytest.mark.parametrize("name", ("cottage", "house_stair"))
def test_cells_and_boxes_read_the_same_doors(name):
    from spacetope.doors import door_graph
    from spacetope.layout import Table, from_placement
    b = prepare(load(GROWTH / f"{name}.yaml"))[0]
    for pl in GENERATORS["beam"](b, None, 0):
        boxes_ = door_graph(b, plan_doors(b, pl)[0], pl)
        assert {frozenset(e) for e in Table(from_placement(pl)).walk(b).edges} == {frozenset(e) for e in boxes_.edges}


# --- entries ----------------------------------------------------------------------------------------------------------
def test_outside_wall():
    pl = boxes(hall=(0, 0))
    assert outside_wall_mm("hall", pl) == 3000
    ring = {**boxes(e=(3000, 0), w=(-3000, 0), n=(0, 3000)), **pl}
    assert outside_wall_mm("hall", ring) == 3000
    ring["s"] = Box(1000, -3500, 0, 3000, 3000, 3000)       # half a metre away: a slot, not a way in
    assert outside_wall_mm("hall", ring) == 1000
    ring["up"] = Box(-3000, -3500, 3000, 9000, 3000, 3000)   # another level does not stand in the way
    assert outside_wall_mm("hall", ring) == 1000


def test_closed_entry_fails_the_door_check():
    b = Brief.from_dict(small(a={"through": True}, contacts=(("hall", "a"), ("hall", "b"))))
    pl = {"hall": Box(0, 0, 0, 3000, 3000, 3000), "a": Box(3000, -3000, 0, 3000, 9000, 3000), "b": Box(-3000, -3000, 0, 3000, 9000, 3000)}
    assert closed_entries(b, pl) == [] and preverify(b, pl)[1]["doors"][0]      # its rooms are longer than asked, on purpose
    pl["b"], pl["a"] = Box(-3000, 3000, 0, 9000, 3000, 3000), Box(-3000, -3000, 0, 9000, 3000, 3000)
    assert closed_entries(b, pl) == []                       # still open to the east and west
    c = replace(b, spaces=[*b.spaces, replace(b.spaces[2], name="c"), replace(b.spaces[2], name="d")],
                contacts=[*b.contacts, ("hall", "c"), ("hall", "d")])
    pl.update(c=Box(3000, 0, 0, 3000, 3000, 3000), d=Box(-3000, 0, 0, 3000, 3000, 3000))
    ok, checks = preverify(c, pl)
    assert not ok and "hall needs 1.1 m of outside wall" in checks["doors"][1]


# --- growing ------------------------------------------------------------------------------------------------------------
def test_ways_tried():
    b = prepare(load(GROWTH / "house_stair.yaml"))[0]
    assert grown_ways(b) == ["coalesce"]
    assert grown_ways(replace(b, order_variants=4)) == ["coalesce", "corridor", "hub", "core"]
    flat = prepare(load(GROWTH / "flat_hall.yaml"))[0]
    assert grown_ways(replace(flat, order_variants=4)) == ["hub", "corridor", "coalesce"]   # no stair, so no core


def test_order_variants_keep_the_best_and_replay():
    b = replace(prepare(load(GROWTH / "house_stair.yaml"))[0], grow="hub", order_variants=3)
    ders: list = []
    pls = GENERATORS["beam"](b, None, 0, derivations=ders)
    assert len(pls) == 8 and len({d["grow"] for d in ders}) > 1
    passes = [preverify(b, pl)[0] for pl in pls]
    assert passes == sorted(passes, reverse=True) and passes[0]
    for pl, d in zip(pls, ders, strict=True):
        assert replay(b, d).option() == pl
        assert derive(b, pl, grow=d["grow"]) is not None


def test_hub_is_sized_from_the_rooms_it_serves_inside_its_band():
    b = prepare(load(GROWTH / "flat_hall.yaml"))[0]
    p = BeamParams()
    assert start_lengths(b, b.spaces, None, p, "hub") == {"fa_hall": 4400}        # wants more, the band stops it
    assert start_lengths(b, b.spaces, None, p, "corridor") == {}
    wide = replace(b, spaces=[replace(s, tol={"l": (-0.1, 1.0)}) if s.name == "fa_hall" else s for s in b.spaces])
    assert 4400 < start_lengths(wide, wide.spaces, None, p, "hub")["fa_hall"] < 8000


def test_two_levels_with_a_landing():
    lv = lambda k: {"wishes": {"level": k}}
    b = Brief.from_dict({
        "name": "two", "levels": 2, "level_height": 3, "grow": "coalesce",
        "circulation": {"access": "graph", "stairs": [{"name": "stair", "w": 1.2, "l": 3.2}], "entry": [{"space": "hall"}]},
        "spaces": [room("hall", 1.8, 4, through=True, **lv(0)), room("living", 4.5, 4, **lv(0)), room("wc", 1.2, 1.8, **lv(0)),
                   room("landing", 1.4, 3.5, through=True, **lv(1)), room("bed", 4, 3.5, **lv(1)), room("bath", 2, 2.2, **lv(1))],
        "contacts": [["hall", "stair"], ["hall", "living"], ["hall", "wc"], ["landing", "stair"], ["landing", "bed"], ["landing", "bath"]]})
    e = prepare(b)[0]
    pls = GENERATORS["beam"](e, None, 0)
    assert pls and preverify(e, pls[0])[0]
    assert {(d.a, d.b, d.level) for d in plan_doors(e, pls[0])[0] if d.kind == "stair"} == {("stair", "hall", 0), ("stair", "landing", 1)}


def test_cpsat_refuses_graph_access():
    b = prepare(load(GROWTH / "flat_hall.yaml"))[0]
    with pytest.raises(GeneratorUnsupported, match="access: graph"):
        GENERATORS["cpsat"](b, None, 0)
    assert all(o.generator == "beam" for o in generate_with_fallback(b, 0))
