"""M43 gate: a room several storeys high, the site coverage limit, and the export with one object per space.

Lines: the fixture (a hall over three storeys, an open court, a coverage limit) verifies on `cpsat`; the coverage
reported equals an independent measure of the plan; a placement over the limit is rejected by pre-verify and by verify,
and never comes back as a good option; the OBJ has one object per space and each is a closed box."""
import json
import random

import pytest
from shapely.geometry import box as rectangle
from shapely.ops import unary_union

from spacetope.brief import Brief, BriefError, load
from spacetope.circulation import BriefInvalid, prepare
from spacetope.cli import main
from spacetope.contract import EXIT_CODES
from spacetope.coverage import coverage_mm2
from spacetope.levels import assign_levels
from spacetope.pipeline import generate
from spacetope.placement import save_placement
from spacetope.preverify import preverify
from spacetope.score import METRICS, cheap_scores
from spacetope.solve.grid import Box
from spacetope.solve.registry import GENERATORS, GeneratorUnsupported
from spacetope.verify import verify

pytestmark = pytest.mark.gate_m43
PARAMS = {"k": 3, "time_limit": 20, "deterministic": True, "workers": 1}


def playhouse(fixtures_dir, **change) -> Brief:
    d = load(fixtures_dir / "tall" / "playhouse.yaml").to_dict()
    d.update(change)
    return Brief.from_dict(d)


def shapely_m2(brief, placement) -> float:
    return unary_union([rectangle(b.x, b.y, b.x1, b.y1) for n, b in placement.items() if brief.space(n).covered]).area / 1e6


@pytest.fixture(scope="module")
def options(fixtures_dir):
    brief = playhouse(fixtures_dir)
    opts, _, _ = generate(GENERATORS["cpsat"], brief, 0, PARAMS, "cpsat")
    return prepare(brief)[0], opts


# --- the fixture on cpsat ----------------------------------------------------------------------------------------
@pytest.mark.slow
def test_the_hall_is_one_cell_over_three_storeys(options):
    brief, opts = options
    assert opts and all(o.ok for o in opts), [o.report.checks for o in opts if not o.ok]
    for o in opts:
        hall = o.placement["hall"]
        assert (hall.z, hall.h) == (0, 10500)
        assert o.realised.names.count("hall") == 1
        assert [d.level for d in o.realised.doors if "hall" in (d.a, d.b)] == [0]     # it is entered from its lowest level
        assert o.scores["deviation"] < 0.1                                             # the height is not a deviation


@pytest.mark.slow
def test_coverage_is_exact_and_within_the_limit(options):
    brief, opts = options
    for o in opts:
        want = shapely_m2(brief, o.placement)
        assert o.scores["coverage_m2"] == pytest.approx(want, abs=1e-6)
        assert cheap_scores(brief, o.placement)["coverage_m2"] == o.scores["coverage_m2"]
        assert want <= brief.site["coverage_max"]
        for checks in (o.report.checks, preverify(brief, o.placement)[1]):
            assert checks["constraints"][0] and f"{want:.2f} m²" in checks["constraints"][1]


@pytest.mark.slow
def test_a_placement_over_the_limit_is_never_shown(options, fixtures_dir):
    brief, opts = options
    placement = opts[0].placement
    tight, _ = prepare(playhouse(fixtures_dir, site={"coverage_max": shapely_m2(brief, placement) - 0.01}))
    ok, checks = preverify(tight, placement)
    assert not ok and "limit" in checks["constraints"][1] and [k for k, (p, _) in checks.items() if not p] == ["constraints"]
    assert not verify(tight, placement).ok
    over, _, _ = generate(lambda *_: [placement], tight, 0, None, "stored")
    assert [o.ok for o in over] == [False] and over[0].scores == {}


@pytest.mark.slow
def test_a_limit_nothing_can_meet_is_proven(fixtures_dir, tmp_path, capsys):
    path = tmp_path / "small.yaml"
    path.write_text(playhouse(fixtures_dir, site={"coverage_max": 100}).to_yaml())   # the hall alone is 108 m2, 87.5 at least
    assert main(["generate", str(path), "--generator", "cpsat"]) == EXIT_CODES["infeasible"]
    assert json.loads(capsys.readouterr().out)["error"]["kind"] == "infeasible"


@pytest.mark.slow
@pytest.mark.parametrize("levels,least", [((0, 0, 0), 48), ((0, 1, 1), 32), ((0, 1, 2), 16)])
def test_the_solver_keeps_to_the_limit_and_reaches_it(levels, least):
    """Three rooms of 16 m2: the smallest ground they can cover is found, and a hair less is proven impossible."""
    def solve(limit):
        info: dict = {}
        brief = Brief.from_dict({"name": "stack", "levels": max(levels) + 1, "level_height": 3, "site": {"coverage_max": limit},
                                 "spaces": [{"name": f"r{i}", "w": 4, "l": 4, "tol": 0, "wishes": {"level": k}} for i, k in enumerate(levels)]})
        pls = GENERATORS["cpsat"](brief, {"k": 1, "time_limit": 20, "workers": 1, "deterministic": True}, 0, info=info)
        return info["status"], [coverage_mm2(brief, pl) / 1e6 for pl in pls]
    assert solve(least) == ("OK", [least])
    assert solve(least - 0.01) == ("INFEASIBLE", [])


# --- coverage on its own -----------------------------------------------------------------------------------------
def test_coverage_equals_an_independent_measure():
    rng = random.Random(0)
    for _ in range(200):
        n = rng.randint(1, 12)
        pl = {f"s{i}": Box(*(rng.randint(0, 9000) for _ in range(3)), *(rng.randint(1, 6000) for _ in range(3))) for i in range(n)}
        brief = Brief("r", [])
        brief.spaces = [_space(f"s{i}", covered=rng.random() < 0.8) for i in range(n)]
        assert coverage_mm2(brief, pl) == round(shapely_m2(brief, pl) * 1e6)


def _space(name, **kw):
    from spacetope.brief import Space
    return Space(name, 1, 1, 3, **kw)


@pytest.mark.parametrize("value", [0, -5, "large", True])
def test_a_bad_limit_is_a_plain_problem(fixtures_dir, value):
    with pytest.raises(BriefInvalid, match="coverage_max"):
        prepare(playhouse(fixtures_dir, site={"coverage_max": value}))


# --- the brief ---------------------------------------------------------------------------------------------------
def test_the_brief_keeps_the_new_keys(fixtures_dir):
    brief = playhouse(fixtures_dir)
    again = Brief.from_dict(brief.to_dict())
    assert again.to_dict() == brief.to_dict()
    assert again.space("hall").serves == (0, 2) and again.space("hall").h == 10.5
    assert [s.name for s in again.spaces if not s.covered] == ["court"]
    assert assign_levels(prepare(brief)[0])["hall"] == 0
    plain = load(fixtures_dir / "three_rooms.yaml").to_dict()
    assert all("covered" not in s and "serves" not in s for s in plain["spaces"])


def _with_hall(fixtures_dir, **hall) -> dict:
    d = load(fixtures_dir / "tall" / "playhouse.yaml").to_dict()
    d["spaces"][0].update(hall)
    return d


@pytest.mark.parametrize("hall,words", [({"serves": [0, 3]}, "levels 0–2"), ({"serves": [2, 1]}, "levels 2–1"),
                                        ({"wishes": {"level": 1}}, "level 1"), ({"program": "corridor"}, "corridor")])
def test_a_span_that_makes_no_sense_is_refused(fixtures_dir, hall, words):
    with pytest.raises(BriefError, match=words):
        Brief.from_dict(_with_hall(fixtures_dir, **hall))


def test_a_tall_room_needs_a_level_height(fixtures_dir):
    d = _with_hall(fixtures_dir)
    d.pop("level_height")
    with pytest.raises(BriefError, match="level_height"):
        Brief.from_dict(d)


@pytest.mark.parametrize("generator", ["beam", "treemap", "dual"])
def test_the_other_generators_say_they_cannot(fixtures_dir, generator):
    with pytest.raises(GeneratorUnsupported):
        GENERATORS[generator](prepare(playhouse(fixtures_dir))[0], None, 0)


def test_a_brief_without_a_limit_has_the_same_scores_as_before(fixtures_dir):
    from spacetope.placement import load_placement
    brief = prepare(load(fixtures_dir / "three_rooms.yaml"))[0]
    pl = load_placement(fixtures_dir / "placed" / "three_rooms.json")
    assert set(cheap_scores(brief, pl)) == set(METRICS)
    assert preverify(brief, pl)[1]["constraints"] == (True, "ok")


# --- export ------------------------------------------------------------------------------------------------------
def _objects(text: str) -> dict:
    verts, objects, cur = [], {}, None
    for ln in text.splitlines():
        key, *rest = ln.split() or [""]
        if key == "v":
            verts.append(tuple(round(float(x) * 1000) for x in rest))
        elif key == "o":
            assert rest[0] not in objects
            cur = objects[rest[0]] = {"faces": [], "groups": []}
        elif key == "g":
            cur["groups"] = rest
        elif key == "f":
            cur["faces"].append([int(x) - 1 for x in rest])
    for o in objects.values():
        o["points"] = [[verts[i] for i in f] for f in o["faces"]]
    return objects


@pytest.mark.slow
def test_export_writes_one_closed_box_per_space(options, fixtures_dir, tmp_path, capsys):
    brief, opts = options
    placement = opts[0].placement
    save_placement(placement, tmp_path / "p.json", brief.name)
    args = ["export", "--brief", str(fixtures_dir / "tall" / "playhouse.yaml"), "--placement", str(tmp_path / "p.json")]
    assert main([*args, "--per-space", str(tmp_path / "spaces.obj"), "--obj", str(tmp_path / "merged.obj")]) == 0
    assert set(json.loads(capsys.readouterr().out)) >= {"obj", "per_space"}
    objs = _objects((tmp_path / "spaces.obj").read_text())
    assert set(objs) == {s.name for s in brief.spaces}
    assert objs["hall"]["groups"] == ["room", "public"]
    for name, o in objs.items():
        b = placement[name]
        points = {p for f in o["points"] for p in f}
        assert points == {(x, y, z) for x in (b.x, b.x1) for y in (b.y, b.y1) for z in (b.z, b.z1)}
        edges = [(f[i], f[(i + 1) % len(f)]) for f in o["faces"] for i in range(len(f))]
        assert len(edges) == len(set(edges)) and {(q, p) for p, q in edges} == set(edges)   # closed, one orientation
        assert _volume(o["points"]) == b.volume()                                           # and facing outwards


def _volume(faces) -> int:
    six = 0
    for f in faces:
        for q, r in zip(f[1:], f[2:]):
            p = f[0]
            six += (p[0] * (q[1] * r[2] - q[2] * r[1]) - p[1] * (q[0] * r[2] - q[2] * r[0]) + p[2] * (q[0] * r[1] - q[1] * r[0]))
    return six // 6
