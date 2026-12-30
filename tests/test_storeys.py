"""The storeys of a void: paths through it, rooms settling beside them (`spacetope/storeys.py`)."""
import pytest

from spacetope import cells, storeys, volume
from spacetope.brief import Brief
from spacetope.tessellate import KINDS


def _brief(points, **extra) -> Brief:
    return Brief.from_dict({
        "name": "t", "level_height": 3.3,
        "void": {"blocks": [{"boundary": [[1, 1], [35, 1], [35, 21], [1, 21]], "levels": [0, 1]}]},
        "paths": [{"name": "route", "width": 2.2, "points": points}],
        "spaces": [{"name": "foyer", "area": 45, "affinities": [{"ground": True, "strength": "must"}]},
                   {"name": "shop", "area": 25, "affinities": [{"ground": True, "strength": "must"}]},
                   {"name": "office", "area": 25, "affinities": [{"ground": True, "strength": "must"}]},
                   {"name": "gallery_a", "area": 60, "affinities": [{"top": True, "strength": "must"}]},
                   {"name": "gallery_b", "area": 60, "affinities": [{"top": True, "strength": "must"}]}],
        "contacts": [["foyer", "route"]], **extra})


CLIMB = [[3, 8, 0], [22, 8, 0], [28, 8, 1], [28, 16, 1], [8, 16, 1]]
PLAIN = [[2, 11], [34, 11]]


def test_a_plain_path_runs_on_every_storey_with_one_stair():
    f = storeys.prepare(_brief(PLAIN))
    assert f.n == 2 and sorted(c.name for c in f.cells) == ["route_0", "route_1", "route_stair"]
    assert f.fronts == {"foyer": "route_0"}, "a contact with a path is a contact with its cell on the room's storey"


def test_a_path_that_climbs_joins_the_storeys_it_names():
    f = storeys.prepare(_brief(CLIMB))
    by = {c.name: c for c in f.cells}
    assert (by["route_0"].k0, by["route_0"].k1) == (0, 0) and (by["route_1"].k0, by["route_1"].k1) == (1, 1)
    assert (by["route_stair"].program, by["route_stair"].k0, by["route_stair"].k1) == ("stair", 0, 1)


def test_bad_paths_and_a_missing_void_are_named():
    with pytest.raises(storeys.VolumeInvalid, match="two points"):
        storeys.prepare(_brief([[1, 1]]))
    d = _brief(PLAIN).to_dict()
    del d["void"]
    with pytest.raises(storeys.VolumeInvalid, match="needs a void"):
        storeys.prepare(Brief.from_dict(d))


def test_moving_the_path_moves_the_rooms_and_a_pinned_one_stays():
    a = volume.solve(_brief(PLAIN), "power", 0)
    assert volume.solve(_brief([[2, 6], [34, 14]]), "power", 0)["cells"] != a["cells"]
    pos = {n: tuple(v) for n, v in a["positions"].items()}
    pos["shop"] = (pos["shop"][0] + 1.5, pos["shop"][1], pos["shop"][2])
    assert tuple(volume.solve(_brief(PLAIN), "power", 0, positions=pos, pins=("shop",))["positions"]["shop"]) == pos["shop"]


@pytest.mark.slow
@pytest.mark.parametrize("kind", KINDS)
def test_cells_beside_a_climbing_path_become_a_cell_complex(kind):
    f = storeys.prepare(_brief(CLIMB), 0)
    pos = volume.relax(f, 0)
    rep = cells.verify_layout(f.brief, volume.build(f, pos, kind))
    failed = {k: d for k, (p, d) in rep.checks.items() if not p and k in ("built", "cell_count", "no_slivers", "contacts", "dictionaries")}
    assert not failed, failed
