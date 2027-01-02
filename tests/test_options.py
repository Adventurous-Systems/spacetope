"""M50: the form of circulation, read and asked for, and several buildings for one brief (docs/M50.md)."""
import random
from dataclasses import replace

import pytest
from shapely.geometry import Polygon, box

from spacetope import cells, gather, partition, planted, shape
from spacetope.brief import Brief
from spacetope.layout import Table

SHAPES = ("straight", "L", "T", "tree", "ring")


def void(sh: str, rho: float = 0.6, seed: int = 0) -> Brief:
    return planted.as_void(*planted.plant_c(planted.PlantedCParams(shape=sh, rho=rho), seed))


@pytest.mark.parametrize("sh", SHAPES)
@pytest.mark.parametrize("seed", range(3))
def test_a_planted_way_is_read_as_what_it_is(sh, seed):
    brief, pl = planted.plant_c(planted.PlantedCParams(shape=sh), seed)
    boxes = {n: box(b.x, b.y, b.x + b.w, b.y + b.l) for n, b in pl.items()}
    assert shape.shape([q for n, q in boxes.items() if brief.space(n).program == "corridor"]) == sh
    names = list(boxes)
    assert sum(boxes[a].intersection(boxes[b]).area for i, a in enumerate(names) for b in names[i + 1:]) == 0


def test_forms_that_are_easily_mistaken():
    w = 1500
    assert shape.shape([]) == "none"
    assert shape.shape([box(0, 0, 4000, 4000)]) == "hall"
    assert shape.shape([box(0, 0, 9000, w), box(20000, 0, 29000, w)]) == "parts"
    assert shape.shape([box(0, 0, 12000, w), box(5000, w, 6500, w + 700)]) == "straight"               # a niche is not a branch
    assert shape.shape([box(0, 0, 12000, w), box(3000, w, 4500, 9000), box(3700, -7000, 5200, 0)]) == "cross"      # its arms stand a little apart
    round_about = box(0, 0, 9000, 9000).difference(box(w, w, 9000 - w, 9000 - w))
    assert shape.shape(round_about) == shape.shape(round_about, box(w, w, 9000 - w, 9000 - w)) == "ring"
    small = box(0, 0, 6500, 6500).difference(box(w, w, 5000, 5000))
    assert shape.shape(small, box(w, w, 5000, 5000)) == "ring" and shape.shape(small, Polygon()) != "ring"       # a way round nothing
    bent = Polygon([(0, 0), (8000, 0), (16000, 2000), (15640, 3460), (7820, w), (0, w)])
    assert shape.shape([bent]) == "straight"                                                             # it only follows the site


def test_the_bill_follows_the_form():
    b = void("tree")
    sets, _ = gather.validate(b)
    start = replace(gather._start(b, sets, 0), form="tree")
    p = partition.search(b, sets, start, 0, 4000)
    assert p.bill == pytest.approx(p.recount(), abs=1e-6)
    rng = random.Random(1)
    for _ in range(400):
        c = rng.choice(p.free)
        if not p.locked[c]:
            p.put(c, rng.choice([0, 1, p.own[c + 1], p.own[c - 1]]) if p.own[c + 1] >= 0 else 0)
    assert p.bill == pytest.approx(p.recount(), abs=1e-6)


@pytest.mark.parametrize("form", ["L", "T", "tree", "ring"])
def test_a_form_that_is_asked_for_is_built(form):
    b = replace(void("tree", seed=2), circulation={"form": form})
    built = gather.build(b, 0, workers=4)
    r = gather.describe(built)
    assert r["ok"], {k: c["detail"] for k, c in r["checks"].items() if not c["passed"]}
    assert r["forms"] == {0: form} and r["checks"]["form"]["passed"]


def test_an_unknown_form_is_refused():
    with pytest.raises(gather.VolumeInvalid):
        gather.build(replace(void("L"), circulation={"form": "spiral"}))


@pytest.mark.slow
def test_one_brief_gives_several_buildings_and_topologic_agrees():
    b = void("L", 0.9)
    few = [[x.layout for x in gather.options(b, 0, 6, tries=1, workers=w)] for w in (4, 3)]
    assert few[0] == few[1]                                                 # the same seed, the same buildings, whatever the number of workers
    found = gather.options(b, 0, 6, workers=4)
    assert len(found) >= 4 and len({tuple(gather.forms_of(x).values()) for x in found}) >= 3
    for x in found:
        t = Table(x.layout, conformed=True)
        assert gather.describe(x)["ok"]
        assert all(t.touch(*c)[0] >= 1100 for c in b.contacts)              # honest to every contact
    assert cells.verify_layout(found[0].brief, found[0].layout).ok


def test_a_drawn_path_is_let_go():
    b = Brief.from_path("fixtures/volume/clinic.yaml")
    free = gather.let_go(b)
    assert b.paths and not free.paths and gather._clear(free) == gather._clear(b)
    assert all(c[0] in {s.name for s in b.spaces} and c[1] in {s.name for s in b.spaces} for c in free.contacts)
    assert [c for c in b.contacts if "spine" not in c] == free.contacts
