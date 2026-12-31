"""M49 D: an option of `rooms` opened in `volume` (docs/M49.md).

`opened` shows it as it is: the same cells to the millimetre, judged by the checks it already passed. Nothing moves.
`again` lays the same spaces out anew, beginning from that option: its own wall lines cut the storeys into units, every unit starts with the
space it came from, and the search of `gather` goes on from there. No kernel.
"""
from __future__ import annotations

import time
from dataclasses import replace

import networkx as nx
import numpy as np
import shapely

from . import gather, layout as _layout, partition as _pt, sets as _sets
from .brief import Brief
from .circulation import Problem
from .layout import Layout, Prism, Table
from .levels import level_height_mm
from .placement import Placement
from .preverify import preverify
from .storeys import VolumeInvalid, storey_grounds
from .solve.grid import Box

MARGIN = 2.4                    # m round an option whose brief gives no envelope: nothing says the building ends where the option does
SAME_LINE = (600, 300, 100, 1)  # mm: wall lines closer than this become one line of units, the coarsest that loses no space, no contact and no more than a third of a room
WARM = 0.2                      # the search begins this warm: a finished plan is improved, not melted down


def layout_of(d: dict) -> Layout:
    return {n: Prism.from_dict(p) for n, p in d.items()}


def as_boxes(lay: Layout) -> Placement:
    """The boxes of an option. What is opened comes from `rooms`, so every space is one."""
    out = {}
    for n, p in lay.items():
        x0, y0, x1, y1 = (int(round(v)) for v in p.poly.bounds)
        if abs(p.area - (x1 - x0) * (y1 - y0)) > 1:
            raise VolumeInvalid([Problem("not_a_box", f"{n} is not a box; only an option of rooms can be opened")])
        out[n] = Box(x0, y0, p.z0, x1 - x0, y1 - y0, p.h)
    return out


def _check(brief: Brief, lay: Layout) -> None:
    names = {s.name for s in brief.spaces}
    if names != set(lay):
        raise VolumeInvalid([Problem("placement", f"the option and the brief do not name the same spaces: {', '.join(sorted(names ^ set(lay))[:5])}")])
    if brief.groups:
        raise VolumeInvalid([Problem("sets_groups", "a brief of departments has no option of rooms")])


def _void(brief: Brief, lay: Layout) -> tuple[dict, float]:
    """(the void, the level height in metres): the envelope the brief gives, else the option with some ground round it."""
    H = level_height_mm(brief)
    n = max(1, max(-(-p.z1 // H) for p in lay.values()))
    b = np.array([p.poly.bounds for p in lay.values()]) / 1000
    x0, y0, x1, y1 = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
    env = brief.envelope
    if env and x0 >= 0 and y0 >= 0 and x1 <= float(env["w"]) and y1 <= float(env["l"]):
        x0, y0, x1, y1 = 0.0, 0.0, float(env["w"]), float(env["l"])
    elif not env:
        x0, y0, x1, y1 = x0 - MARGIN, y0 - MARGIN, x1 + MARGIN, y1 + MARGIN
    r = [[round(float(x), 3), round(float(y), 3)] for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    return {"blocks": [{"boundary": r, "levels": [0, n - 1]}]}, H / 1000


def opened(brief: Brief, lay: Layout) -> tuple[gather.Building, dict]:
    """The option as `volume` shows it, with the readings of a brief of sets and the checks of `rooms`."""
    t0 = time.perf_counter()
    _check(brief, lay)
    boxes = as_boxes(lay)
    void, H = _void(brief, lay)
    found, problems = _sets.read(brief)
    b = gather.Building(brief, found, lay, storey_grounds(replace(brief, void=void, level_height=H)), H, [p for p in problems if p.severity != "error"], 0.0, 0, 0)
    ok, checks = preverify(brief, boxes)
    t = Table(_layout.conform(lay), conformed=True)
    checks["sets"] = _sets.check(_sets.report(brief, found, t))
    return b, {**gather.describe(b, round(1000 * (time.perf_counter() - t0)), checks), "opened": True}


# ----------------------------------------------------------------------------- beginning again from it

def ready(brief: Brief, lay: Layout) -> Brief:
    """The brief `gather` lays out: the rooms and what they ask. Corridors, stairs and lifts are found or kept, not asked for."""
    void, H = _void(brief, lay)
    t = Table(_layout.conform(lay), conformed=True)
    rooms = [s for s in brief.spaces if not s.is_circulation]
    names = {s.name for s in rooms}
    spaces = []
    ways = _entered_through(brief, t)
    for s in rooms:
        k = lay[s.name].z0 // level_height_mm(brief)
        w = {**s.wishes, **({"via": ways[s.name]} if s.name in ways and not s.wishes.get("via") else {})}
        spaces.append(replace(s, wishes=w, serves=s.serves if s.serves is None else (k, k + s.serves[1] - s.serves[0])))
    halls = [min(s.w, s.l) for s in brief.spaces if s.program == "corridor"]
    circ = {k: v for k, v in (brief.circulation or {}).items() if k == "doors"}
    if halls:
        circ["corridor"] = {"w": min(halls)}
    pair = lambda cs: [c for c in cs if c[0] in names and c[1] in names]  # noqa: E731
    return Brief(name=brief.name, spaces=spaces, contacts=pair(brief.contacts), door_pairs=pair(brief.door_pairs), levels=None, level_height=H, site=brief.site,
                 affinities=brief.affinities, sets=brief.sets, void=void, circulation=circ or None, expanded=True)


def _entered_through(brief: Brief, t: Table) -> dict[str, str]:
    """Rooms the option enters through another room, and that room. Only where the brief lets people pass through rooms."""
    halls = [s.name for s in brief.spaces if s.is_circulation]
    if brief.access != "graph" or not halls:
        return {}
    g = t.walk(brief)
    out = {}
    for n, way in nx.multi_source_dijkstra_path(g, set(h for h in halls if h in g)).items():
        if brief.space(n).program == "room" and len(way) > 2:
            out[n] = way[-2]
    return out


def _lines(walls: list[int], ends: tuple[int, int], tol: int, unit: int) -> list[int]:
    out = [ends[0]]
    for v in sorted(set(walls)):
        if v - out[-1] >= tol and ends[1] - v >= tol:
            out.append(v)
    out.append(ends[1])
    fine = []
    for a, b in zip(out, out[1:]):
        n = max(1, round((b - a) / unit))
        fine += [a + round((b - a) * i / n) for i in range(n)]
    return fine + [ends[1]]


def begin(brief: Brief, asked: Brief, sets: list, lay: Layout) -> _pt.Start:
    """The option as units. Lines that nearly coincide become one, as long as every space stays in one piece and keeps whom it touches."""
    H = level_height_mm(brief)
    n = len(storey_grounds(asked))
    rooms = asked.spaces
    x0, y0 = asked.void["blocks"][0]["boundary"][0]
    x1, y1 = asked.void["blocks"][0]["boundary"][2]
    halls = [s for s in brief.spaces if s.program == "corridor"]
    shafts = [s for s in brief.spaces if s.is_vertical]
    unit = round(1000 * _pt.unit_side([gather._width(s) for s in rooms], n * (x1 - x0) * (y1 - y0)))
    must = {a.a for a in gather._aff.expand(asked) if a.kind in ("ground", "top") and a.strength == "must"} if gather._aff.written(asked) else set()
    todo = []
    for s in rooms:
        p = lay[s.name]
        c = p.poly.centroid
        todo.append(_pt.Asked(s.name, gather._area(s), gather._width(s), max(1, -(-p.h // H)), p.z0 // H, "level" in s.wishes or s.serves is not None or s.name in must,
                              s.wishes.get("via"), s.program == "room", (c.x / 1000, c.y / 1000)))
    stands = [(s.name, s.program, lay[s.name].poly.bounds, (lay[s.name].z0 // H, (lay[s.name].z1 - 1) // H)) for s in shafts]
    table = Table(_layout.conform(lay), conformed=True)
    pairs = [(a, b) for a, b in asked.contacts if table.touch(a, b)[0] > 0]
    ends = [(round(1000 * x0), round(1000 * x1)), (round(1000 * y0), round(1000 * y1))]
    walls = [[int(v) for p in lay.values() for v in (p.poly.bounds[i], p.poly.bounds[i + 2])] for i in (0, 1)]
    whose = {**{s.name: s.name for s in [*rooms, *shafts]}, **{s.name: f"circulation_{lay[s.name].z0 // H}" for s in halls}}
    start = None
    for tol in SAME_LINE:
        xs, ys = (_lines(walls[i], ends[i], tol, unit) for i in (0, 1))
        lat = _pt.Lattice(xs, ys, n, [[True] * ((len(xs) - 1) * (len(ys) - 1)) for _ in range(n)])
        cells = np.array([shapely.box(xs[i], ys[j], xs[i + 1], ys[j + 1]) for j in range(lat.ny) for i in range(lat.nx)])
        whole = shapely.area(cells)
        own: dict[tuple[int, int], str] = {}
        share = np.full((n, len(cells)), 0.5)
        for name, p in lay.items():
            a = shapely.area(shapely.intersection(cells, p.poly)) / whole
            for k in range(p.z0 // H, (p.z1 - 1) // H + 1):
                for c in np.nonzero(a > share[k])[0]:
                    own[k, int(c)] = whose[name]
                    share[k, c] = a[c]
        start = _pt.Start(lat, todo, [(name, prog, (b[2] - b[0]) / 1000, (b[3] - b[1]) / 1000) for name, prog, b, _ in stands],
                          own=own, spans={name: span for name, _, _, span in stands}, hot=WARM)
        if _pt.faithful(start, pairs):
            break
    return start


def again(brief: Brief, lay: Layout, seed: int = 0, steps: int = gather.STEPS, starts: int = gather.STARTS, workers: int = 1) -> gather.Building:
    """The spaces of an option laid out anew from where they stand."""
    _check(brief, lay)
    asked = ready(brief, lay)
    sets, problems = gather.validate(asked)
    if any(p.severity == "error" for p in problems):
        raise VolumeInvalid([p for p in problems if p.severity == "error"])
    b = gather.build(asked, seed, steps, starts, workers, begin(brief, asked, sets, lay))
    if (brief.site or {}).get("coverage_max"):
        b.warnings.append(Problem("coverage", "the limit on covered ground (coverage_max) is not kept here", "warning"))
    return b


def kept(lay: Layout, new: Layout) -> float:
    """The share of the rooms' floor that is still the same room."""
    both = [n for n in lay if n in new and lay[n].z0 == new[n].z0]
    return round(sum(lay[n].poly.intersection(new[n].poly).area for n in both) / max(1.0, sum(lay[n].area for n in lay if n in new)), 4)


def solve(brief: Brief, lay: Layout, seed: int = 0, workers: int = 1) -> dict:
    t0 = time.perf_counter()
    b = again(brief, lay, seed, workers=workers)
    return {**gather.describe(b, round(1000 * (time.perf_counter() - t0))), "kept": kept(lay, b.layout)}
