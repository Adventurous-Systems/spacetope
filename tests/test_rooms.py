"""The engine of boxes: several forms of circulation for one brief (docs/M50.md C). The parts, and a few briefs end to end."""
import time
from dataclasses import replace

import pytest

from spacetope import planted, rooms, shape
from spacetope.brief import Brief, BriefError, Space
from spacetope.circulation import BriefInvalid
from spacetope.doors import required_overlap_mm
from spacetope.preverify import missing_contacts, preverify
from spacetope.solve import ways
from spacetope.solve.grid import Box, contact_area, touches

SIDES = ("+x", "-x", "+y", "-y")


def wall(pl, a, b) -> int:
    return max(touches(pl[a], pl[b], s)[0] for s in SIDES)


def brief_of(sh: str, rho: float = 0.3, seed: int = 0) -> Brief:
    return planted.plant_c(planted.PlantedCParams(shape=sh, rho=rho), seed)[0]


def without_corridors(brief: Brief) -> Brief:
    keep = [s for s in brief.spaces if s.program != "corridor"]
    names = {s.name for s in keep}
    return replace(brief, spaces=keep, contacts=[c for c in brief.contacts if set(c) <= names])


# ----------------------------------------------------------------------------- a contact is a wall, not a touch

def test_a_contact_may_ask_for_a_wall():
    b = Brief("two", [Space("a", 4, 4, 3), Space("b", 4, 4, 3), Space("c", 4, 4, 3)], contacts=[("a", "b")])
    graze = {"a": Box(0, 0, 0, 4000, 4000, 3000), "b": Box(4000, 3999, 0, 4000, 4000, 3000), "c": Box(0, 4000, 0, 3999, 4000, 3000)}
    assert missing_contacts(b, graze) == []                                     # as before: a millimetre counts
    asked = replace(b, contact_wall=1.1)
    assert missing_contacts(asked, graze) == ["a-b"]
    assert required_overlap_mm(asked, "b", "a") == 1100 and required_overlap_mm(asked, "a", "c") == 1
    assert missing_contacts(asked, {**graze, "b": Box(4000, 2900, 0, 4000, 4000, 3000)}) == []
    assert Brief.from_dict(asked.to_dict()).contact_wall == 1.1 and "contact_wall" not in b.to_dict()
    with pytest.raises(BriefError):
        replace(b, contact_wall=0)


# ----------------------------------------------------------------------------- corridors before rooms

@pytest.mark.parametrize("form", rooms.JOINS)
def test_arrangements_are_of_the_form_and_leave_wall(form):
    b = rooms.written(without_corridors(brief_of("tree")), form)
    names = ways.pieces(b)
    near = ways.joined(b, names)
    found = ways.arrangements(b, 0, 6, asked=form)
    assert found and all(ways.form(w) == form for w in found)
    assert found == ways.arrangements(b, 0, 6, asked=form)
    for w in found:
        for i, n in enumerate(names):
            for m in names[i + 1:]:
                if m in near[n]:            # an opening as wide as the corridor, round a corner
                    assert wall(w, n, m) >= 1500 and (w[n].w >= w[n].l) != (w[m].w >= w[m].l)
                else:
                    assert wall(w, n, m) == 0
    others = [s.name for s in b.spaces if s.program != "corridor"]
    assert ways.short_of_wall(b, found[0], others) <= 4000                       # a room or so: corners are counted against it


def test_a_ring_goes_round_rooms():
    b = replace(brief_of("ring", seed=2), contact_wall=1.1)
    found = ways.arrangements(rooms.asks(b)[0][1], 0, 9)
    assert found and all(ways.form(w) == "ring" for w in found)
    mine = {n: q for n, q in found[0].items()}
    x = sorted((q.x, q.x1) for q in mine.values()); y = sorted((q.y, q.y1) for q in mine.values())
    assert min(x[-1][0] - x[0][1], y[-1][0] - y[0][1]) >= 0 and len(found) == len({ways._seen(w, list(w)) for w in found})


def test_many_pieces_are_sampled_not_listed():
    halls = [Space(f"h{i}", 1.5, 10, 3, "corridor", wishes={"level": 0}) for i in range(6)]
    b = Brief("six", halls + [Space(f"r{i}", 4, 4, 3) for i in range(16)], contacts=[(f"h{i}", f"h{i + 1}") for i in range(5)])
    start = time.perf_counter()
    found = ways.arrangements(b, 0, 6)
    assert len(found) == 6 and found == ways.arrangements(b, 0, 6)
    assert time.perf_counter() - start < 60            # two runs; listing them all takes many minutes


def test_an_arrangement_fits_the_envelope_turned_if_it_must():
    b = rooms.written(without_corridors(brief_of("T")), "T")
    free = ways.arrangements(b, 0, 1, asked="T")[0]
    w, l = max(q.x1 for q in free.values()), max(q.y1 for q in free.values())
    for env in ({"w": w, "l": l, "h": 3000}, {"w": l, "l": w, "h": 3000}):
        for a in ways.arrangements(b, 0, 9, envelope=env, asked="T"):
            assert max(q.x1 for q in a.values()) <= env["w"] and max(q.y1 for q in a.values()) <= env["l"]


def test_pieces_are_as_long_as_their_rooms_need():
    small, large = without_corridors(brief_of("straight")), Brief.from_path("fixtures/house_ground.yaml")
    length = lambda b, f: sum(max(s.w, s.l) for s in rooms.written(b, f).spaces if s.program == "corridor")  # noqa: E731
    assert length(small, "straight") < length(small, "T") < length(small, "ring") * 1.5
    for form in rooms.JOINS:
        assert length(small, form) > length(large, form) * 0.9 or form == "straight"
    b = rooms.written(Brief.from_path("fixtures/two_levels_stair.yaml"), "L")
    assert ways.pieces(b, 0) == ["corridor_0_1", "corridor_0_2"] and ways.pieces(b, 1) == ["corridor_1_1", "corridor_1_2"]


def test_an_arm_ends_where_its_last_room_does():
    b = Brief("arm", [Space("hall", 1.5, 10, 3, "corridor"), Space("a", 4, 4, 3), Space("b", 4, 4, 3)], contacts=[("a", "hall"), ("b", "hall")])
    pl = {"hall": Box(0, 0, 0, 1500, 14000, 3000), "a": Box(1500, 1000, 0, 4000, 4000, 3000), "b": Box(-4000, 5000, 0, 4000, 4000, 3000)}
    cut = rooms.trimmed(b, pl)
    assert (cut["hall"].y, cut["hall"].y1) == (1000, 9000) and preverify(b, cut)[0]


# ----------------------------------------------------------------------------- end to end

def test_an_unknown_form_is_refused():
    with pytest.raises(BriefInvalid):
        rooms.options(replace(without_corridors(brief_of("L")), circulation={"form": "spiral"}))


@pytest.mark.slow
def test_an_open_brief_gives_several_forms():
    b = without_corridors(brief_of("L", 0.6))
    found = rooms.options(b, 0, 6, workers=4)
    assert len({tuple(p.forms.values()) for p in found}) >= 4
    for p in found:
        assert preverify(p.brief, p.placement)[0] and p.ok
        assert all(wall(p.placement, *c) >= 1100 for c in b.contacts)            # honest to every contact
        halls = ways.pieces(p.brief)
        assert all(any(wall(p.placement, r.name, h) >= 1100 for h in halls) for r in b.spaces)
    best = {}
    for p in found:
        best.setdefault(tuple(p.forms.values()), p.coherence["cost"])
    assert list(best.values()) == sorted(best.values())                          # the most coherent form first


@pytest.mark.slow
def test_the_same_seed_gives_the_same_plans():
    """Also the plans the exact solver mended, and whatever the number of workers."""
    b = brief_of("tree", 0.9)
    one, two = rooms.options(b, 0, 4, workers=4), rooms.options(b, 0, 4, workers=2)
    assert one and "cpsat" in {p.by for p in one}
    assert [p.placement for p in one] == [p.placement for p in two]


def test_soft_wishes_count_in_the_choice():
    """Of two plans of one form that are as coherent, the one that meets more of them."""
    b = Brief.from_path("fixtures/site/clinic.yaml")
    b = replace(b, circulation={**b.circulation, "form": "straight"})
    found = rooms.options(b, 0, 3, workers=4)
    assert found[0].wishes > 0.9 and found[0].cost == min(p.cost for p in found)
    assert rooms.Plan(b, {}, {}, {"cost": 0.2}, "beam").cost == 0.2


@pytest.mark.parametrize("form", ["T", "ring"])
def test_a_form_that_is_asked_for_is_built(form):
    d = Brief.from_path("fixtures/clinic.yaml").to_dict()
    d["circulation"]["form"] = form
    found = rooms.options(Brief.from_dict(d), 0, 3, workers=4)
    assert found and {p.forms[0] for p in found} == {form}


@pytest.mark.slow
def test_every_storey_has_the_form_and_the_stairs_reach_it():
    b = Brief.from_path("fixtures/two_levels_stair.yaml")
    found = rooms.options(b, 0, 6, workers=4)
    assert {("straight", "straight"), ("L", "L")} <= {tuple(p.forms.values()) for p in found}
    for p in found:
        for k in (0, 1):
            halls = ways.pieces(p.brief, k)
            assert all(any(contact_area(p.placement[s.name], p.placement[h], x) > 0 for h in halls for x in SIDES) for s in p.brief.spaces if s.is_shaft)


def test_pick_takes_every_form_before_a_second_of_one():
    items = [("L", {1, 2, 3}), ("L", {1, 2, 3}), ("L", {4, 5, 6}), ("T", {1, 2, 3}), ("U", {7})]
    assert shape.pick(items, lambda x: x[0], lambda x: x[1], 4) == [items[0], items[3], items[4], items[2]]


# ----------------------------------------------------------------------------- command line and service

def test_the_command_line_offers_the_forms(tmp_path, capsys):
    import json

    import jsonschema

    from spacetope import contract
    from spacetope.cli import main
    assert main(["generate", "fixtures/clinic.yaml", "--generator", "forms", "--options", "3", "--out", str(tmp_path), "--save"]) == 0
    index = json.loads((tmp_path / "options.json").read_text())
    jsonschema.validate(index, contract.schema("options"))
    assert len(index["options"]) == 3 and len({tuple(o["analysis"]["forms"].values()) for o in index["options"]}) == 3
    for o in index["options"]:
        own = json.loads((tmp_path / f"option_{o['rank']:02d}.brief.json").read_text())
        jsonschema.validate(own, contract.schema("brief"))
        assert o["ok"] and {s["name"] for s in own["spaces"]} == set(o["placement"])         # its own corridor pieces


def test_the_service_offers_the_forms():
    from fastapi.testclient import TestClient

    from backend.app.main import app
    with TestClient(app) as web:
        assert web.get("/api/health").json()["capabilities"]["forms"] == {"multi_level": True}
        brief = web.get("/api/fixtures/clinic").json()
        bid = web.post("/api/brief", json=brief).json()["brief_id"]
        job = web.post("/api/generate", json={"brief_id": bid, "generator": "forms", "seed": 0}).json()["job_id"]
        for _ in range(600):
            state = web.get(f"/api/jobs/{job}").json()
            if state["status"] not in ("queued", "running"):
                break
            time.sleep(0.2)
        assert state["status"] == "done", state
        options = web.get(f"/api/options/{job}").json()
        options = options["options"] if isinstance(options, dict) else options
        assert len({tuple(o["analysis"]["forms"].values()) for o in options}) >= 3
        for o in options:
            have = {frozenset((s[0], s[2])) for s in o["signature"]}
            assert o["ok"] and all(frozenset(c) in have for c in o["contacts"])
