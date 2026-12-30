"""`step.derive` on stored CP-SAT layouts that use positions the beam avoids (PLAN M30 E; no kernel, no solver).

Since M42 `cpsat` pulls rooms to the outside walls, so it puts them where the beam never does. Boxes are integer mm:
(x, y, z, w, l, h)."""
from pathlib import Path

import pytest

from spacetope.brief import load
from spacetope.circulation import prepare
from spacetope.preverify import preverify
from spacetope.solve.beam import moves_named
from spacetope.solve.grid import Box
from spacetope.step import contacts, derive, replay

ROOT = Path(__file__).resolve().parent.parent

# the wc stands at the west end of the corridor
CORRIDOR_END = {
    "living": (8000, 3500, 0, 5000, 4500, 2800),
    "dining": (6600, 0, 0, 4000, 3500, 2800),
    "kitchen": (3100, 0, 0, 3500, 3500, 2800),
    "study": (0, 5000, 0, 3100, 3000, 2800),
    "utility": (1100, 1000, 0, 2000, 2500, 2800),
    "wc": (0, 3500, 0, 2000, 1500, 2800),
    "corridor_0": (2000, 3500, 0, 6000, 1500, 2800),
}

# class_6 opens onto corridor_0_2 and touches corridor_0_1 by 1.0 m, less than the 1.1 m a door there would need
GRAZE = {
    "class_1": (0, 7000, 0, 8000, 7000, 3500),
    "class_2": (0, 14000, 0, 8000, 7000, 3500),
    "class_3": (1100, 21000, 0, 8000, 7000, 3500),
    "class_4": (1100, 0, 0, 8000, 7000, 3500),
    "class_5": (9100, 21000, 0, 8000, 7000, 3500),
    "class_6": (10400, 0, 0, 7000, 8000, 3500),
    "class_7": (17400, 0, 0, 7000, 8000, 3500),
    "staff": (14400, 10400, 0, 5000, 6000, 3500),
    "head_office": (10400, 13400, 0, 4000, 3500, 3500),
    "wc_boys": (10400, 16900, 0, 4000, 4000, 3500),
    "wc_girls": (19486, 10400, 0, 4000, 4000, 3500),
    "store": (10400, 10400, 0, 3000, 3000, 3500),
    "corridor_0_1": (8000, 7000, 0, 2400, 14000, 3500),
    "corridor_0_2": (10400, 8000, 0, 14000, 2400, 3500),
}


@pytest.mark.parametrize("name, layout", [("house_ground", CORRIDOR_END), ("school_l_corridor", GRAZE)])
def test_a_layout_the_beam_would_not_make_still_derives(name, layout):
    brief = prepare(load(ROOT / "fixtures" / f"{name}.yaml"))[0]
    placement = {n: Box(*v) for n, v in layout.items()}
    assert preverify(brief, placement)[0]
    d = derive(brief, placement, seed=0)
    assert d is not None
    assert contacts(replay(brief, d).placement_before_redim()) == contacts(placement)


def test_the_beam_still_never_caps_a_corridor():
    from spacetope.solve.beam import BeamParams, state_from_placed
    brief = prepare(load(ROOT / "fixtures" / "house_ground.yaml"))[0]
    p = BeamParams()
    st = state_from_placed(brief, {"corridor_0": Box(*CORRIDOR_END["corridor_0"])}, p, None, None)
    assert {m.side for m, _ in moves_named(brief, st, brief.space("wc"), p)} == {"+y", "-y"}
    ends = moves_named(brief, st, brief.space("wc"), p, at={("corridor_0", "-x"): {0}})
    assert ends and all(m.align == "offset" and m.side == "-x" for m, _ in ends)
