"""M50 E: larger and fuller briefs: several storeys of many rooms in a void they nearly fill (docs/M50.md)."""
import random
from dataclasses import replace

import networkx as nx
import pytest
import shapely

from spacetope import gather, layout, partition, planted, rooms
from spacetope.brief import Brief
from spacetope.levels import assign_levels
from spacetope.preverify import preverify

SHAPES = ("L", "tree", "straight")


def building(sh: str, rooms: int = 14, levels: int = 3, seed: int = 0):
    return planted.plant_d(planted.PlantedDParams(shape=sh, rooms=rooms, levels=levels), seed)


def void(sh: str, rooms: int = 14, levels: int = 2, seed: int = 0, slack: float = 0.05) -> Brief:
    return planted.as_void(*building(sh, rooms, levels, seed), slack, True)


# ----------------------------------------------------------------------------- the planted buildings

@pytest.mark.parametrize("sh", SHAPES)
@pytest.mark.parametrize("levels", [2, 3])
def test_a_planted_building_has_its_contacts_and_no_overlap(sh, levels):
    brief, pl = building(sh, levels=levels)
    for k in range(levels):
        here = [shapely.box(b.x, b.y, b.x1, b.y1) for b in pl.values() if b.z <= k * planted.H_MM < b.z1]
        assert sum(q.area for q in here) == pytest.approx(shapely.union_all(here).area)
    for a, b in brief.contacts:
        p, q = (shapely.box(pl[n].x, pl[n].y, pl[n].x1, pl[n].y1) for n in (a, b))
        assert pl[a].z == pl[b].z and p.intersection(q).length >= planted.DOOR_RUN
    assert {n for n in pl if n in ("stair", "lift")} == ({"stair"} if levels == 2 else {"stair", "lift"})
    assert not any(s.is_circulation for s in brief.spaces) and building(sh, levels=levels) == (brief, pl)


@pytest.mark.parametrize("slack", [0.03, 0.15])
def test_the_outline_as_void_is_filled_as_far_as_said(slack):
    brief, pl = building("L")
    v = planted.as_void(brief, pl, slack, True)
    ground = gather.storey_grounds(v)
    built = shapely.union_all([shapely.box(b.x, b.y, b.x1, b.y1) for b in pl.values() if b.z == 0]).area / 1e6
    assert len(ground) == 3 and built / ground[0].area == pytest.approx(1 / (1 + slack) ** 2, abs=0.01)


# ----------------------------------------------------------------------------- volume

@pytest.fixture(scope="module")
def coarse():
    b = void("straight")
    sets, _ = gather.validate(b)
    start = gather._start(b, sets, 0)
    return b, sets, start, partition.search(b, sets, start, 0, 6000)


@pytest.mark.parametrize("sh", SHAPES)
@pytest.mark.parametrize("slack", [0.0, 0.05])
def test_a_way_is_led_through_a_void_that_is_nearly_full(sh, slack):
    """Spaces grown to their full size left no way through, and the search gave up before it began."""
    b = void(sh, levels=3, slack=slack)
    sets, _ = gather.validate(b)
    for seed in range(4):
        p = partition.search(b, sets, gather._start(b, sets, seed), seed, 50)
        assert all(p.cells[1 + k] and p.joined(1 + k) for k in range(3))
        assert all(p.cells[a] for a in range(p.first_room, p.N))


def touching(p) -> set:
    return {(a, b) for a in range(1, p.N) for b in range(a + 1, p.N) if p.side[a * p.N + b]}


def test_smaller_units_change_nobodys_neighbours(coarse):
    b, sets, start, p = coarse
    fine = partition.finer(p, start)
    q = partition._lay_down(fine)
    assert fine.lat.nx > start.lat.nx and fine.lat.ny > start.lat.ny
    assert touching(q) >= {(a, c) for a, c in touching(p) if c >= p.first_room and a < p.first_shaft or a >= p.first_room}
    for a in range(1, q.N):
        assert q.cells[a] and q.joined(a) and q.level[a] == p.level[a]
    for s, (_, _, w, l) in enumerate(start.shafts):       # no larger than it has to be: with one row less it would not hold the stair
        cs = [q.where(c) for c in q.cells[q.first_shaft + s]]
        xs, ys = ({c[i] for c in cs} for i in (2, 1))
        wide, deep = fine.lat.xs[max(xs) + 1] - fine.lat.xs[min(xs)], fine.lat.ys[max(ys) + 1] - fine.lat.ys[min(ys)]
        assert len(cs) == 2 * len(xs) * len(ys)
        assert min(wide, deep) >= 1000 * min(w, l) - 200 and max(wide, deep) >= 1000 * max(w, l) - 200


def test_the_bill_does_not_drift(coarse):
    b, sets, start, _ = coarse
    p = partition.search(b, sets, start, 1, 3000)
    rng = random.Random(3)
    assert p.bill == pytest.approx(p.recount(), abs=1e-6)
    partition.again(p, 0, {p.first_room, p.first_room + 1}, rng, 20, 5.0)
    assert p.care[p.first_room] == 3.0 and p.bill == pytest.approx(p.recount(), abs=1e-6)
    partition.again(p, 1, set(), rng, 20, 5.0)
    assert p.bill == pytest.approx(p.recount(), abs=1e-6)


def test_the_other_storey_stands_still(coarse):
    b, sets, start, _ = coarse
    p = partition.search(b, sets, start, 2, 3000)
    above = [(c, a) for c, a in enumerate(p.own) if c // p.A == 2]
    locked, free = list(p.locked), list(p.free)
    partition.again(p, 0, set(), random.Random(0), 60, 5.0)
    assert above == [(c, a) for c, a in enumerate(p.own) if c // p.A == 2]
    assert p.locked == locked and p.free == free


def test_rooms_that_must_touch_are_never_parted(coarse):
    b, sets, start, _ = coarse
    for seed in range(3):
        p = partition.search(b, sets, start, seed, 4000)
        assert all(p.level[p.ids[x]] == p.level[p.ids[y]] for x, y in b.contacts)
    group = next(g for g in nx.connected_components(nx.Graph(b.contacts)) if len(g) > 1)
    ids = [p.ids[n] for n in sorted(group)]
    here, other = p.level[ids[0]], 1 - p.level[ids[0]]
    assert p.parts((ids[0], other)) and not p.parts((ids[0], here)) and not p.parts(*((a, other) for a in ids))


def test_a_repair_that_fails_leaves_no_pieces(monkeypatch, coarse):
    """It led circulation half way to a stair, gave up, and the storey had its circulation in two."""
    b, sets, start, _ = coarse
    lead, calls = partition._carve, []

    def fails(p, rooms, hearts, oust=False):
        calls.append(len(calls))
        if len(calls) == 1:
            return lead(p, rooms, hearts, oust)
        c = next(c for c in p.free if p.own[c] >= p.first_room and not any(p.own[c + d] == 1 for d in p.D))
        p.put(c, 1)
        raise partition.VolumeInvalid([])
    monkeypatch.setattr(partition, "_carve", fails)
    monkeypatch.setattr(partition.Plan, "missing", lambda self, form=True: True)
    monkeypatch.setattr(partition.Term, "owed", property(lambda self: 1.0, lambda self, v: None), raising=False)
    p = partition.search(b, sets, start, 0, 300)
    assert len(calls) > 1 and all(p.joined(1 + k) for k in range(2))


def test_a_loose_void_keeps_its_large_units():
    b = void("L", slack=0.4)
    assert gather._start(b, gather.validate(b)[0], 0).fine is None
    assert gather._start(void("L"), [], 0).fine is not None


@pytest.mark.slow
@pytest.mark.parametrize("sh", SHAPES)
def test_two_full_storeys_are_built(sh):
    b = void(sh)
    built = gather.build(b, 0, workers=4)
    r = gather.describe(built)
    assert r["ok"], {k: c["detail"] for k, c in r["checks"].items() if not c["passed"]}


# ----------------------------------------------------------------------------- rooms

@pytest.mark.parametrize("sh", SHAPES)
@pytest.mark.parametrize("rooms", [14, 20])
def test_rooms_that_must_touch_share_a_storey(sh, rooms):
    brief, _ = building(sh, rooms)
    lv = assign_levels(brief, 0, together=True)
    size = {s.name: s.w * s.l for s in brief.spaces}
    load = [sum(size[n] for n, k in lv.items() if k == j) for j in range(3)]
    assert all(lv[a] == lv[b] for a, b in brief.contacts) and max(load) < 1.1 * min(load)
    assert any(lv[a] != lv[b] for lv in [assign_levels(brief, 0)] for a, b in brief.contacts)         # as it was, and still is for the stored plans


def test_more_contacts_than_a_storey_holds_are_cut():
    brief, _ = building("L", levels=2)
    names = [s.name for s in brief.spaces]
    chain = replace(brief, contacts=[list(c) for c in zip(names, names[1:])])
    lv = assign_levels(chain, 0, together=True)
    assert set(lv.values()) == {0, 1} and 1 <= sum(lv[a] != lv[b] for a, b in chain.contacts) <= 3


def test_a_storey_as_a_brief_of_its_own():
    brief, _ = building("L")
    b = replace(rooms.written(replace(brief, affinities=[{"tag": "wet", "rule": "stack"}, {"between": ["r0", "r1"], "kind": "near"}]), "L"))
    parts = [rooms._storey(b, k) for k in range(3)]
    names = [{s.name for s in q.spaces} for q in parts]
    assert set.union(*names) == {s.name for s in b.spaces} and set.intersection(*names) == {"stair", "lift"}
    assert sum(len(q.contacts) for q in parts) == len(b.contacts)                 # no contact reaches from one to another
    assert all(q.levels == 1 and not any("rule" in e for e in q.affinities) for q in parts)
    assert all(s.serves == (0, 0) for q in parts for s in q.spaces if s.is_vertical)


@pytest.mark.slow
def test_a_building_storey_by_storey():
    brief, _ = building("L")
    job = next(j for j in rooms._jobs(replace(brief, circulation={**brief.circulation, "form": "L"}), 0, 1))
    plans = rooms._by_storey(job)
    assert plans and plans[0].placement == rooms._by_storey(job)[0].placement
    p = plans[0]
    ok, checks = preverify(p.brief, p.placement)
    assert ok, checks
    below, above = (max(b.x1 for b in p.placement.values() if b.z <= z < b.z1) for z in (0, planted.H_MM))
    assert above <= rooms.ROOMY * below + 1
    assert p.placement["stair"].h == 3 * planted.H_MM


# ----------------------------------------------------------------------------- a door of its own

def by_hand(via: bool = False) -> gather.Building:
    """A corridor, two rooms on it, and a third that only touches the first of them."""
    spaces = [{"name": n, "area": 16} for n in "abc"]
    if via:
        spaces[2]["wishes"] = {"via": "a"}
    brief = Brief.from_dict({"name": "by_hand", "level_height": 3, "void": {"blocks": [{"boundary": [[0, 0], [8, 0], [8, 9.6], [0, 9.6]], "levels": [0, 0]}]},
                             "sets": [{"name": "all", "spaces": ["a", "b", "c"]}], "spaces": spaces, "contacts": [["a", "c"]]})
    hall = replace(brief.space("a"), name="circulation_0", program="corridor", wishes={})
    box = lambda x, y, x1, y1: layout.Prism(shapely.box(x, y, x1, y1), 0, 3000)  # noqa: E731
    plan = {"circulation_0": box(0, 0, 8000, 1600), "a": box(0, 1600, 4000, 5600), "b": box(4000, 1600, 8000, 5600), "c": box(0, 5600, 4000, 9600)}
    return gather.Building(replace(brief, spaces=[hall, *brief.spaces]), gather.validate(brief)[0], layout.conform(plan), gather.storey_grounds(brief), 3.0, [], 0.0, 0, 0)


def test_a_room_behind_another_passes_but_is_named():
    b = by_hand()
    assert gather.checks(b, layout.Table(b.layout, conformed=True))["reach"][0] and not gather.faults(b) and gather.behind(b) == ["c"]
    assert gather.describe(b)["behind"] == ["c"]
    assert gather.behind(by_hand(via=True)) == []           # the brief says so itself


def test_a_plan_with_every_room_on_circulation_comes_first(monkeypatch):
    key = {}
    for via in (False, True):
        b = by_hand(via)
        monkeypatch.setattr(gather, "_one", lambda *a, b=b: (b, {}, 0))
        key[via] = gather._try((b.brief, b.sets, 0, 1, 0, None, None))[0]
    assert key[False][:2] == key[True][:2] and key[False][2] == pytest.approx(key[True][2] + 1 / 4)
