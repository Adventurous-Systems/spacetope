"""M49 C: departments. Groups in the brief, wings off a street, every group one maximal cell (docs/M49.md)."""
import copy

import pytest
import yaml
from shapely.affinity import translate

from spacetope import cells, groups, layout, volume, wings
from spacetope.brief import Brief
from spacetope.circulation import BriefInvalid, prepare
from spacetope.storeys import VolumeInvalid

BRIEFS = ("recovery", "surgery", "school", "hospital")


def load(name: str) -> Brief:
    return Brief.from_path(f"fixtures/groups/{name}.yaml")


def small(**group) -> Brief:
    return Brief.from_dict({"name": "t", "level_height": 3.3, "void": {"blocks": [{"boundary": [[0, 0], [60, 0], [60, 50], [0, 50]], "levels": [0, 0]}]},
                            "spaces": [{"name": "shop", "area": 30, "tags": ["trade"]}],
                            "groups": [{"name": "a", "circulation": "own", "spaces": [{"name": "bed", "area": 19, "count": 4},
                                                                                     {"name": "bath", "area": 4.5, "per": "bed", "via": "bed"}], **group}]})


@pytest.fixture(scope="module")
def built():
    done = {}

    def get(name: str):
        if name not in done:
            done[name] = wings.build(load(name), 0)
        return done[name]
    return get


# --- the section

def test_a_unit_type_becomes_rooms_that_know_their_group():
    b, gs, bad = groups.expand(load("hospital"))
    assert not bad and len(b.spaces) > 200
    assert gs["surgery"].circulation == "own" and gs["pharmacy"].circulation == "shared"
    assert gs["surgery/suite_2"].parent == "surgery" and len(gs["surgery/suite_2"].rooms) == 6
    assert set(gs["surgery/suite_2"].rooms) <= set(gs["surgery"].rooms), "a group holds the rooms of the groups in it"
    assert b.space("recovery_a_en_suite_3").wishes["via"] == "recovery_a_bed_3"
    assert b.space("surgery_suite_1_theatre").wishes["via"] == "surgery_suite_1_anaesthetic"


def test_a_group_takes_spaces_by_name_by_tag_and_by_count():
    b, gs, bad = groups.expand(small(tags=["trade"], count={"bed": 2}))
    assert not bad and gs["a"].rooms == ["a_bed_1", "a_bed_2", "a_bath_1", "a_bath_2", "shop"]
    assert groups.expand(small(spaces=["shop"]))[1]["a"].rooms == ["shop"]


@pytest.mark.parametrize("change, says", [
    ({"unit": "castle"}, "no unit type 'castle'"), ({"spaces": ["nowhere"]}, "not a space of this brief"), ({"hub": "desk"}, "hub 'desk'"),
    ({"level": 3}, "not one of the 1 storeys"), ({"level": [0, 1]}, "two groups"), ({"affinities": [{"near": "b"}]}, "not a group"),
    ({"count": {"sofa": 2}}, "'sofa'"), ({"colour": "red"}, "unknown key 'colour'"), ({"circulation": "none"}, "own or shared"),
    ({"spaces": [{"name": "x", "area": 9, "via": "y"}, {"name": "y", "area": 9, "via": "x"}]}, "itself entered from"),
    ({"spaces": []}, "has no rooms")])
def test_a_bad_group_is_named(change, says):
    with pytest.raises(VolumeInvalid, match=says):
        wings.build(small(**change), 0, steps=10)


def test_the_brief_goes_round_and_rooms_mode_says_where_groups_belong():
    b = load("hospital")
    assert Brief.from_dict(copy.deepcopy(b.to_dict())).to_dict() == b.to_dict()
    with pytest.raises(BriefInvalid, match="spacetope volume"):
        prepare(b)


def test_every_unit_type_says_where_its_areas_come_from():
    for name in groups.unit_names():
        assert yaml.safe_load((groups.UNITS / f"{name}.yaml").read_text()).get("source"), name


# --- the building

@pytest.mark.parametrize("name", BRIEFS)
def test_every_promise_holds_and_every_room_has_its_area(name, built):
    b = built(name)
    ev = wings.evaluate(b)
    assert ev["ok"], {k: c["detail"] for k, c in ev["checks"].items() if not c["passed"]}
    for s in b.brief.spaces:
        if s.program == "room":
            assert abs(b.layout[s.name].area / 1e6 - groups.area_of(s)) < 0.02 * groups.area_of(s), s.name


@pytest.mark.parametrize("name", ("recovery", "surgery", "school"))
@pytest.mark.parametrize("seed", (1, 2))
def test_other_seeds_pass_as_well(name, seed):
    r = volume.solve(load(name), seed=seed)
    assert r["kind"] == "wings" and r["ok"], {k: c["detail"] for k, c in r["checks"].items() if not c["passed"]}


def test_the_same_seed_gives_the_same_building(built):
    again = wings.build(load("recovery"), 0)
    assert again.pieces == built("recovery").pieces


def test_rooms_bend_round_the_rooms_in_their_corners(built):
    lay = built("recovery").layout
    bent = [n for n in lay if "_bed_" in n and "suite" not in n and len(layout.Table(lay, conformed=True).walls[n]) and lay[n].poly.area < 0.99 * lay[n].poly.convex_hull.area]
    assert len(bent) >= 12, "a bedroom bends round its en-suite"


def test_stairs_stand_in_one_place_and_the_overhang_is_reported(built):
    b = built("hospital")
    assert (b.layout["stair_1"].z0, b.layout["stair_1"].z1) == (0, 4 * 4200)
    assert [o["level"] for o in b.overhang] == [1, 2, 3] and all(o["reach"] < 12 for o in b.overhang)
    assert b.overhang[0]["area"] > 0, "surgery is wider than what stands under it"


def test_what_breaks_a_promise_is_said(built):
    b = built("surgery")
    lay = dict(b.layout)
    p = lay["surgery_linen"]
    lay["surgery_linen"] = layout.Prism(translate(p.poly, 60000, 0), p.z0, p.z1)
    got = groups.check(b.brief, b.groups, layout.Table(lay))
    assert not got["group_whole"][0] and "surgery is in 2 pieces" in got["group_whole"][1]
    assert not got["doors"][0] and "surgery_linen" in got["doors"][1]
    want = b.brief.space("surgery_bulk_store").wishes["min_width"]
    b.brief.space("surgery_bulk_store").wishes["min_width"] = 9
    try:
        assert "surgery_bulk_store is narrower than 9 m" in groups.check(b.brief, b.groups, layout.Table(b.layout))["bands"][1]
    finally:
        b.brief.space("surgery_bulk_store").wishes["min_width"] = want


# --- the kernel

@pytest.mark.slow
@pytest.mark.parametrize("name", ("surgery", "school"))
def test_every_group_is_one_maximal_cell(name, built, tmp_path):
    b = built(name)
    rep = cells.verify_layout(b.brief, b.layout)
    assert rep.ok, rep.to_dict()
    ok, detail, solids = cells.check_groups(b.brief, b.groups, rep.realised)
    assert ok and set(solids) == set(b.groups), detail
    out = cells.save_solids(rep.realised, solids, tmp_path / "x")
    assert set(out) == {"rooms", "groups", "names"}


@pytest.mark.slow
def test_a_group_in_two_pieces_is_not_one_maximal_cell(built):
    import dataclasses
    b = built("school")
    spaces = [dataclasses.replace(s, wishes={**s.wishes, "group": "science"}) if s.name == "arts_store" else s for s in b.brief.spaces]
    brief = dataclasses.replace(b.brief, spaces=spaces)         # a science store across the street, among the arts
    ok, detail, solids = cells.check_groups(brief, b.groups, cells.realise_layout(brief, b.layout))
    assert not ok and "science is 2 solids" in detail and "science" not in solids


@pytest.mark.slow
def test_rooms_come_back_when_their_rectangles_are_merged(built):
    """The independent witness: the rectangles a wing is cut into, merged by `MaximalCells`, are the rooms that were built."""
    b = built("recovery")
    count, lay, spaces = {}, {}, []
    import dataclasses
    from shapely.geometry import box
    for n, x0, y0, x1, y1, z0, z1 in b.pieces:
        count[n] = count.get(n, 0) + 1
        lay[f"{n}~{count[n]}"] = layout.Prism(box(x0, y0, x1, y1), z0, z1)
        spaces.append(dataclasses.replace(b.brief.space(n), name=f"{n}~{count[n]}", wishes={"group": n}))
    brief = dataclasses.replace(b.brief, spaces=spaces, contacts=[], door_pairs=[])
    got = cells.maximal(cells.realise_layout(brief, lay).cc, "group")
    assert set(got) == set(b.layout) and all(len(v) == 1 for v in got.values())
    from topologicpy.Cell import Cell
    for n, p in b.layout.items():
        assert abs(Cell.Volume(got[n][0]) - p.volume / 1e9) < 1e-3, n
