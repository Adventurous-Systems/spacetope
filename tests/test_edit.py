"""M49 F: walls and corridors dragged by hand."""
import json
import math
from pathlib import Path

import pytest
import shapely
from shapely.geometry import Polygon

from spacetope import edit, gather
from spacetope.brief import Brief
from spacetope.cells import verify_layout
from spacetope.layout import Table

COUNT = {}


def built(name: str) -> gather.Building:
    """A plan to drag at. It is kept as a file: what an edit does must not depend on what the search draws today."""
    if name not in COUNT:
        d = json.loads(Path(f"tests/golden/edit/{name}.json").read_text())
        COUNT[name] = edit.building(Brief.from_dict(d["brief"]), {n: gather.Prism.from_dict(q) for n, q in d["layout"].items()})
    return COUNT[name]


def verdict(b):
    return {k: d for k, (ok, d) in gather.checks(b, Table(b.layout, conformed=True)).items() if not ok}


def exact(b):
    """No space overlaps another, and no slit is left between two."""
    for k in b.grounds:
        qs = list(edit._stands(b, k).values())
        one = shapely.union_all(qs)
        assert abs(one.area - sum(q.area for q in qs)) < 1
        assert one.buffer(20, join_style="mitre").buffer(-20, join_style="mitre").difference(one).area < 2000
        assert all(v == int(v) for q in qs for v in shapely.get_coordinates(q).ravel())


def inner_wall(b):
    return max((w for w in edit.walls(b) if w["b"] and not w["fixed"] and not any("circulation" in n for n in (w["a"], w["b"]))), key=lambda w: math.dist(w["p"], w["q"]))


# ----------------------------------------------------------------------------- reading a corridor

def test_a_corridor_is_read_as_legs():
    ell = Polygon([(0, 0), (10000, 0), (10000, 8000), (8000, 8000), (8000, 2000), (0, 2000)])
    w = edit.way(ell)
    assert sorted(round(q) for _, _, q in w.legs) == [2000, 2000]
    assert sorted((round(x), round(y)) for x, y in w.nodes) == [(0, 1000), (9000, 1000), (9000, 8000)]
    tee = Polygon([(0, 0), (20000, 0), (20000, 2000), (11000, 2000), (11000, 9000), (9000, 9000), (9000, 2000), (0, 2000)])
    w = edit.way(tee)
    assert len(w.legs) == 3 and len(w.nodes) == 4           # the long leg is cut where the other joins it
    wide = Polygon([(0, 0), (12000, 0), (12000, 4500), (9000, 4500), (9000, 1500), (0, 1500)])
    assert len(edit.way(wide).legs) == 2                    # a short wide leg is one too


def test_redraw_keeps_what_is_not_held():
    w = edit.way(Polygon([(0, 0), (10000, 0), (10000, 8000), (8000, 8000), (8000, 2000), (0, 2000)]))
    m = next(i for i, (a, z, _) in enumerate(w.legs) if abs(w.nodes[a][1] - w.nodes[z][1]) < 1)
    up = edit.redraw(w, {"leg": m, "by": [5, 1], "style": "shift"})
    assert sorted((round(x), round(y)) for x, y in up.nodes) == [(0, 2000), (9000, 2000), (9000, 8000)]       # sideways only, and the other leg got shorter
    assert len(edit.redraw(w, {"leg": m, "by": [0, 1], "style": "jog"}).legs) == 6
    bent = edit.redraw(w, {"leg": m, "at": [4, 1], "by": [0, 1], "style": "bend"})
    assert (4000, 2000) in [(round(x), round(y)) for x, y in bent.nodes] and len(bent.legs) == 3
    end = next(i for i, v in enumerate(w.nodes) if round(v[0]) == 0)
    assert min(x for x, _ in edit.redraw(w, {"node": end, "by": [-2, 3]}).nodes) == pytest.approx(-2000)      # along its own direction only


# ----------------------------------------------------------------------------- walls

def test_a_wall_moves_floor_from_one_space_to_the_other():
    b = built("overlap")
    w = inner_wall(b)
    new, told = edit.apply(b, {"kind": "wall", **w, "by": 0.5}, adjust=False)
    d = {n: (new.layout[n].area - b.layout[n].area) / 1e6 for n in b.layout}
    assert d[w["a"]] == pytest.approx(told["went"] * math.dist(w["p"], w["q"]), abs=0.02) and d[w["a"]] == pytest.approx(-d[w["b"]], abs=1e-6)
    assert all(abs(v) < 1e-9 for n, v in d.items() if n not in (w["a"], w["b"]))
    exact(new)


def test_a_wall_stops_before_a_room_is_used_up():
    b = built("overlap")
    w = inner_wall(b)
    new, told = edit.apply(b, {"kind": "wall", **w, "by": 30}, adjust=False)
    assert told["stopped"] and 0 < told["went"] < 30
    assert edit._roomy(new.layout[w["b"]].poly)
    exact(new)


def test_the_others_make_up_for_it_and_the_wall_stays():
    b = built("overlap")
    w = inner_wall(b)
    new, told = edit.apply(b, {"kind": "wall", **w, "by": 1.0})
    assert not verdict(new)
    n = (w["q"][1] - w["p"][1], w["p"][0] - w["q"][0])
    long = math.hypot(*n)
    off = lambda v: ((v[0] - w["p"][0]) * n[0] + (v[1] - w["p"][1]) * n[1]) / long  # noqa: E731
    assert any({q["a"], q["b"]} == {w["a"], w["b"]} and abs(off(q["p"]) - told["went"]) < 0.002 for q in edit.walls(new))
    exact(new)


def test_a_stair_and_its_walls_stay():
    b = built("plot")
    w = next(w for w in edit.walls(b) if w["fixed"])
    with pytest.raises(edit.EditRefused, match="stays where it is"):
        edit.apply(b, {"kind": "wall", **w, "by": 0.5})
    with pytest.raises(edit.EditRefused, match="not in the plan"):
        edit.apply(b, {"kind": "wall", **w, "p": [0, 0], "by": 0.5})


# ----------------------------------------------------------------------------- corridors

@pytest.mark.parametrize("e", [{"leg": 0, "by": [0, 1.5], "style": "shift"}, {"leg": 0, "by": [0, 1.5], "style": "jog"}, {"leg": 0, "by": [0, 1.5], "style": "bend"},
                               {"leg": 0, "width": 1.6}, {"leg": 0, "width": 2.8}])
def test_a_corridor_is_changed_and_every_room_has_its_area_again(e):
    b = built("overlap")
    new, told = edit.apply(b, {"kind": "way", "space": "circulation_0", **e})
    assert told["stopped"] is None and not {k: v for k, v in verdict(new).items() if k != "way_in"}
    before, after = edit.handles(b)["ways"][0], edit.handles(new)["ways"][0]
    assert before != after
    if "width" in e:
        assert min(q[2] for q in after["legs"]) == pytest.approx(e["width"], abs=0.01)
    exact(new)


def test_a_loose_end_gets_longer_and_shorter():
    b = built("overlap")
    way = edit.handles(b)["ways"][0]
    (x0, y0), (x1, _) = (way["nodes"][i] for i in way["legs"][0][:2])
    end = way["legs"][0][1]
    s = 1 if x1 > x0 else -1
    for by in (0.6, -0.6):
        new, told = edit.apply(b, {"kind": "way", "space": way["space"], "node": end, "by": [s * by, 0.4]}, adjust=False)
        a = (new.layout[way["space"]].area - b.layout[way["space"]].area) / 1e6
        assert a == pytest.approx(by * way["legs"][0][2], abs=0.05)
        exact(new)


@pytest.mark.parametrize("name", ["elbow", "splayed", "overlap", "plot"])
def test_floor_a_corridor_leaves_goes_to_the_rooms(name):
    """On slanted plans a wall is straight only to the millimetre; a room that seemed not to touch the free floor once left it empty."""
    b = built(name)
    for way in edit.handles(b)["ways"]:
        for m in range(len(way["legs"])):
            for style in edit.STYLES:
                for by in ([1.2, 0.8], [-0.7, -0.7]):
                    try:
                        new, _ = edit.apply(b, {"kind": "way", "space": way["space"], "leg": m, "by": by, "style": style}, adjust=False)
                    except edit.EditRefused:
                        continue
                    was, now = (shapely.union_all(list(edit._stands(x, way["level"]).values())) for x in (b, new))
                    empty = [q for q in edit._parts(was.difference(now)) if not q.buffer(-100).is_empty and q.buffer(5).intersection(now.boundary).length > 0.7 * q.length]
                    assert not empty, (m, style, by, [q.area / 1e6 for q in empty])


@pytest.mark.parametrize("name", ["elbow", "terraces", "plot"])
def test_edits_on_top_of_each_other_stay_exact_and_topologic_agrees(name):
    b = built(name)
    for style, by in (("jog", 0.6), ("bend", -0.8), ("shift", 0.5)):
        way = edit.handles(b)["ways"][0]
        m = max(range(len(way["legs"])), key=lambda i: math.dist(*(way["nodes"][v] for v in way["legs"][i][:2])))
        b, _ = edit.apply(b, {"kind": "way", "space": way["space"], "leg": m, "by": [by, by], "style": style})
        b, _ = edit.apply(b, {"kind": "wall", **inner_wall(b), "by": by})
        exact(b)
    rep = verify_layout(b.brief, b.layout)
    assert not {k: d for k, (ok, d) in rep.checks.items() if not ok and k not in ("reach", "affinities")}


def test_a_corridor_stops_where_it_would_be_pinched():
    b = built("overlap")
    new, told = edit.apply(b, {"kind": "way", "space": "circulation_0", "leg": 0, "by": [0, 40], "style": "shift"})
    assert told["stopped"] and told["went"] < 1
    assert "clear_width" not in verdict(new)
    for bad in ({"leg": 99, "by": [0, 1]}, {"leg": 0, "by": [0, 1], "style": "twist"}, {"leg": 0, "width": 0.2}, {"leg": 0}):
        with pytest.raises(edit.EditRefused):
            edit.apply(b, {"kind": "way", "space": "circulation_0", **bad})


def test_the_plan_goes_out_and_comes_back():
    b = built("elbow")
    h = edit.handles(b)
    c = edit.building(Brief.from_dict(h["built"]), {n: gather.Prism.from_dict(q) for n, q in h["layout"].items()})
    assert edit.handles(c)["walls"] == h["walls"]
    out = edit.solve(c.brief, c.layout, {"kind": "way", "space": "circulation_0", "leg": 0, "by": [0.3, 0.3], "style": "jog"})
    assert {"layout", "built", "walls", "ways", "cells", "checks", "scores", "edited"} <= set(out)
    assert out["sets"] and [q["name"] for q in out["sets"]] == [q["name"] for q in gather.describe(b)["sets"]]
