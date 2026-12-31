"""M49 E: walls that follow the site, with four sides or more: the map, what it refuses, and the buildings."""
from __future__ import annotations

import dataclasses
import math
from pathlib import Path

import numpy as np
import pytest
import shapely
from shapely.geometry import Polygon

from spacetope import frame, gather, partition, slide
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
        assert frame.holds(q, 2400, 4800) and q.area / 1e6 < 1.3 * 2.4 * 4.8
    assert frame.holds(shapely.box(0, 0, 2400, 4800), 2400, 4800) and not frame.holds(shapely.box(0, 0, 2300, 4800), 2400, 4800)


SITES = {
    "pentagon": [(0, 0), (31, -2), (34, 13), (22, 25), (1, 22)], "hexagon": [(16, 0), (8, 13.856), (-8, 13.856), (-16, 0), (-8, -13.856), (8, -13.856)],
    "skew L": [(0, 0), (32, 3), (30, 15), (16, 13), (14, 30), (-2, 27)], "bent bar": [(0, 0), (20, 0), (40, 12), (34, 23), (17, 12), (0, 12)],
    "U": [(0, 0), (36, 2), (38, 26), (27, 26), (25, 12), (12, 11), (10, 25), (-1, 24)], "turned L": [(0, 0), (28.2, 10.2), (24.1, 21.5), (9.1, 16), (3.6, 31.1), (-9.6, 26.3)],
    "triangle": [(0, 0), (36, 0), (14, 30)], "dart": [(0, 0), (30, 0), (10, 8), (0, 24)]}


@pytest.mark.parametrize("name", SITES)
def test_a_site_of_any_shape_gets_a_board_that_covers_it_once(name):
    b = site(*SITES[name])
    f = frame.frame_of(b)
    assert f is not None and frame.why_not(b) is None
    cs = np.array(f.board.exterior.coords)[:-1]
    assert np.all(np.isclose(cs, np.roll(cs, -1, axis=0)).any(axis=1))                         # right angles only
    board = shapely.affinity.scale(f.board, 1000, 1000, origin=(0, 0))
    assert f.area(board) / 1e6 == pytest.approx(f.site.area, rel=1e-9)
    assert f.site.area + sum(m2 for _, m2 in f.cut) == pytest.approx(Polygon(SITES[name]).area, abs=0.2)
    assert (len(f.cut) > 0) == (name in ("triangle", "dart"))
    pieces = [f.polygon(shapely.box(x, y, x + 3000, y + 3000).intersection(board)) for x in range(0, int(1000 * f.w), 3000) for y in range(0, int(1000 * f.l), 3000)
              if shapely.box(x, y, x + 3000, y + 3000).intersection(board).area > 1e4 and shapely.box(x, y, x + 3000, y + 3000).intersection(board).geom_type == "Polygon"]
    assert all(p.is_valid for p in pieces)
    over = sum(p.area for p in pieces) - shapely.union_all(pieces).area
    assert abs(over) < 1e5                                                                    # no fold: nothing lies on anything else
    q = np.random.default_rng(1).uniform([0, 0], [f.w, f.l], (300, 2))
    q = np.array([p for p in q if f.board.buffer(-0.01).contains(shapely.Point(p))])
    assert np.allclose(f.back(f.out(q)), q, atol=1e-6)


def test_a_sharp_corner_is_cut_off_and_said():
    b = site(*SITES["dart"])
    warned = [p for p in gather.validate(b)[1] if p.code == "walls"]
    assert len(warned) == 2 and all(p.severity == "warning" and "stay unbuilt" in p.message for p in warned)
    assert min(frame.angles(frame._corners(frame.frame_of(b).site))) >= frame.SHARP


def test_a_site_that_cannot_be_followed_is_said_and_built_square():
    ring = [(round(20 * math.cos(2 * math.pi * k / 17), 3), round(20 * math.sin(2 * math.pi * k / 17), 3)) for k in range(17)]
    b = site(*ring)
    assert "17 corners" in frame.why_not(b) and frame.frame_of(b) is None
    warned = [p for p in gather.validate(b)[1] if p.code == "walls"]
    assert warned and warned[0].severity == "warning" and "17 corners" in warned[0].message
    done = gather.build(b, 0, steps=40, starts=1)
    assert all(x0 == x1 or y0 == y1 for p in done.layout.values() for (x0, y0), (x1, y1) in zip(p.poly.exterior.coords, p.poly.exterior.coords[1:]))


def test_an_upper_storey_and_a_path_come_back_to_the_board_of_an_elbow():
    ring = SITES["skew L"]
    b = Brief.from_dict({"name": "t", "level_height": 3.0, "walls": "follow", "spaces": [{"name": "a", "area": 20}],
                         "void": {"blocks": [{"boundary": [list(p) for p in ring], "levels": [0, 1]}, {"boundary": [[0, 0], [32, 3], [30, 15], [-1.0, 12]], "levels": [2, 2]}]},
                         "paths": [{"name": "way", "width": 2, "points": [[6, 26], [7, 8], [28, 9]]}]})
    f = frame.frame_of(b)
    s = frame.squared(b, f)
    for block, old in zip(s.void["blocks"], b.void["blocks"]):
        fine = np.array(shapely.segmentize(Polygon(block["boundary"]), 0.5).exterior.coords)
        assert Polygon(f.out(fine)).symmetric_difference(Polygon(old["boundary"]).intersection(f.site)).area < 0.2
    line = shapely.LineString([(6, 26), (7, 8), (28, 9)])
    assert max(line.distance(shapely.Point(p)) for p in f.out([q[:2] for q in s.paths[0]["points"]])) < 0.01


def test_a_room_does_not_slide_round_an_inner_corner_of_the_void():
    """Two walls that move in turn may each stay inside while together they leave the void: how far one may go depends on where the other stands."""
    void = Polygon([(0, 0), (12, 0), (12, 12), (6, 12), (6, 6), (0, 6)])
    lat = partition.lattice({0: void}, 2.0)
    p = partition.Plan(lat, [partition.Asked("a", 30, 2)], [])
    for j in (1, 2):
        for i in (3, 4, 5):                                     # right of the inner corner and below it
            p.put(p.at(0, j, i), p.ids["a"])
    w = slide.Walls(p)
    left, top = (next(corner[ax] for ring in w.rings[p.ids["a"]] for corner in ring if w.v[ax][corner[ax]] == 6000) for ax in (0, 1))
    w._bound(1, w._spans(1))
    assert w.bounds[1][top][1] == 12000
    w.v[0][left] = 5000.0                                       # now it stands under the part that is outside
    w._bound(1, w._spans(1))
    assert w.bounds[1][top][1] == 6000
    w.v[0][left], w.v[1][top] = 6000.0, 7000.0
    w._bound(0, w._spans(0))
    assert w.bounds[0][left][0] == 6000


def test_storeys_that_share_a_slanted_wall_hold_the_same_corners():
    done = gather.build(Brief.from_path(FIX / "wedge.yaml"), 0)
    rings = {n: [tuple(map(int, c)) for c in p.poly.exterior.coords[:-1]] for n, p in done.layout.items()}
    for a, A in done.layout.items():
        for b, B in done.layout.items():
            if a != b and A.z1 == B.z0:
                on = [c for c in rings[b] if c not in rings[a] and 0 < A.poly.exterior.distance(shapely.Point(c)) < 1.5]
                assert not on, (a, b, on)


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


@pytest.mark.parametrize("name", ["splayed", "wedge", "elbow", "pentagon", "plot"])
def test_rooms_follow_the_site_and_topologic_agrees(name):
    from spacetope.cells import check_sets, verify_layout
    b = Brief.from_path(FIX / f"{name}.yaml")
    done = gather.build(b, 1)
    ev = gather.evaluate(done)
    assert ev["ok"], {k: c["detail"] for k, c in ev["checks"].items() if not c["passed"]}
    assert {"shafts", "corners"} <= set(ev["checks"])
    cs = frame._corners(frame.frame_of(b).site)
    turn = lambda p, q: math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 180  # noqa: E731
    beside = []                                                         # walls near an edge of the site that run more along it than across
    for room in done.layout.values():
        ring = frame.straight(room.poly)
        for p, q in zip(ring, ring[1:] + ring[:1]):
            mid = shapely.Point((p[0] + q[0]) / 2000, (p[1] + q[1]) / 2000)
            edge = min(zip(cs, cs[1:] + cs[:1]), key=lambda e: shapely.LineString(e).distance(mid))
            off = abs((turn(p, q) - turn(*edge) + 90) % 180 - 90)
            if shapely.LineString(edge).distance(mid) < 2 and off < 45:
                beside.append(off)
    assert len(beside) >= 3 and max(beside) < 12, sorted(beside)[-3:]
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
