"""M49 E: walls that follow a site with four sides: the map, what it refuses, and the buildings."""
from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest
import shapely
from shapely.geometry import Polygon

from spacetope import frame, gather
from spacetope.brief import Brief

FIX = Path(__file__).resolve().parents[1] / "fixtures/sets"


def site(*ring, walls="follow", **more) -> Brief:
    return Brief.from_dict({"name": "t", "level_height": 3.0, "walls": walls, "void": {"blocks": [{"boundary": [list(p) for p in ring], "levels": [0, 0]}]},
                            "spaces": [{"name": "a", "area": 20}, {"name": "b", "area": 24}, {"name": "c", "area": 16}], **more})


SPLAY = ((0, 0), (30, 2), (27, 21), (3, 16))


def test_the_map_goes_there_and_back_and_keeps_lines_straight():
    f = frame.frame_of(site(*SPLAY))
    q = np.random.default_rng(1).uniform([0, 0], [f.w, f.l], (200, 2))
    assert np.allclose(f.back(f.out(q)), q, atol=1e-7)
    assert np.allclose(f.out([[0, 0], [f.w, 0], [f.w, f.l], [0, f.l]]), SPLAY)
    for line in (np.column_stack([np.full(9, 7.0), np.linspace(0, f.l, 9)]), np.column_stack([np.linspace(0, f.w, 9), np.full(9, 5.0)])):
        p = f.out(line)
        d = p[-1] - p[0]
        off = (p - p[0]) @ np.array([-d[1], d[0]])
        assert np.abs(off).max() / np.linalg.norm(d) < 1e-9


def test_area_and_shafts_are_measured_on_the_site():
    f = frame.frame_of(site(*SPLAY))
    whole = Polygon([(0, 0), (1000 * f.w, 0), (1000 * f.w, 1000 * f.l), (0, 1000 * f.l)])
    assert f.area(whole) / 1e6 == pytest.approx(Polygon(SPLAY).area)
    for at in ((3, 3), (25, 15), (14, 8)):
        w, l = f.holding(at, 2.4, 4.8)
        q = f.polygon(shapely.box(*(1000 * v for v in (at[0] - w / 2, at[1] - l / 2, at[0] + w / 2, at[1] + l / 2))))
        assert gather._holds(q, 2400, 4800) and q.area / 1e6 < 1.3 * 2.4 * 4.8
    assert gather._holds(shapely.box(0, 0, 2400, 4800), 2400, 4800) and not gather._holds(shapely.box(0, 0, 2300, 4800), 2400, 4800)


@pytest.mark.parametrize("ring, says", [
    (((0, 0), (30, 0), (40, 12), (30, 24), (0, 24)), "5 corners"), (((0, 0), (30, 0), (12, 14), (6, 14)), "corner of"), (((0, 0), (30, 0), (10, 8), (0, 24)), "convex")])
def test_a_site_that_cannot_be_followed_is_said_and_built_square(ring, says):
    b = site(*ring)
    assert says in frame.why_not(b) and frame.frame_of(b) is None
    warned = [p for p in gather.validate(b)[1] if p.code == "walls"]
    assert warned and warned[0].severity == "warning" and says in warned[0].message
    done = gather.build(b, 0, steps=40, starts=1)
    assert all(p.poly.equals(p.poly.envelope) or len(p.to_dict()["ring"]) > 4 for p in done.layout.values())


def test_a_square_site_or_a_square_wish_changes_nothing():
    ring = ((0, 0), (20, 0), (20, 12), (0, 12))
    assert frame.frame_of(site(*ring)) is None and frame.why_not(site(*ring)) is None
    assert frame.frame_of(site(*SPLAY, walls="square")) is None
    one, two = (gather.build(site(*ring, walls=w), 0, steps=40, starts=1) for w in ("square", "follow"))
    assert {n: p.to_dict() for n, p in one.layout.items()} == {n: p.to_dict() for n, p in two.layout.items()}
    assert "walls" not in site(*ring, walls="square").to_dict() and Brief.from_dict(site(*SPLAY).to_dict()).walls == "follow"
    assert [p for p in gather.validate(site(*ring, walls="round"))[1] if p.severity == "error" and p.code == "walls"]


def test_a_drawn_path_and_the_grounds_come_back_from_the_rectangle():
    b = site(*SPLAY, paths=[{"name": "way", "width": 2, "points": [[2, 8], [27, 11]]}])
    f = frame.frame_of(b)
    s = frame.squared(b, f)
    assert np.allclose(f.out([p[:2] for p in s.paths[0]["points"]]), [[2, 8], [27, 11]], atol=0.002)
    assert sorted(map(tuple, s.void["blocks"][0]["boundary"])) == sorted([(0, 0), (f.w, 0), (f.w, f.l), (0, f.l)])


@pytest.mark.parametrize("name", ["splayed", "wedge"])
def test_rooms_follow_the_site_and_topologic_agrees(name):
    from spacetope.cells import check_sets, verify_layout
    b = Brief.from_path(FIX / f"{name}.yaml")
    done = gather.build(b, 1)
    ev = gather.evaluate(done)
    assert ev["ok"], {k: c["detail"] for k, c in ev["checks"].items() if not c["passed"]}
    assert {"shafts", "corners"} <= set(ev["checks"])
    outline = shapely.union_all(list(done.grounds.values()))
    cs = frame._corners(outline)
    edges = [shapely.LineString([1000 * np.array(p), 1000 * np.array(q)]).buffer(3) for p, q in zip(cs, cs[1:] + cs[:1])
             if abs(p[0] - q[0]) > 1e-6 and abs(p[1] - q[1]) > 1e-6]
    along = sum(p.poly.boundary.intersection(e).length for p in done.layout.values() for e in edges)
    assert along > 5000                                                 # rooms stand on the oblique edges, for metres
    rooms = [s for s in done.brief.spaces if s.program == "room"]
    assert sum(abs(done.layout[s.name].area / 1e6 / (s.w * s.l) - 1) for s in rooms) / len(rooms) < 0.03
    rep = verify_layout(done.brief, done.layout)
    assert rep.ok, rep.checks
    assert check_sets(done.brief, done.sets, rep.realised)[0]


def test_stairs_are_no_larger_than_they_have_to_be():
    done = gather.build(Brief.from_path(FIX / "terraces.yaml"), 1)
    x0, y0, x1, y1 = done.layout["stair"].poly.bounds
    assert sorted((x1 - x0, y1 - y0)) == pytest.approx([2400, 4800], abs=250)
    assert dataclasses.asdict(done.brief.space("stair"))["w"] == 2.4
