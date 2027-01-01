"""M50 C gate (docs/M50.md): `rooms`, several forms of circulation, on briefs with a known answer.

`test_named_corridors`: the 15 planted briefs, seeds 0 to 2: at least 40 of 45 have a plan that passes, and every plan offered keeps every contact
with a door's width of wall.
`test_open_form`: the same 15 briefs of seed 0 without their corridors: two forms or more each, every option right in topologic.

Measured 2027-01-01: see docs/M50.md. About a thousand seconds of one processor for the first, so the briefs run side by side."""
import os
from concurrent.futures import ProcessPoolExecutor

import pytest

from spacetope import planted, rooms
from spacetope.pipeline import generate_forms
from spacetope.solve.grid import touches
from tests.test_rooms import without_corridors

pytestmark = [pytest.mark.gate_m50, pytest.mark.slow]
CASES = [(sh, rho) for sh in ("straight", "L", "T", "tree", "ring") for rho in (0.3, 0.6, 0.9)]
WORKERS = max(1, min(9, (os.cpu_count() or 2) - 1))


def _brief(sh, rho, seed):
    return planted.plant_c(planted.PlantedCParams(shape=sh, rho=rho), seed)[0]


def _lost(contacts, pl) -> int:
    return sum(max(touches(pl[a], pl[b], s)[0] for s in ("+x", "-x", "+y", "-y")) < 1100 for a, b in contacts)


def _named(case):
    b = _brief(*case)
    return [_lost(b.contacts, p.placement) for p in rooms.options(b, case[2])]


def _open(case):
    b = without_corridors(_brief(*case, 0))
    return [(o.ok, tuple(o.analysis["forms"].values()), _lost(b.contacts, o.placement)) for o in generate_forms(b, 0)[0]]


def test_named_corridors():
    with ProcessPoolExecutor(WORKERS) as pool:
        got = list(pool.map(_named, [(*c, s) for s in range(3) for c in CASES]))
    assert all(lost == 0 for plans in got for lost in plans)
    assert sum(bool(plans) for plans in got) >= 40


def test_open_form():
    with ProcessPoolExecutor(WORKERS) as pool:
        got = dict(zip(CASES, pool.map(_open, CASES)))
    assert all(ok and lost == 0 for plans in got.values() for ok, _, lost in plans)
    few = {c: {f for _, f, _ in plans} for c, plans in got.items() if len({f for _, f, _ in plans}) < 2}
    assert not few
