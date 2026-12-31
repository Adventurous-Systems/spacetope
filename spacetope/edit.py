"""M49 F: walls and corridors dragged by hand (docs/M49.md).

A plan that `gather` laid out, or an option of `rooms`, is changed one drag at a time. Three steps, all on the outlines themselves:

1. **Hand over.** The strip a wall sweeps goes to the space behind it. A corridor is read as legs, a middle line with a width; an edited leg takes the floor it
   needs, and the floor it leaves goes to the rooms beside it.
2. **Exact.** All walls of the storey are cut at each other on whole millimetres and every piece has one owner, so nothing gapes and nothing overlaps.
3. **Settle.** The other walls slide, each keeping its direction, until the rooms have their areas again. What was dragged stays where it was put.

An edit that cannot go as far as asked goes as far as it can and says what stopped it. Stairs, lifts and spaces through several storeys stay where they are.
Nothing is stored: every edit takes a building and gives a new one. No kernel.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
import shapely
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from shapely.geometry import LineString, Point, Polygon

from . import gather, layout as _layout, sets as _sets
from .brief import Brief
from .circulation import Problem, door_spec
from .gather import Building
from .layout import Layout, Prism, Table, rings_of
from .storeys import VolumeInvalid, storey_grounds
from .units import to_mm

FINE = 0.001            # mm, the grid of the steps in between; the result is on whole millimetres
LEAST = 900             # mm: no space is made narrower than this everywhere
THIN = 300              # mm: a strip narrower than this is no part of a room or a corridor
CRUMB = 500             # mm2, and smaller than this it is left alone
FLAT = 4                # mm: a corner of a corridor that lies this close to a straight wall is none
SNAP = 150              # mm: a dragged wall this close to the line of another one joins it
WELD = 3                # mm: corners closer than this are one
KEEP = 300              # mm of wall that settling never gives up
NEARLY = 0.06           # settling leaves an area alone that is this close to what was asked
STRIDE = 1500           # mm a wall may move in one round of settling
ROUNDS = 5
STRAIGHT = 0.5          # degrees: walls that turn less than this are one wall
STYLES = ("shift", "jog", "bend")


class EditRefused(VolumeInvalid):
    def __init__(self, message: str):
        super().__init__([Problem("edit", message)])


# ----------------------------------------------------------------------------- small geometry

def _parts(g) -> list[Polygon]:
    """The pieces of a shape, the largest first; points and lines where two shapes only touch are none."""
    return sorted((q for q in shapely.get_parts(g) if q.geom_type == "Polygon" and q.area > 1), key=lambda q: -q.area)


def _floor(g):
    """A shape without points and lines."""
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    ps = _parts(g)
    return ps[0] if len(ps) == 1 else shapely.MultiPolygon(ps)


_cut = lambda a, b: _floor(shapely.difference(a, b, grid_size=FINE))  # noqa: E731
_both = lambda a, b: _floor(shapely.intersection(a, b, grid_size=FINE))  # noqa: E731
_sum = lambda *qs: _floor(shapely.union_all([_floor(q) for q in qs], grid_size=FINE))  # noqa: E731


def _unit(v) -> np.ndarray:
    v = np.asarray(v, dtype=float)
    return v / np.hypot(*v)


def _turn(u, v) -> float:
    """Degrees between two directions, 0 to 180."""
    return math.degrees(math.atan2(abs(u[0] * v[1] - u[1] * v[0]), u[0] * v[0] + u[1] * v[1]))


def _thick(q: Polygon, w: float) -> Polygon:
    """q without what is narrower than w."""
    return _both(q.buffer(-w / 2, join_style="mitre").buffer(w / 2 + 0.01, join_style="mitre"), q)


def _wide(q: Polygon, w: float) -> bool:
    """Does a disc of this width get everywhere?"""
    return q.buffer(-(w / 2 - 12)).geom_type == "Polygon" and not q.buffer(-(w / 2 - 12)).is_empty


def _roomy(q) -> bool:
    return q.geom_type == "Polygon" and not q.buffer(-(LEAST / 2 - 5), join_style="mitre").is_empty


# ----------------------------------------------------------------------------- what can be taken hold of

def _runs(ring: list, whose=lambda k: None) -> list[tuple[int, int]]:
    """The straight stretches of a ring as (first corner, last corner), split also where `whose(edge)` changes."""
    n = len(ring)
    d = [np.subtract(ring[(k + 1) % n], ring[k]) for k in range(n)]
    same = [_turn(d[k - 1], d[k]) < STRAIGHT and whose(k - 1) == whose(k) for k in range(n)]
    starts = [k for k in range(n) if not same[k]] or [0]
    return [(a, (starts[(m + 1) % len(starts)])) for m, a in enumerate(starts)]


def _stands(b: Building, k: int) -> dict[str, Polygon]:
    H = to_mm(b.H)
    return {n: q.poly for n, q in b.layout.items() if q.z0 < (k + 1) * H and q.z1 > k * H}


def _firm(b: Building) -> set[str]:
    H = to_mm(b.H)
    return {s.name for s in b.brief.spaces if s.name in b.layout and (s.is_vertical or b.layout[s.name].h > H)}


def walls(b: Building) -> list[dict]:
    """Every straight wall between two spaces, or between a space and the outside (`b` is None). Seen from `p` to `q`, `a` is on the left; metres.
    `fixed`: one side is a stair, a lift or a space through several storeys."""
    firm, out = _firm(b), []
    for k in b.grounds:
        rings = {n: rings_of(p) for n, p in _stands(b, k).items()}
        holders: dict = {}
        for n, rs in rings.items():
            for r in rs:
                for i, u in enumerate(r):
                    holders.setdefault(frozenset((u, r[(i + 1) % len(r)])), []).append(n)
        for n, rs in rings.items():
            for r in rs:
                other = lambda i: next((m for m in holders[frozenset((r[i % len(r)], r[(i + 1) % len(r)]))] if m != n), None)  # noqa: B023, E731
                for i, j in _runs(r, other):
                    m = other(i)
                    if m is None or n < m:
                        out.append({"level": k, "a": n, "b": m, "p": [v / 1000 for v in r[i]], "q": [v / 1000 for v in r[j]], "fixed": n in firm or m in firm})
    return out


@dataclass(frozen=True)
class Way:
    """A corridor as middle lines: `legs` are (node, node, width), all in mm. `floors`: per leg what lies between its two walls, which need not be parallel."""
    nodes: list[tuple[float, float]]
    legs: list[tuple[int, int, float]]
    floors: tuple = ()
    ends: tuple = ()        # (node, direction): at a loose end, the normal of the wall that closes it; it stays when the leg turns


def way(poly: Polygon) -> Way:
    """The legs of a corridor: two walls that face each other make one, as far as it can run. Legs meet in nodes, a longer one is cut where another joins it."""
    rows = []
    for r in rings_of(poly):
        rows += [(np.array(r[i], float), np.array(r[j], float)) for i, j in _runs(r)]
    room = poly.buffer(8, join_style="mitre")
    x0, y0, x1, y1 = poly.bounds
    far = math.hypot(x1 - x0, y1 - y0) + 1000
    found = []
    for m, (p, q) in enumerate(rows):
        for p2, q2 in rows[m + 1:]:
            if q is p2 or _turn(q - p, p2 - q2) > 6:
                continue
            u = _unit(_unit(q - p) + _unit(p2 - q2))
            n = np.array([-u[1], u[0]])                     # to the inside
            s0, s1 = max(min(p @ u, q @ u), min(p2 @ u, q2 @ u)), min(max(p @ u, q @ u), max(p2 @ u, q2 @ u))
            low, high = max(p @ n, q @ n), min(p2 @ n, q2 @ n)
            if s1 - s0 < THIN or high - low < THIN:
                continue
            c, w = (low + high) / 2, high - low
            band = lambda s, t: Polygon([u * a + n * (c + side * w / 2) for a, side in ((s, -1), (t, -1), (t, 1), (s, 1))])  # noqa: B023, E731
            if not room.contains(band(s0 + 1, s1 - 1)):
                continue
            ahead = shapely.get_coordinates(band(s1, s1 + far).difference(room)) @ u
            behind = shapely.get_coordinates(band(s0 - far, s0).difference(room)) @ u
            t0, t1 = (behind.max() + 8 if len(behind) else s0), (ahead.min() - 8 if len(ahead) else s1)
            if t1 - t0 >= 0.98 * w:
                side = lambda a, z, s, u=u, n=n: float(a @ n + (z - a) @ n / ((z - a) @ u) * (s - a @ u))  # noqa: E731
                floor = lambda s, t, p=p, q=q, p2=p2, q2=q2, u=u, n=n, t0=t0, side=side: Polygon(  # noqa: E731
                    [u * (t0 + v) + n * side(a, z, t0 + v) for v, a, z in ((s, p, q), (t, p, q), (t, p2, q2), (s, p2, q2))])
                found.append((t1 - t0, w, u, u * t0 + n * c, u * t1 + n * c, band(t0, t1), floor))
    found.sort(key=lambda f: (-round(f[0] / f[1], 3), -f[0]))
    legs: list = []
    for f in found:
        if f[5].area - f[5].intersection(shapely.union_all([g[5] for g in legs])).area > 0.3 * f[5].area:
            legs.append(f)
    cuts = [{0.0: None, f[0]: None} for f in legs]         # along each leg: where it has a node, and which
    nodes: list = []

    def put(m: int, s: float, node: int, slack: float) -> None:
        end = min((0.0, legs[m][0]), key=lambda v: abs(s - v))
        if abs(s - end) <= max(slack, THIN) and cuts[m].get(end, node) is None:
            del cuts[m][end]
        near = next((v for v in cuts[m] if abs(v - s) < THIN and cuts[m][v] is not None), None)
        if near is None:
            cuts[m][s] = node
    meets = []
    for i, f in enumerate(legs):
        for j in range(i + 1, len(legs)):
            g = legs[j]
            det = f[2][0] * g[2][1] - f[2][1] * g[2][0]
            if abs(det) < math.sin(math.radians(8)):        # one runs on where the other ends, as where a site bends: they meet half way
                for s, a in ((0.0, f[3]), (f[0], f[4])):
                    for t, z in ((0.0, g[3]), (g[0], g[4])):
                        d = z - a
                        if (s > 0) != (t > 0) == bool(f[2] @ g[2] > 0) and abs(_cross(d, f[2])) < 250 and abs(d @ f[2]) < 1.5 * max(f[1], g[1]):
                            half = float(d @ f[2]) / 2
                            meets.append((i, j, s + half, t - half * float(np.sign(f[2] @ g[2])), abs(half) + THIN, abs(half) + THIN))
                continue
            d = g[3] - f[3]
            s, t = (d[0] * g[2][1] - d[1] * g[2][0]) / det, (d[0] * f[2][1] - d[1] * f[2][0]) / det
            ours, theirs = ((w[1] / 2 + v[1] / 2 * abs(float(f[2] @ g[2]))) / abs(det) + THIN for v, w in ((f, g), (g, f)))    # as far as a leg runs on beyond a corner
            if -ours <= s <= f[0] + ours and -theirs <= t <= g[0] + theirs:
                meets.append((i, j, s, t, ours, theirs))
    for i, j, s, t, ours, theirs in meets:
        at = legs[i][3] + legs[i][2] * s
        node = next((m for m, v in enumerate(nodes) if np.hypot(*(v - at)) < THIN), None)
        if node is None:
            node = len(nodes)
            nodes.append(at)
        put(i, s, node, ours)
        put(j, t, node, theirs)
    out = []
    floors = []
    for m, f in enumerate(legs):
        row = []
        for s in sorted(cuts[m]):
            if cuts[m][s] is None:
                nodes.append(f[3] + f[2] * s)
                cuts[m][s] = len(nodes) - 1
            row.append(cuts[m][s])
        for a, z, s, t in zip(row, row[1:], sorted(cuts[m]), sorted(cuts[m])[1:]):
            if a != z:
                out.append((a, z, f[1]))
                floors.append(f[6](s, t))
    ends = []
    for q, (a, z, width) in enumerate(out):                 # at a loose end the floor goes up to the wall, which may be slanted
        for v, o in ((a, z), (z, a)):
            if sum(v in leg[:2] for leg in out) > 1:
                continue
            u = _unit(np.subtract(nodes[v], nodes[o]))
            n = np.array([-u[1], u[0]])
            at, rest = np.array(nodes[v]), Polygon([np.array(nodes[v]) + n * a1 + u * b1 for a1, b1 in ((-width, -1), (width, -1), (width, width), (-width, width))])
            tip = [g for g in _parts(_both(rest, poly)) if g.distance(Point(at)) < 20]
            floors[q] = _sum(floors[q], *tip) if tip else floors[q]
            shut = [(LineString([p, q2]).distance(Point(at)), i) for i, (p, q2) in enumerate(rows) if abs(_unit(q2 - p) @ u) < 0.7]
            i = min(shut, default=(1e9, 0))
            e = _unit(rows[i[1]][1] - rows[i[1]][0]) if i[0] < 20 else n
            ends.append((v, np.array([-e[1], e[0]])))
    used = sorted({v for a, z, _ in out for v in (a, z)})
    new = {v: i for i, v in enumerate(used)}
    return Way([(float(nodes[v][0]), float(nodes[v][1])) for v in used], [(new[a], new[z], float(w)) for a, z, w in out], tuple(floors), tuple((new[v], u) for v, u in ends))


def handles(b: Building) -> dict:
    """What an editor needs besides the readings: the plan to send back, its walls, and its corridors as legs."""
    H = to_mm(b.H)
    ways = []
    for s in b.brief.spaces:
        if s.program == "corridor" and s.name in b.layout and s.name not in _firm(b):
            w = way(b.layout[s.name].poly)
            ways.append({"space": s.name, "level": b.layout[s.name].z0 // H, "nodes": [[round(v / 1000, 3) for v in q] for q in w.nodes],
                         "legs": [[i, j, round(width / 1000, 3)] for i, j, width in w.legs]})
    brief = b.brief if b.brief.void else replace(b.brief, level_height=b.H, void={
        "blocks": [{"boundary": [list(c) for c in g.exterior.coords[:-1]], "levels": [k, k]} for k, g in b.grounds.items()]})
    return {"layout": {n: q.to_dict() for n, q in b.layout.items()}, "built": brief.to_dict(), "walls": walls(b), "ways": ways}


# ----------------------------------------------------------------------------- 1. hand over

def _ends(q: Polygon, p: np.ndarray, n: np.ndarray, side: int) -> np.ndarray | None:
    """The wall of q that leaves the point p to that side of the direction n, as a step that goes one along n."""
    for r in rings_of(q):
        for i, v in enumerate(r):
            if math.hypot(v[0] - p[0], v[1] - p[1]) <= 2:
                for w in (r[i - 1], r[(i + 1) % len(r)]):
                    e = _unit(np.subtract(w, v))
                    if side * float(e @ n) > 0.3:
                        return e / float(e @ n)
    return None


def _strip(p, q, n, d: float, giver, taker: Polygon, empty: bool = False):
    """What a wall from p to q sweeps when it goes d along n into `giver`. Its ends follow the side walls of the giver, or run on in the line of the taker's own; into
    empty ground (`empty`) the taker's come first."""
    step = []
    for v in (p, q):
        theirs = next((e for g in _parts(giver) if (e := _ends(g, v, n, 1)) is not None), None)
        ours = _ends(taker, v, n, -1)
        step.append(next((e for e in ((ours, theirs) if empty else (theirs, ours)) if e is not None), n))
    s = Polygon([p - 2 * step[0], q - 2 * step[1], q + step[1] * d, p + step[0] * d])     # from 2 mm before the wall: a slanted one is straight only to the millimetre
    if not s.is_valid:
        return None
    wall = LineString([p, q])
    got = [g for g in _parts(_both(s, giver)) if g.buffer(3).intersection(wall).length > min(100, wall.length / 2)]
    return _sum(*got) if got else None


def _air(b: Building, k: int, polys: dict):
    return _cut(shapely.affinity.scale(b.grounds[k], 1000, 1000, origin=(0, 0)), _sum(*polys.values()))


def _farthest(attempt, d: float):
    """`attempt(d)` is a plan or the reason why not. As much of d as works: (plan, how much, what stopped it)."""
    got = attempt(d)
    if not isinstance(got, str):
        return got, d, None
    why, lo, hi, best = got, 0.0, 1.0, None
    for _ in range(9):
        mid = (lo + hi) / 2
        got = attempt(d * mid)
        if isinstance(got, str):
            hi, why = mid, got
        else:
            lo, best = mid, got
    if best is None:
        raise EditRefused(why)
    return best, d * lo, why


def _drag_wall(b: Building, e: dict, polys: dict):
    k = int(e["level"])
    all_ = [w for w in walls(b) if w["level"] == k]
    near = lambda u, v: math.hypot(u[0] - v[0], u[1] - v[1]) < 0.0015  # noqa: E731
    me = next((w for w in all_ if w["a"] == e["a"] and w["b"] == e.get("b") and near(w["p"], e["p"]) and near(w["q"], e["q"])), None)
    if me is None:
        raise EditRefused("this wall is not in the plan any more")
    if me["fixed"]:
        raise EditRefused("a stair, a lift or a space through several storeys stays where it is")
    mm = lambda v: 1000 * np.array(v, float)  # noqa: E731
    p, q = mm(me["p"]), mm(me["q"])
    u = _unit(q - p)
    n = np.array([u[1], -u[0]])                             # from a to b
    line = [(p, q, me["a"], me["b"])]
    if e.get("whole"):                                      # everything that continues in the same line, up to a stair or a corner
        rest = []
        for w in all_:
            if w is not me and not w["fixed"]:
                r, s, x, y = mm(w["p"]), mm(w["q"]), w["a"], w["b"]
                if (s - r) @ u < 0:
                    r, s, x, y = s, r, y, x
                if _turn(s - r, u) < STRAIGHT and max(abs((r - p) @ n), abs((s - p) @ n)) < 3:
                    rest.append((r, s, x, y))
        grown = True
        while grown:
            grown = False
            for w in rest:
                if any(np.hypot(*(w[0] - v[1])) < 2 or np.hypot(*(w[1] - v[0])) < 2 for v in line):
                    line.append(w)
                    rest = [v for v in rest if v is not w]
                    grown = True
                    break
    d = 1000 * float(e["by"])
    ds = [float((np.array(v) - p) @ n) for r in polys.values() for ring in rings_of(r) for v in ring]
    close = min((v for v in ds if abs(v - d) < SNAP and abs(v) > 1), key=lambda v: abs(v - d), default=None)
    if close is not None:
        d = close
    if abs(d) < 1:
        return dict(polys), 0.0, None, []
    air = _air(b, k, polys)
    m = n if d > 0 else -n

    def attempt(far: float):
        new, moved = dict(polys), []
        for r, s, x, y in line:
            taker, giver = (x, y) if d > 0 else (y, x)
            if taker is None:                               # pulled in from the outside: the ground stays empty
                body = new[giver]
                strip = _strip(r, s, m, abs(far), body, _parts(air)[0] if _parts(air) else body)
            else:
                strip = _strip(r, s, m, abs(far), air if giver is None else polys[giver], polys[taker], giver is None)
            if strip is None:
                return "there is no ground behind this wall" if giver is None else f"{giver} ends here"
            if taker is not None:
                new[taker] = _sum(new[taker], strip)
                if new[taker].geom_type != "Polygon":
                    return f"{taker} would come apart"
            if giver is not None:
                new[giver] = _cut(new[giver], strip)
                ps = _parts(new[giver])
                if len(ps) != 1 or not _roomy(ps[0]):
                    return f"{giver} would be narrower than {LEAST / 1000:g} m" if len(ps) < 2 else f"{giver} would be cut in two"
                new[giver] = ps[0]
            moved.append((r + m * abs(far), u))
        return new, moved
    (new, held), went, why = _farthest(attempt, d)
    return new, went / 1000, why, held


def _join(nodes, a, b_):
    """The corner between two legs that share a node: where both, prolonged beyond it, lie on each other."""
    n = next((v for v in a[:2] if v in b_[:2]), None)
    if n is None:
        return None
    w = max(a[2], b_[2])
    longer = [_band(nodes, leg, n, 1.5 * w) for leg in (a, b_)]
    return longer[0].intersection(longer[1])


def _band(nodes, leg, longer: int | None = None, by: float = 0.0) -> Polygon:
    p, q = (np.array(nodes[v], float) for v in leg[:2])
    u = _unit(q - p)
    n = np.array([-u[1], u[0]]) * leg[2] / 2
    if longer is not None:
        p, q = (p, q + u * by) if leg[1] == longer else (p - u * by, q)
    return Polygon([p - n, q - n, q + n, p + n])


def _capped(nodes, leg, ends) -> Polygon:
    """The floor of a leg. At an end of `ends` it is cut in the direction given there, not square to the leg."""
    q = _band(nodes, leg)
    for v, u in ends:
        if v in leg[:2]:
            far = 50 * leg[2]
            n, inner = np.array([-u[1], u[0]]), nodes[next(z for z in leg[:2] if z != v)]
            at = np.array(nodes[v], float)
            back = u if (np.array(inner) - at) @ u > 0 else -np.array(u)
            if _unit(np.array(inner) - at) @ back < 0.7:    # turned too far for that
                continue
            q = _band(nodes, leg, v, 1.5 * leg[2]).union(q).intersection(Polygon([at - n * far, at + n * far, at + n * far + back * far, at - n * far + back * far]))
    return q


def _paved(nodes, legs, near=None, ends=()) -> Polygon:
    """The floor of some legs with their corners. `near`: also the corners they make with these others."""
    qs = [_capped(nodes, leg, ends) for leg in legs]
    for m, leg in enumerate(legs):
        qs += [j for other in [*legs[m + 1:], *(near or [])] if (j := _join(nodes, leg, other)) is not None and j.geom_type == "Polygon"]
    return _sum(*qs) if qs else Polygon()


def _unmoved(old: Way, new: Way, left: list, come: list) -> tuple[list, list]:
    """(floor that stays although its leg was drawn anew, floor a leg takes along). A leg that only got longer or shorter keeps what lay between its walls, and one
    that went sideways keeps its shape: walls need not be parallel, so a plain band would change both."""
    same, taken = [], []
    for a, z, w in come:
        p, q = np.array(new.nodes[a]), np.array(new.nodes[z])
        u = _unit(q - p)
        for (i, j, w0), f in left:
            p0, q0 = np.array(old.nodes[i]), np.array(old.nodes[j])
            if abs(w - w0) > 1 or 180 - _turn(u, q0 - p0) < 0.2 or _turn(u, q0 - p0) > 0.2:
                continue
            if abs(_cross(p - p0, u)) < 5:
                same.append(_both(f, _band(new.nodes, (a, z, 3 * w), *((z, w) if any(z == v for v, _ in new.ends) and np.hypot(*(q - q0)) < 1 else
                                                                       (a, w) if any(a == v for v, _ in new.ends) and np.hypot(*(p - p0)) < 1 else ()))))
            elif np.hypot(*(p - p0 - (q - q0))) < 5:
                taken.append(shapely.affinity.translate(f, *(p - p0)))
    return same, taken


def redraw(w: Way, e: dict) -> Way:
    """The middle lines after an edit. `node` or `leg` says what is held, `by` where it goes (m), `style` how the rest follows:

    `shift`  the whole leg goes sideways; what stands across it gets longer or shorter
    `jog`    only the middle third of it goes sideways, joined at right angles
    `bend`   the leg gets a corner where it is held; a node goes anywhere, and its legs turn
    """
    nodes = [np.array(v, float) for v in w.nodes]
    legs = [list(leg) for leg in w.legs]
    if "width" in e:
        legs[e["leg"]][2] = 1000 * float(e["width"])
        return _way(nodes, legs, w.ends)
    by, style = 1000 * np.array(e["by"], float), e.get("style", "shift")

    def aside(m: int, v: np.ndarray) -> None:
        """A leg sideways. A leg across it follows at its end; one that runs on in the same direction gets a step."""
        i, j, width = legs[m]
        for end in (0, 1):
            old = legs[m][end]
            others = [q for q in range(len(legs)) if q != m and old in legs[q][:2]]
            along = [q for q in others if _turn(nodes[legs[q][1]] - nodes[legs[q][0]], v) % 180 not in (0.0,) and
                     min(_turn(nodes[legs[q][1]] - nodes[legs[q][0]], v), 180 - _turn(nodes[legs[q][1]] - nodes[legs[q][0]], v)) > 45]
            if not along:
                nodes[old] = nodes[old] + v
                continue
            nodes.append(nodes[old] + v)                    # the node stays for the leg that runs on
            new = len(nodes) - 1
            across = [q for q in others if q not in along]
            u = _unit(v)
            ahead = next((q for q in across if (nodes[next(z for z in legs[q][:2] if z != old)] - nodes[old]) @ u > 0), None)
            if ahead is not None:                           # one stands there already: the step is part of it
                end2 = 0 if legs[ahead][0] == old else 1
                legs[ahead][end2] = new
            legs[m][end] = new
            legs.append([old, new, width])
    if "node" in e:
        m = e["node"]
        mine = [q for q in range(len(legs)) if m in legs[q][:2]]
        if style == "bend":
            nodes[m] = nodes[m] + by
            return _way(nodes, legs, w.ends)
        if len(mine) == 1:                                  # a loose end: longer or shorter
            i, j, _ = legs[mine[0]]
            u = _unit(nodes[m] - nodes[j if i == m else i])
            nodes[m] = nodes[m] + u * float(by @ u)
        else:
            done: list = []
            for q in mine:
                u = _unit(nodes[legs[q][1]] - nodes[legs[q][0]])
                if all(min(_turn(u, v), 180 - _turn(u, v)) > 20 for v in done):       # two in one line go together
                    done.append(u)
            for u in done:
                n = np.array([-u[1], u[0]])
                v = n * float(by @ n)
                if np.hypot(*v) < 1:
                    continue
                line, grown = {m}, True                     # and what runs on beyond them, also where the site bends it a little
                while grown:
                    more = {z for a, z0, _ in legs if {a, z0} & line for z in (a, z0) if min(_turn(nodes[z0] - nodes[a], u), 180 - _turn(nodes[z0] - nodes[a], u)) <= 20}
                    grown = not more <= line
                    line |= more
                for z in line:
                    nodes[z] = nodes[z] + v
        return _way(nodes, legs, w.ends)
    m = e["leg"]
    i, j, width = legs[m]
    u = _unit(nodes[j] - nodes[i])
    n = np.array([-u[1], u[0]])
    v, long = n * float(by @ n), float((nodes[j] - nodes[i]) @ u)
    if style == "shift":
        aside(m, v)
        return _way(nodes, legs, w.ends)
    if style == "bend":
        at = min(max(float((1000 * np.array(e["at"], float) - nodes[i]) @ u), 0.1 * long), 0.9 * long) if "at" in e else long / 2
        nodes.append(nodes[i] + u * at + v)
        c = len(nodes) - 1
        legs[m:m + 1] = [[i, c, width], [c, j, width]]
        return _way(nodes, legs, w.ends)
    mid = min(max(float((1000 * np.array(e["at"], float) - nodes[i]) @ u), long / 3), 2 * long / 3) if "at" in e else long / 2
    at = [nodes[i] + u * (mid - long / 6), nodes[i] + u * (mid + long / 6)]
    c = len(nodes)
    nodes += [at[0], at[0] + v, at[1] + v, at[1]]
    legs[m:m + 1] = [[i, c, width], [c, c + 1, width], [c + 1, c + 2, width], [c + 2, c + 3, width], [c + 3, j, width]]
    return _way(nodes, legs, w.ends)


def _way(nodes, legs, ends=()) -> Way:
    return Way([(float(v[0]), float(v[1])) for v in nodes], [(a, z, w) for a, z, w in legs if np.hypot(*(np.subtract(nodes[a], nodes[z]))) > 1], ends=ends)


def _drag_way(b: Building, e: dict, polys: dict):
    name = e["space"]
    if name not in b.layout or b.brief.space(name).program != "corridor":
        raise EditRefused(f"{name} is not a corridor of this plan")
    old = way(b.layout[name].poly)
    if not (0 <= e.get("node", 0) < len(old.nodes) and 0 <= e.get("leg", 0) < len(old.legs)):
        raise EditRefused("this part of the corridor is not in the plan any more")
    if e.get("style", "shift") not in STYLES:
        raise EditRefused(f"style is one of {', '.join(STYLES)}")
    if "width" in e and not LEAST <= 1000 * float(e["width"]) <= 8000:
        raise EditRefused(f"a corridor is {LEAST / 1000:g} to 8 m wide")
    k = b.layout[name].z0 // to_mm(b.H)
    firm = _firm(b)
    circ = {s.name for s in b.brief.spaces if s.is_circulation}
    P = polys[name]
    ground = shapely.affinity.scale(b.grounds[k], 1000, 1000, origin=(0, 0))
    closed = [q for n, q in polys.items() if n != name and (n in firm or n in circ)]
    key = lambda w: {(tuple(round(v) for v in w.nodes[a]), tuple(round(v) for v in w.nodes[z]), round(width)): (a, z, width) for a, z, width in w.legs}  # noqa: E731
    before = key(old)
    clear = 1000 * gather._narrow(b)

    def attempt(share: float):
        e2 = {**e, "by": [share * v for v in e["by"]]} if "by" in e else {**e, "width": old.legs[e["leg"]][2] / 1000 + share * (float(e["width"]) - old.legs[e["leg"]][2] / 1000)}
        new = redraw(old, e2)
        after = key(new)
        gone, stay = [before[q] for q in before if q not in after], [before[q] for q in before if q in after]
        come, stay2 = [after[q] for q in after if q not in before], [after[q] for q in after if q in before]
        if not come:
            return dict(polys), []
        left = [(leg, f) for leg, f in zip(old.legs, old.floors) if leg in gone]
        same, taken = _unmoved(old, new, left, come)
        corners = [j for a in gone for z in stay if (j := _join(old.nodes, a, z)) is not None]      # a leg that stays needs its corner
        body = _cut(P, _cut(_sum(_paved(old.nodes, gone, stay), *(f for _, f in left)).buffer(8, join_style="mitre"), _sum(_paved(old.nodes, stay), *same, *corners)))
        # a leg between slanted walls is read where it is narrowest; drawn anew it has the clear width, unless the width itself was asked for
        full = come if "width" in e else [(a, z, max(w, clear)) for a, z, w in come]
        body = _both(_sum(body, _paved(new.nodes, full, stay2, new.ends), *taken), ground)
        if closed:
            body = _cut(body, _sum(*closed))
        ps = _parts(_thick(body, THIN))
        body = next((q for q in ps if q.intersection(_paved(new.nodes, come)).area > CRUMB), None)
        if body is not None:
            body = shapely.simplify(body, FLAT)
        lines = [LineString([new.nodes[a], new.nodes[z]]) for a, z, _ in new.legs]
        if body is None or any(q.intersection(v).length > THIN for q in ps if not q.intersects(body) for v in lines):
            return "the corridor would come apart"          # a corner of the old floor that no leg uses is given away instead
        free_way = min([clear, *(w for _, _, w in come)])
        if _wide(P, free_way) and not _wide(body, free_way):
            return "there is no room for the corridor beyond a stair, a lift, another corridor or the edge of the site"
        out = {**polys, name: body}
        free = [_cut(P, body)]
        for n, q in polys.items():
            if n == name or n in firm or n in circ or not q.intersects(body):
                continue
            left = _parts(_cut(q, body))
            if not left or not _roomy(left[0]):
                return f"{n} would be used up"
            keep = _thick(left[0], THIN)
            crumbs = [c for c in _parts(_cut(left[0], keep)) if c.area > CRUMB]
            out[n] = _parts(_cut(left[0], _sum(*crumbs)))[0] if crumbs else left[0]
            free += [*left[1:], *crumbs]
        _share(_sum(*free), out, [n for n in out if n not in firm and n not in circ], name)
        bad = next((n for n, q in out.items() if q.geom_type != "Polygon"), None)
        return f"{bad} would come apart" if bad else (out, [])
    (new, _), went, why = _farthest(attempt, 1.0)
    return new, went, why, name


def _share(free, polys: dict, rooms: list[str], last: str) -> None:
    """Floor that nobody has: every room beside it takes what lies straight in front of its wall, the one with the least depth for the length of its wall first. What is
    left over goes to whoever has the most wall along it."""
    for piece in _parts(free):
        size = math.hypot(piece.bounds[2] - piece.bounds[0], piece.bounds[3] - piece.bounds[1])
        fronts = []
        for r in rings_of(piece):
            for i, j in _runs(r):
                wall = LineString([r[i], r[j]])
                for n in rooms:
                    if polys[n].distance(wall) < 2:
                        g = wall.intersection(polys[n].buffer(2, join_style="mitre"))
                        for s in getattr(g, "geoms", [g]):
                            if s.geom_type == "LineString" and s.length > 50:
                                f = _front(piece, polys[n], s, size)
                                fronts.append((_both(piece, f).area / s.length ** 2, n, s, f))
        for _, n, s, front in sorted(fronts, key=lambda f: f[:2]):
            if piece.is_empty:
                break
            got = [g for g in _parts(_both(piece, front)) if g.distance(s) < 2 and g.buffer(2).intersection(s).length > 40]
            if got:
                both = _sum(polys[n], *(g.buffer(0.01, join_style="mitre") for g in got))
                if both.geom_type == "Polygon":
                    polys[n] = both
                    piece = _cut(piece, _sum(*got).buffer(0.01, join_style="mitre"))
        for rest in _parts(piece):
            beside = max([*rooms, last], key=lambda n: rest.boundary.intersection(polys[n].buffer(2)).length)
            both = _sum(polys[beside], rest.buffer(0.01, join_style="mitre"))
            if both.geom_type == "Polygon" and rest.boundary.intersection(polys[beside].buffer(2)).length > 40:
                polys[beside] = both


def _trim(polys: dict, before: dict, firm: set) -> None:
    """A room that kept or got a tail thinner than THIN loses it to the space it lies along: such a tail would keep two others apart."""
    for _ in range(2):
        for n in [n for n in polys if n not in firm and polys[n] is not before.get(n)]:
            tails = [q for q in _parts(_cut(polys[n], _thick(polys[n], THIN))) if q.area > CRUMB]
            for tail in tails:
                rest = _parts(_cut(polys[n], tail))
                side = lambda m: tail.boundary.intersection(polys[m].buffer(2)).length  # noqa: B023, E731
                beside = max((m for m in polys if m != n and m not in firm), key=side, default=None)
                if beside is None or side(beside) < 40 or not rest:
                    continue
                both = _sum(polys[beside], tail.buffer(0.01, join_style="mitre"))
                if both.geom_type == "Polygon":
                    polys[beside], polys[n] = both, rest[0]


def _front(piece: Polygon, room: Polygon, s: LineString, size: float) -> Polygon:
    """What lies in front of the wall s of a room: between the edges of the free floor or, inside it, on in the line of the room's own side walls."""
    p, q = (np.array(c) for c in (s.coords[0], s.coords[-1]))
    u = _unit(q - p)
    m = np.array([-u[1], u[0]])                             # the piece is on the left of its own outline
    step = [e if (e := _ends(piece, v, m, 1)) is not None else e if (e := _ends(room, v, m, -1)) is not None else m for v in (p, q)]
    f = Polygon([p - 2 * m, q - 2 * m, q + step[1] * size, p + step[0] * size])         # from 2 mm behind, as in `_strip`
    return f if f.is_valid else Polygon([p - 2 * m, q - 2 * m, q + m * size, p + m * size])


# ----------------------------------------------------------------------------- 2. exact

def _exact(polys: dict[str, Polygon]) -> dict[str, Polygon]:
    """The same spaces cut out of one net of walls on whole millimetres: two that meet share the wall, corner for corner."""
    names = list(polys)
    net = shapely.union_all([q.boundary for q in polys.values()], grid_size=1)
    faces = [f for f in shapely.get_parts(shapely.polygonize(shapely.get_parts(net))) if f.area > 0]
    tree = shapely.STRtree([polys[n] for n in names])
    mine: dict[str, list] = {n: [] for n in names}
    loose = []
    for f in faces:
        hit = sorted(((f.intersection(polys[names[i]]).area, names[i]) for i in tree.query(f)), reverse=True)
        if hit and hit[0][0] > 0.5 * f.area:
            mine[hit[0][1]].append(f)
        elif 2 * f.area / f.length < 5:                     # a gap no wider than rounding makes it
            loose.append((f, hit))
    for f, _ in loose:
        near = max(names, key=lambda n: sum(f.boundary.intersection(g.boundary).length for g in mine[n] if g.intersects(f)))
        mine[near].append(f)
    out = {}
    for n in names:
        ps = _parts(shapely.union_all(mine[n]))
        if not ps:
            raise EditRefused(f"{n} would be used up")
        out[n] = _corners(ps[0])
    return out


def _weld(lay: Layout, firm: set) -> Layout:
    """Corners closer than WELD become one, in every space that has them. On slanted walls the storeys cut a line at places a millimetre apart, and an outline that takes
    up both folds back on itself. The corners of `firm` stay where they are."""
    pts = sorted({(v, n not in firm) for n, q in lay.items() for r in rings_of(q.poly) for v in r}, key=lambda v: (v[1], v[0]))
    places = list(dict.fromkeys(v for v, _ in pts))
    tree = shapely.STRtree(shapely.points(np.array(places, dtype=float)))
    fixed = {v for v, loose in pts if not loose}
    to: dict = {}
    for i, v in enumerate(places):                          # those of the firm come first
        if v in to:
            continue
        to[v] = v
        for j in tree.query(Point(v), predicate="dwithin", distance=WELD):
            if places[j] not in to and places[j] not in fixed:
                to[places[j]] = v
    out = {}
    for n, q in lay.items():
        if n in firm:
            out[n] = q
            continue
        rs = [[to[v] for v in r] for r in rings_of(q.poly)]
        out[n] = Prism(Polygon(rs[0], [r for r in rs[1:] if len(set(r)) > 2] or None), q.z0, q.z1)
    return out


def _corners(q: Polygon) -> Polygon:
    """Without the corners that lie exactly on a straight wall."""
    rs = []
    for r in rings_of(q):
        rs.append([v for i, v in enumerate(r) if (v[0] - r[i - 1][0]) * (r[(i + 1) % len(r)][1] - v[1]) != (v[1] - r[i - 1][1]) * (r[(i + 1) % len(r)][0] - v[0])])
    return Polygon(rs[0], rs[1:] or None)


# ----------------------------------------------------------------------------- 3. settle

def settle(b: Building, k: int, polys: dict[str, Polygon], held: list, still: str | None) -> dict[str, Polygon]:
    """The walls of one storey moved, each along its own normal, until the areas are right again. `held`: lines (point, direction) that stay; `still`: a space whose
    walls all stay. Corners are the variables and every wall keeps its direction, so walls of any direction work. Each round is a linear programme."""
    brief = b.brief
    firm = _firm(b) | ({still} if still else set())
    flat = _layout.conform({n: Prism(q, 0, 3000) for n, q in polys.items()})
    number: dict = {}
    rings = {n: [[number.setdefault(v, len(number)) for v in r] for r in rings_of(q.poly)] for n, q in flat.items()}
    X = np.array(list(number), dtype=float)
    nv = len(X)
    owners: dict[tuple, list[str]] = {}
    for n, rs in rings.items():
        for r in rs:
            for i, v in enumerate(r):
                w = r[(i + 1) % len(r)]
                owners.setdefault((min(v, w), max(v, w)), []).append(n)
    edges = list(owners)
    # straight walls: edges that run on into each other
    up = list(range(len(edges)))

    def root(i: int) -> int:
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    at: dict[int, list[int]] = {}
    for i, (v, w) in enumerate(edges):
        at.setdefault(v, []).append(i)
        at.setdefault(w, []).append(i)
    for v, es in at.items():
        away = [_unit(X[edges[i][0] if edges[i][1] == v else edges[i][1]] - X[v]) for i in es]
        for i in range(len(es)):
            for j in range(i + 1, len(es)):
                if 180 - _turn(away[i], away[j]) < STRAIGHT:
                    up[root(es[i])] = root(es[j])
    line: dict[int, list[int]] = {}
    for i in range(len(edges)):
        line.setdefault(root(i), []).append(i)
    along = {}
    for r, es in line.items():
        i = max(es, key=lambda i: np.hypot(*(X[edges[i][1]] - X[edges[i][0]])))
        along[r] = _unit(X[edges[i][1]] - X[edges[i][0]])
    stays = {r for r, es in line.items() if any(n in firm for i in es for n in owners[edges[i]])
             or any(_turn(along[r], u) % 180 < STRAIGHT or 180 - _turn(along[r], u) < STRAIGHT for _, u in held)
             and any(abs(_cross(X[edges[i][m]] - p, u)) < 3 for i in es for m in (0, 1) for p, u in held if min(_turn(along[r], u), 180 - _turn(along[r], u)) < STRAIGHT)}
    # one number for every x (or y) that has to stay the same
    same = list(range(2 * nv))

    def head(i: int) -> int:
        while same[i] != i:
            same[i] = same[same[i]]
            i = same[i]
        return i
    slant, pinned = [], set()
    for r, es in line.items():
        ax = next((a for a in (0, 1) if all(X[edges[i][0]][a] == X[edges[i][1]][a] for i in es)), None)
        for i in es:
            v, w = edges[i]
            if ax is not None:
                same[head(2 * v + ax)] = head(2 * w + ax)
                if r in stays:
                    pinned.add(2 * v + ax)
            else:
                slant.append((v, w, r))
    pinned = {head(i) for i in pinned}
    heads = sorted({head(i) for i in range(2 * nv)})
    col = {h: i for i, h in enumerate(heads)}
    of = [col[head(i)] for i in range(2 * nv)]
    n = len(heads)
    rooms = [s for s in brief.spaces if s.program == "room" and s.name in flat and s.name not in firm]
    want = {s.name: gather._area(s) * 1e6 for s in rooms}
    if not rooms:
        return polys
    spec = door_spec(brief)
    door = to_mm(spec["room"]["w"] + 2 * spec["jamb"]) + 20
    clear = 1000 * gather._narrow(b) + 20
    circ = {s.name for s in brief.spaces if s.is_circulation}
    asked = brief.required_pairs() | {frozenset((s.name, s.wishes["via"])) for s in brief.spaces if s.wishes.get("via")} | {frozenset(c[:2]) for c in brief.contacts}
    ground = shapely.affinity.scale(b.grounds[k], 1000, 1000, origin=(0, 0))

    def area(P, name: str) -> float:
        return sum(0.5 * float(np.sum(P[r, 0] * np.roll(P[r, 1], -1) - np.roll(P[r, 0], -1) * P[r, 1])) for r in rings[name])

    def harm(P) -> float:
        off = [abs(area(P, s.name) / want[s.name] - 1) for s in rooms]
        return sum(20 * u + 1000 * max(0.0, u - NEARLY) for u in off)

    def shapes(P) -> dict[str, Polygon]:
        Q = np.rint(P)
        return {m: Polygon(Q[rs[0]], [Q[r] for r in rs[1:]] or None) for m, rs in rings.items() if m not in firm}

    def sound(P) -> bool:
        qs = shapes(P)
        if not all(q.is_valid and q.area > 1e6 for q in qs.values()):
            return False
        both = [*qs.values(), *(polys[m] for m in polys if m in firm)]
        one = shapely.union_all(both)
        return one.difference(ground.buffer(2)).area < 100 and abs(one.area - sum(q.area for q in both)) < 1000 * len(both)

    def facing(P) -> list[tuple]:
        """(corner, corner, direction, least): the second lies at least that far from the first."""
        out = []
        for s in brief.spaces:
            if s.name not in rings or s.name in firm:
                continue
            body = Polygon(P[rings[s.name][0]], [P[r] for r in rings[s.name][1:]] or None).buffer(5)
            sides = [(r[i], r[j]) for r in rings[s.name] for i, j in _runs([tuple(P[v]) for v in r])]
            pairs = []
            for m, (p, q) in enumerate(sides):
                u = _unit(P[q] - P[p])
                inn = np.array([-u[1], u[0]])
                for p2, q2 in sides[m + 1:]:
                    if _turn(u, P[p2] - P[q2]) > 12:
                        continue
                    lo, hi = max(0.0, (P[q2] - P[p]) @ u), min((P[q] - P[p]) @ u, (P[p2] - P[p]) @ u)
                    gap = min((P[p2] - P[p]) @ inn, (P[q2] - P[p]) @ inn)
                    if hi - lo > 1 and gap > 1 and body.covers(LineString([P[p] + u * (lo + hi) / 2, P[p] + u * (lo + hi) / 2 + inn * gap])):
                        pairs.append((min(gap, hi - lo), gap, p, p2, q2, inn))
            wide = max((f[0] for f in pairs), default=0.0) - 1         # both ways through the place where it is widest
            for f in pairs:
                least = clear if s.name in circ else max(1000 * gather._width(s) + 20, LEAST) if f[0] >= wide else LEAST
                out += [(f[2], f[3], f[5], least), (f[2], f[4], f[5], least)]
        return out

    def doors(P) -> list[tuple]:
        best: dict[frozenset, tuple] = {}
        for r, es in line.items():
            pairs: dict[frozenset, list[int]] = {}
            for i in es:
                if len(owners[edges[i]]) == 2:
                    pairs.setdefault(frozenset(owners[edges[i]]), []).extend(edges[i])
            for pair, vs in pairs.items():
                if pair in asked or len(pair & circ) >= 1:
                    s = sorted(vs, key=lambda v: float(P[v] @ along[r]))
                    long = float((P[s[-1]] - P[s[0]]) @ along[r])
                    if long > best.get(pair, (0.0,))[0]:
                        best[pair] = (long, s[0], s[-1], along[r])
        return [(a, z, u, door) for _, a, z, u in best.values()]

    def spare(P) -> list[tuple]:
        """Outer walls: (corner, corner, outward, how far there is ground)."""
        out = []
        solid = shapely.union_all([Polygon(P[rs[0]]) for m, rs in rings.items()] + [polys[m] for m in polys if m in firm])
        shut = shapely.union(solid, shapely.box(*(np.array(ground.bounds) + [-9e3, -9e3, 9e3, 9e3])).difference(ground))
        for name, rs in rings.items():
            if name in firm:
                continue
            for r in rs:
                for i, v in enumerate(r):
                    w = r[(i + 1) % len(r)]
                    if len(owners[(min(v, w), max(v, w))]) > 1:
                        continue
                    u = _unit(P[w] - P[v])
                    o = np.array([u[1], -u[0]])
                    far = 0.0
                    if np.hypot(*(P[w] - P[v])) > 20:
                        a, z = P[v] + u * 5, P[w] - u * 5
                        hit = Polygon([a + o * 3, z + o * 3, z + o * 2 * STRIDE, a + o * 2 * STRIDE]).intersection(shut)
                        far = 2 * STRIDE if hit.is_empty else max(0.0, float(((shapely.get_coordinates(hit) - P[v]) @ o).min()) - 3)
                    out.append((v, w, o, far / 2))         # half: something may come from the other side
        return out

    P = X.copy()
    worth = harm(P)
    for _ in range(ROUNDS):
        rows, cols, vals, rhs, price = [], [], [], [], []
        eq_r, eq_c, eq_v, ne = [], [], [], 0
        m = len(rooms)

        def add(terms: list, most: float, soft: float | None = None) -> None:
            r = len(rhs)
            for c, v in terms:
                rows.append(r)
                cols.append(c)
                vals.append(v)
            if soft is not None:
                rows.append(r)
                cols.append(-1 - len(price))
                vals.append(-1.0)
                price.append(soft)
            rhs.append(most)
        step = lambda v, d, sign: [(of[2 * v], sign * d[0]), (of[2 * v + 1], sign * d[1])]  # noqa: E731

        def apart(a: int, z: int, d, least: float, soft: bool) -> None:
            now = float((P[z] - P[a]) @ d)
            add(step(a, d, 1.0) + step(z, d, -1.0), now - min(now, least))
            if soft and least > now + 1:
                add(step(a, d, 1.0) + step(z, d, -1.0), now - least, 0.3)
        for (v, w), _ in owners.items():
            u = _unit(P[w] - P[v])
            apart(v, w, u, KEEP, False)
        for a, z, d, least in facing(P):
            apart(a, z, d, least, True)
        for a, z, d, least in doors(P):
            apart(a, z, d, least, True)
        for v, w, o, far in spare(P):
            add(step(v, o, 1.0), far)
            add(step(w, o, 1.0), far)
        for v, w, r in slant:
            q = np.array([-along[r][1], along[r][0]])
            for terms in ([step(v, q, 1.0), step(w, q, 1.0)] if r in stays else [step(v, q, 1.0) + step(w, q, -1.0)]):
                for c, val in terms:
                    eq_r.append(ne)
                    eq_c.append(c)
                    eq_v.append(val)
                ne += 1
        for i, s in enumerate(rooms):
            grad: dict[int, float] = {}
            for r in rings[s.name]:
                x, y = P[r, 0], P[r, 1]
                gx, gy = (np.roll(y, -1) - np.roll(y, 1)) / 2, (np.roll(x, 1) - np.roll(x, -1)) / 2
                for v, a, c in zip(r, gx, gy):
                    grad[of[2 * v]] = grad.get(of[2 * v], 0.0) + a
                    grad[of[2 * v + 1]] = grad.get(of[2 * v + 1], 0.0) + c
            miss = area(P, s.name) / want[s.name] - 1
            for sign in (1.0, -1.0):
                add([(c, sign * g / want[s.name]) for c, g in grad.items()] + [(2 * n + i, -1.0)], -sign * miss)
            add([(2 * n + i, 1.0), (2 * n + m + i, -1.0)], NEARLY - 0.005)
        total = 2 * n + 2 * m + len(price)                 # every step as plus and minus, so its length has a price
        rows, cols, vals = np.array(rows), np.array(cols), np.array(vals)
        cols = np.where(cols < 0, 2 * n + 2 * m - 1 - cols, cols)
        mirror = cols < n
        A = coo_matrix((np.r_[vals, -vals[mirror]], (np.r_[rows, rows[mirror]], np.r_[cols, cols[mirror] + n])), shape=(len(rhs), total)).tocsr()
        E = coo_matrix((np.r_[eq_v, [-v for v in eq_v]], (np.r_[eq_r, eq_r].astype(int), np.r_[eq_c, [c + n for c in eq_c]].astype(int))), shape=(ne, total)).tocsr() if ne else None
        cost = np.r_[np.full(2 * n, 3e-4), np.full(m, 20.0), np.full(m, 1000.0), price]
        most = [0.0 if h in pinned else STRIDE for h in heads]
        res = linprog(cost, A_ub=A, b_ub=np.array(rhs), A_eq=E, b_eq=np.zeros(ne) if ne else None,
                      bounds=[(0, v) for v in most] * 2 + [(0, None)] * (2 * m + len(price)), method="highs")
        if res.x is None:
            break
        d = res.x[:n] - res.x[n:2 * n]
        D = np.array([[d[of[2 * v]], d[of[2 * v + 1]]] for v in range(nv)])
        for t in (1.0, 0.5, 0.25):                          # areas are not linear in both directions at once
            Q = P + t * D
            now = harm(Q)
            if (now < worth - 1e-3 or price and now < worth + 5) and sound(Q):
                break
        else:
            break
        gain, P, worth = worth - now, Q, now
        if np.abs(D).max() < 1 or gain < 0.05:
            break
    return {**polys, **{m: _corners(q) for m, q in shapes(P).items()}}


def _cross(a, b_) -> float:
    return float(a[0] * b_[1] - a[1] * b_[0])


# ----------------------------------------------------------------------------- all of it

def building(brief: Brief, lay: Layout) -> Building:
    """A plan that comes back from an editor, with the brief `handles` gave."""
    names = {s.name for s in brief.spaces}
    if not brief.void:
        raise EditRefused("the brief of an edited plan needs its void")
    if set(lay) - names:
        raise EditRefused(f"the plan has spaces the brief does not know: {', '.join(sorted(set(lay) - names)[:5])}")
    H = float(brief.level_height or max(s.h for s in brief.spaces))
    return Building(brief, _sets.read(brief)[0], lay, storey_grounds(brief), H, [], 0.0, 0, 0)


def apply(b: Building, e: dict, adjust: bool = True) -> tuple[Building, dict]:
    """One edit: (the new building, what became of it). `e`:

    {"kind": "wall", "level", "a", "b", "p", "q", "by", "whole"}: a wall of `walls`, `by` metres from a towards b; `whole` takes all that stands in one line with it
    {"kind": "way", "space", "node" or "leg", "by": [dx, dy], "at", "style"} or {..., "leg", "width"}: a corridor, see `redraw`

    `adjust`: the other walls make up for it."""
    try:
        if e.get("kind") == "wall":
            k = int(e["level"])
            if k not in b.grounds:
                raise EditRefused(f"there is no storey {k}")
            polys = _stands(b, k)
            new, went, why, held = _drag_wall(b, e, polys)
            still = None
        elif e.get("kind") == "way":
            k = b.layout[e["space"]].z0 // to_mm(b.H) if e.get("space") in b.layout else 0
            polys = _stands(b, k)
            new, went, why, still = _drag_way(b, e, polys)
            held = []
        else:
            raise EditRefused("an edit is of kind wall or way")
    except (KeyError, IndexError, TypeError, ValueError) as err:
        if isinstance(err, VolumeInvalid):
            raise
        raise EditRefused(f"the edit cannot be read: {err}")
    firm = _firm(b)
    _trim(new, polys, firm)
    new = _exact(new)

    def put(polys2: dict) -> Building:
        lay = {n: q if n in firm or n not in polys2 else Prism(polys2[n], q.z0, q.z1) for n, q in b.layout.items()}
        if _layout.slanted(lay):
            lay = _weld(lay, firm)
        return replace(b, layout=_layout.conform(lay, stacked=_layout.slanted(lay)))
    out = put(new)
    sound = lambda x: all(q.poly.is_valid for q in x.layout.values())  # noqa: E731
    if adjust:
        moved = put(_exact(settle(b, k, new, held, still)))
        if sound(moved) and (not sound(out) or _broken(moved) <= _broken(out)):
            out = moved
    if not sound(out):
        raise EditRefused("the walls would cross here")
    return out, {"went": round(went, 3), "stopped": why}


def _broken(b: Building) -> tuple[int, float]:
    ch = gather.checks(b, Table(b.layout, conformed=True))
    off = [abs(b.layout[s.name].area / 1e6 / gather._area(s) - 1) for s in b.brief.spaces if s.program == "room" and s.name in b.layout]
    return sum(not ok for ok, _ in ch.values()), sum(max(0.0, v - NEARLY) for v in off)


def solve(brief: Brief, lay: Layout, e: dict, adjust: bool = True) -> dict:
    """One edit with every reading of a volume."""
    b, told = apply(building(brief, lay), e, adjust)
    return {**gather.describe(b), "edited": told}
