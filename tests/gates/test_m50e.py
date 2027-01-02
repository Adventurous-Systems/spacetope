"""M50 E gate (docs/M50.md): larger and fuller briefs with a known answer: 24 to 39 rooms on two and three storeys, 60 % of the walls between rooms asked for.

`test_volume`: the void is the outline of the planted building and 5 % more in both directions, so nine tenths of it are needed. The engine is told nothing about corridors or storeys.
At least 11 of 12 briefs get a building that passes everything; none that passes lacks a contact, and in all of them together at most four rooms are entered through another.
`test_rooms`: the same buildings as boxes, without a void: at least 5 of 6 briefs get plans, in two forms or more, every one right in topologic with all its contacts.

Measured 2027-01-02: docs/M50.md E. The searches run side by side."""
import os
from concurrent.futures import ProcessPoolExecutor

import pytest

from spacetope import gather, planted
from spacetope.pipeline import generate_forms
from spacetope.solve.grid import touches

pytestmark = [pytest.mark.gate_m50, pytest.mark.slow]
SHAPES = ("L", "tree", "straight")
WORKERS = max(1, min(9, (os.cpu_count() or 2) - 1))


def _planted(sh, levels, seed):
    return planted.plant_d(planted.PlantedDParams(shape=sh, rooms=14, levels=levels), seed)


def _first(case):
    """The first building that passes, of eight searches: whether it does, the contacts it lacks, and the rooms without a door on circulation."""
    sh, levels, seed = case
    v = planted.as_void(*_planted(sh, levels, seed), 0.05, True)
    b = gather.build(v, seed, starts=8)
    return gather.describe(b)["ok"], len(gather._lost(b, gather._layout.Table(b.layout, conformed=True))), len(gather.behind(b))


def test_volume():
    cases = [(sh, levels, seed) for levels in (3, 2) for sh in SHAPES for seed in (0, 1)]
    with ProcessPoolExecutor(WORKERS) as pool:
        got = dict(zip(cases, pool.map(_first, cases)))
    good = [(lost, behind) for ok, lost, behind in got.values() if ok]
    assert len(good) >= 11 and not any(lost for lost, _ in good) and sum(behind for _, behind in good) <= 4, got


def test_rooms():
    got = {}
    for levels in (2, 3):
        for sh in SHAPES:
            b, _ = _planted(sh, levels, 0)
            found = generate_forms(b, 0, workers=WORKERS)[0]
            wall = lambda p, x, y: max(touches(p[x], p[y], s)[0] for s in ("+x", "-x", "+y", "-y"))  # noqa: E731
            assert all(o.ok and all(wall(o.placement, *c) >= planted.DOOR_RUN for c in b.contacts) for o in found)
            got[sh, levels] = {tuple(o.analysis["forms"].values()) for o in found}
    assert sum(len(f) >= 2 for f in got.values()) >= 5, got
