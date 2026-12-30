"""M49 D: an option of rooms in volume: the same cells when opened, its own plan as the beginning when laid out again."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import pytest

from spacetope import carry, gather, partition
from spacetope.brief import Brief
from spacetope.circulation import prepare
from spacetope.cli import main
from spacetope.layout import Table, conform, from_placement
from spacetope.preverify import preverify
from spacetope.solve.registry import GENERATORS
from spacetope.storeys import VolumeInvalid, storey_grounds

FIX = Path(__file__).resolve().parents[1] / "fixtures"
QUICK = ["clinic", "house_ground", "two_levels_stair", "three_rooms", "network/hubs_school", "network/court_house"]
REST = ["affinity_play", "apartments_four_levels", "eight_rooms_corridor", "eight_rooms_hard", "gallery_rich", "hotel_floor", "school_l_corridor", "school_wing",
        "three_levels_core", "network/enfilade_gallery", "network/open_living", "network/ring_office", "network/tree_house"]
ALL = [*QUICK, *(pytest.param(n, marks=pytest.mark.slow) for n in REST)]


@lru_cache
def option(name: str):
    b, _ = prepare(Brief.from_path(FIX / f"{name}.yaml"))
    pl = next(p for p in GENERATORS["beam"](b, None, 0) if preverify(b, p)[0])
    return b, pl


@pytest.mark.parametrize("name", ALL)
def test_an_option_opens_as_it_is(name):
    b, pl = option(name)
    lay = from_placement(pl)
    _, r = carry.opened(b, lay)
    assert r["ok"] and r["opened"], r["checks"]
    assert {c["name"] for c in r["cells"]} == set(pl)
    assert carry.as_boxes(carry.layout_of({n: p.to_dict() for n, p in lay.items()})) == pl      # there and back over the wire
    assert set(preverify(b, pl)[1]) < set(r["checks"])


@pytest.mark.parametrize("name", ALL)
def test_the_beginning_is_the_option(name):
    """In units nobody is lost, cut in two or parted from a space they must touch."""
    b, pl = option(name)
    lay = from_placement(pl)
    asked = carry.ready(b, lay)
    s = carry.begin(b, asked, gather.validate(asked)[0], lay)
    t = Table(conform(lay), conformed=True)
    assert partition.faithful(s, [(x, y) for x, y in asked.contacts if t.touch(x, y)[0] > 0])
    p = partition._lay_down(s)
    assert all(p.joined(p.ids[s.name]) for s in b.spaces if s.is_vertical)


@pytest.mark.parametrize("name", ALL)
def test_laid_out_again_from_the_option(name):
    b, pl = option(name)
    lay = from_placement(pl)
    r = carry.solve(b, lay, 0)
    assert r["ok"], {k: c["detail"] for k, c in r["checks"].items() if not c["passed"]}
    assert {c["name"] for c in r["cells"] if c["program"] in ("room", "void")} == {s.name for s in b.spaces if s.program in ("room", "void")}
    shafts = {s.name for s in b.spaces if s.is_vertical}
    assert shafts <= {c["name"] for c in r["cells"]}
    assert 0 < r["kept"] <= 1


def test_same_seed_same_answer():
    b, pl = option("clinic")
    lay = from_placement(pl)
    one, two = carry.again(b, lay, 3, steps=60), carry.again(b, lay, 3, steps=60, workers=2)
    assert {n: p.to_dict() for n, p in one.layout.items()} == {n: p.to_dict() for n, p in two.layout.items()}


def test_the_envelope_is_the_void_and_without_one_there_is_ground_round_the_option():
    b, pl = option("clinic")
    asked = carry.ready(b, from_placement(pl))
    assert storey_grounds(asked)[0].area == pytest.approx(20 * 12)
    b, pl = option("three_rooms")
    lay = from_placement(pl)
    x0, y0, x1, y1 = (v / 1000 for v in __import__("shapely").union_all([p.poly for p in lay.values()]).bounds)
    assert storey_grounds(carry.ready(b, lay))[0].area == pytest.approx((x1 - x0 + 2 * carry.MARGIN) * (y1 - y0 + 2 * carry.MARGIN), abs=0.05)


def test_what_is_not_an_option_is_refused():
    b, pl = option("clinic")
    lay = from_placement(pl)
    with pytest.raises(VolumeInvalid, match="same spaces"):
        carry.opened(b, {n: p for n, p in list(lay.items())[1:]})
    new = carry.again(b, lay, 0, steps=60)
    bent = {n: p for n, p in new.layout.items() if len(p.to_dict()["ring"]) > 4 and abs(p.poly.envelope.area - p.area) > 1}
    if bent:
        with pytest.raises(VolumeInvalid, match="not a box"):
            carry.as_boxes(bent)


def test_command_line(tmp_path, capsys):
    assert main(["generate", str(FIX / "clinic.yaml"), "--out", str(tmp_path), "--save", "--options", "1"]) == 0
    capsys.readouterr()
    stem = str(tmp_path / "option_00")
    assert main(["volume", "--from", stem]) == 0
    assert json.loads(capsys.readouterr().out)["opened"]
    assert main(["volume", "--from", stem, "--again", "--build"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] and out["topologic"]["ok"] and "kept" in out
    assert main(["volume"]) != 0


@pytest.mark.slow
@pytest.mark.parametrize("name", ["clinic", "two_levels_stair", "apartments_four_levels", "network/court_house"])
def test_topologic_builds_the_same_cells(name):
    """Opened: every cell with the volume of its box. Laid out again: a sound complex."""
    from spacetope.cells import verify_layout
    b, pl = option(name)
    lay = from_placement(pl)
    rep = verify_layout(b, lay)
    assert all(rep.checks[k][0] for k in ("built", "cell_count", "no_slivers", "contacts", "dictionaries")), rep.checks
    done = carry.again(b, lay, 0)
    assert verify_layout(done.brief, done.layout).ok


def test_the_bill_counts_what_moved():
    b, pl = option("two_levels_stair")
    lay = from_placement(pl)
    asked = carry.ready(b, lay)
    ss = gather.validate(asked)[0]
    p = partition.search(asked, ss, carry.begin(b, asked, ss, lay), 1, 3000)
    assert p.home and p.bill == pytest.approx(p.recount(), abs=1e-6)
