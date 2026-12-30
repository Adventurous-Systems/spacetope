"""M49 C2: departments as wings off a public street (docs/M49.md).

A brief with `groups` is laid out in two steps.

1. **The wing.** A group with its own corridor is a rectangle cut into bands: two bands on one corridor (`spine`), or two outer bands and
   two rows of inner rooms with the corridor running round them (`ring`). The order of the rooms and the band each is in are searched; the depth of a
   band follows from the areas in it, so every room has exactly the area it asks. A small room takes a corner at the corridor and the
   room beside it bends round it, which gives L and T shaped rooms; a room entered through another (`via`) stands with it.
   Small groups that share a corridor stand one after the other along one side of it.
2. **The building.** On every storey a street runs past the stairs and lifts, which stand in one place on all storeys, and the wings leave it
   on both sides. A wing stands over the storey below where it can. Where it cannot, it hangs over, and the result says how far.

Everything is a rectangle in whole millimetres until the end, when the rectangles of a room are joined into its outline. No kernel.
`solve` returns what `volume.solve` returns, so every consumer of a volume can show it.
"""
from __future__ import annotations

import math
import random
import re
import time
from dataclasses import dataclass, field, replace

import shapely
import shapely.affinity
from shapely.geometry import box as _rect

from . import affinity as _aff
from . import groups as _gr
from . import layout as _layout
from .brief import Brief, Space
from .circulation import Problem, door_spec
from .layout import Layout, Prism
from .storeys import VolumeInvalid, storey_grounds

STREET = 3.0            # m, when the brief gives no corridor width
COURT = 9.0             # m between two wings on one side of the street, so that the rooms between them have light
STEPS = 4000            # moves in one search
STARTS = 10             # searches of one wing at most; most need four
BROKEN = 15.0           # what a room without its width or its door costs, at least
CORNER = (1.8, 2.1, 2.4, 2.7, 3.0, 3.6)     # depths tried for a room standing in the corner of another


@dataclass
class Room:
    name: str
    area: float
    width: float
    light: bool             # wants an outside wall
    via: str | None = None


@dataclass
class Cluster:
    """Rooms that stand together: a room with those entered from it, or a room entered from others with all of those."""
    rooms: list[Room]
    host: Room
    sats: list[Room] = field(default_factory=list)      # in the corridor corners of the host
    fronts: list[Room] = field(default_factory=list)    # a row at the corridor with the host behind it
    inner: list[Room] = field(default_factory=list)     # beside the host, behind the row

    @property
    def area(self) -> float:
        return sum(r.area for r in self.rooms)


def _short(have: float, need: float) -> float:
    return 0.0 if have >= need - 1e-9 else BROKEN + 60.0 * (need - have) / need


def _aspect(a: float, b: float) -> float:
    r = max(a, b) / max(1e-6, min(a, b))
    return 0.8 * (r - 1.8) if r > 1.8 else 0.0


def clusters(rooms: list[Room], door_pairs: list[tuple[str, str]]) -> list[Cluster]:
    by = {r.name: r for r in rooms}
    root = {n: n for n in by}

    def find(n: str) -> str:
        while root[n] != n:
            n = root[n]
        return n
    for r in rooms:
        if r.via in by:
            root[find(r.name)] = find(r.via)
    entered = {r.name for r in rooms if r.via in by}
    for a, b in door_pairs:             # a door to a room that is entered through others (the exit bay of a theatre) joins its cluster
        if a in by and b in by and (a in entered) != (b in entered):
            root[find(a)] = find(b)
    sets: dict[str, list[Room]] = {}
    for r in rooms:
        sets.setdefault(find(r.name), []).append(r)
    out = []
    for rs in sets.values():
        big = max(rs, key=lambda r: r.area)
        if big.via in by:
            inner = [r for r in rs if r.via == big.name]
            fronts = [r for r in rs if r is not big and r not in inner]
            fronts.sort(key=lambda r: (r.name != big.via, -r.area))
            out.append(Cluster(rs, big, fronts=fronts, inner=inner))
        else:
            out.append(Cluster(rs, big, sats=[r for r in rs if r is not big]))
    return out


# ----------------------------------------------------------------------------- one band

@dataclass
class Bay:
    left: list[Room]
    host: Room
    right: list[Room]
    cluster: Cluster | None = None      # set for a row-and-host bay


def _need(r: Room, door: float) -> float:
    return max(r.width, door)


def bays_of(band: list[Cluster], d: float, door: float) -> list[Bay]:
    """The band as bays. A room too small to run the full depth goes into the corner of the room before or after it."""
    out: list[Bay] = []
    wait: list[Room] = []
    for c in band:
        if c.fronts:
            if wait and out:
                out[-1].right += wait
                wait = []
            out.append(Bay([], c.host, [], c))
            continue
        if not c.sats and c.area / d < _need(c.host, door):
            if out and out[-1].cluster is None and not out[-1].right and not wait:
                out[-1].right.append(c.host)
            else:
                wait.append(c.host)
            continue
        half = len(c.sats) if len(c.sats) == 1 and len(out) % 2 else (len(c.sats) + 1) // 2 if len(c.sats) > 1 else 0
        out.append(Bay(wait + c.sats[:half], c.host, list(c.sats[half:])))
        wait = []
    if wait:
        if out and out[-1].cluster is None:
            out[-1].right += wait
        else:
            out += [Bay([], r, []) for r in wait]
    return out


def bay_cost(b: Bay, d: float, door: float) -> tuple[float, float, float]:
    """(penalty, width, depth of the corners or of the front row)."""
    if b.cluster is not None:
        c = b.cluster
        total = c.area + sum(r.area for r in b.left + b.right)
        w = total / d
        front = sum(r.area for r in c.fronts)
        r = front / w
        back = d - r
        side = sum(x.area for x in c.inner) / back
        cost = 60.0 * len(b.left + b.right)
        cost += _short(min(back, w - side), c.host.width) + _aspect(back, w - side)
        x = 0.0
        for f in c.fronts:
            fw = f.area / r
            cost += _short(min(fw, r), f.width) + 0.5 * _aspect(fw, r)
            cost += _short(min(x + fw, w) - max(x, side), door)
            x += fw
        for i in c.inner:
            cost += _short(min(side, i.area / side), i.width) + 0.5 * _aspect(side, i.area / side)
        return cost, w, r
    sats = b.left + b.right
    w = (b.host.area + sum(s.area for s in sats)) / d
    if not sats:
        return _short(min(w, d), _need(b.host, door)) + _aspect(w, d), w, d
    al, ar = sum(s.area for s in b.left), sum(s.area for s in b.right)
    best = None
    for e in CORNER:
        if e > d - 1.2:
            e = d
        cost = 0.0
        for s in sats:
            sw = s.area / e
            cost += _short(min(sw, e), _need(s, door)) + 0.6 * _aspect(sw, e)
        f = w - (al + ar) / e
        main = max(min(w, d - e), min(f, d)) if f > 0 else 0.0
        cost += _short(f, door + (0.3 if b.host.area >= 16 else 0.0)) + _short(main, b.host.width)
        if e < d and d - e < 2.0:
            cost += 1.5 * (2.0 - (d - e))
        cost += 0.5 * _aspect(w, d) + 0.3 * max(0, len(sats) - 2)
        if best is None or cost < best[0]:
            best = (cost, w, e)
        if e == d:
            break
    return best


def draw_bay(b: Bay, u0: int, u1: int, d: int, corner: float) -> list[tuple[str, int, int, int, int]]:
    """The rectangles of a bay between u0 and u1, v from the corridor (0) to the back (d), whole millimetres."""
    mm = lambda x: int(round(x * 1000))  # noqa: E731
    out = []
    if b.cluster is not None:
        c = b.cluster
        r = mm(corner)
        w = u1 - u0
        front = sum(x.area for x in c.fronts)
        at = 0.0
        for x in c.fronts:
            a = u0 + round(w * at / front)
            at += x.area
            out.append((x.name, a, 0, u0 + round(w * at / front), r))
        side = 0
        if c.inner:
            inner = sum(x.area for x in c.inner)
            side = round(inner * 1e6 / (d - r))
            at = 0.0
            for x in c.inner:
                a = r + round((d - r) * at / inner)
                at += x.area
                out.append((x.name, u0, a, u0 + side, r + round((d - r) * at / inner)))
        out.append((c.host.name, u0 + side, r, u1, d))
        return out
    e = min(d, mm(corner))
    x = u0
    for s in b.left:
        sw = round(s.area * 1e6 / e)
        out.append((s.name, x, 0, x + sw, e))
        x += sw
    y = u1
    for s in reversed(b.right):
        sw = round(s.area * 1e6 / e)
        out.append((s.name, y - sw, 0, y, e))
        y -= sw
    if e == d or (not b.left and not b.right):
        out.append((b.host.name, x, 0, y, d))
    else:
        out.append((b.host.name, x, 0, y, e))
        out.append((b.host.name, u0, e, u1, d))
    return out


# ----------------------------------------------------------------------------- one wing

@dataclass
class Wing:
    """A wing in its own coordinates: x across it from 0 to `w`, y away from the street from 0 to `l`, millimetres."""
    name: str
    group: str | None               # the group whose corridor it is; None for a corridor that small groups share
    kind: str                       # spine | ring
    w: int
    l: int
    pieces: list[tuple[str, int, int, int, int]]
    hall: tuple[int, int]           # x range in which the corridor meets the street
    tops: tuple[str, ...]           # every outermost group standing in it
    cost: float = 0.0
    lit: tuple[int, int] = (0, 0)   # y from the street of the first room that needs its outside wall, at x = 0 and at x = w
    others: tuple["Wing", ...] = ()     # the same rooms in the other type of wing


@dataclass
class Item:
    """What a band is a list of: clusters that must stay side by side, because they are one group inside the wing."""
    clusters: list[Cluster]


@dataclass
class WingSpec:
    name: str
    group: str | None
    items: list[Item]
    corridor: float
    front: set[str]
    hub: str | None
    hub_distance: float | None
    contacts: list[tuple[str, str]]
    tops: tuple[str, ...]
    max_length: float
    door: float


def _wing_state(spec: WingSpec, kind: str, bands: list[list[Item]], length: float, memo: dict | None = None):
    """(cost, per band: (depth, bays with (penalty, width, corner)))."""
    cw = spec.corridor
    cost, out = 0.0, []
    where: dict[str, tuple[int, float]] = {}
    for bi, band in enumerate(bands):
        inner = kind == "ring" and bi >= 2
        run = length - 2 * cw if inner else length
        key = tuple(id(it) for it in band)
        known = memo.get(key) if memo is not None else None
        if known is None:
            flat = [c for it in band for c in it.clusters]
            known = (sum(c.area for c in flat), flat, {})
            if memo is not None:
                memo[key] = known
        area, flat, at_depth = known
        if area <= 0 or run <= 1.0:
            return 1e9, []
        d = area / run
        if d < 1.8:
            return 1e6 * (3 - d), []
        costed = at_depth.get(d)
        if costed is None:
            costed = at_depth[d] = [(b, bay_cost(b, d, spec.door)) for b in bays_of(flat, d, spec.door)]
        done = []
        u = cw if inner else 0.0
        for b, c in costed:
            cost += c[0]
            names = [r.name for r in (b.cluster.rooms if b.cluster else [])] + [r.name for r in b.left + b.right + [b.host]]
            for n in names:
                where[n] = (bi, u + c[1] / 2)
            if inner:
                cost += 80.0 * sum(1 for r in b.left + b.right + [b.host] if r.light)
            else:
                cost += 80.0 * sum(1 for r in b.left + b.right if r.light)
            u += c[1]
            done.append((b, c))
        out.append((d, done))
    width = sum(d for d, _ in out[:2]) + (cw if kind == "spine" else 2 * cw + sum(d for d, _ in out[2:]))
    hall = length * cw if kind == "spine" else 2 * length * cw + 2 * cw * sum(d for d, _ in out[2:])
    cost += 0.04 * hall + 0.6 * _aspect(length, width) + (30.0 + length if length > spec.max_length else 0.0)
    for n in spec.front:
        if n in where:
            cost += 0.35 * where[n][1]
    if spec.hub in where:
        hu = where[spec.hub][1]
        far = max(abs(u - hu) for _, u in where.values())
        cost += 0.12 * far
        if spec.hub_distance:           # half the wing's width is walked as well
            cost += 6.0 * max(0.0, far + width / 2 - spec.hub_distance)
    for a, b in spec.contacts:
        if a in where and b in where:
            (ba, ua), (bb, ub) = where[a], where[b]
            cost += 6.0 + 0.2 * abs(ua - ub) if ba != bb else 0.3 * max(0.0, abs(ua - ub) - 4.0)
    return cost, out


def wing(spec: WingSpec, seed: int, steps: int = STEPS) -> list[Wing]:
    """The wings the seeded search finds, best first, at most one of each type. Both types are searched twice; then the better one again,
    until every room has its width and its door, or `STARTS` searches are spent."""
    best: dict[str, tuple] = {}

    def look(kind: str, i: int) -> None:
        r = _search(spec, kind, f"{spec.name}|{kind}|{seed}|{i}", steps)
        if r and r[0] < 1e5 and (kind not in best or r[0] < best[kind][0]):
            best[kind] = r
    for kind in ("spine", "ring") if spec.group else ("spine",):
        look(kind, 0)
        look(kind, 1)
    for i in range(2, STARTS):
        if not best:
            break
        kind = min(best, key=lambda k: best[k][0])
        _, state = _wing_state(spec, kind, best[kind][1], best[kind][2])
        if best[kind][2] <= spec.max_length and all(c[0] < BROKEN for _, bays in state for _, c in bays):
            break
        look(kind, i)
    return [_draw(spec, k, r[1], r[2], r[0]) for k, r in sorted(best.items(), key=lambda kv: kv[1][0])]


def _search(spec: WingSpec, kind: str, seed: str, steps: int):
    rng = random.Random(seed)
    memo: dict = {}
    nb = 2 if kind == "spine" else 4
    items = list(spec.items)
    if len(items) < nb:
        return None
    total = sum(c.area for it in items for c in it.clusters)
    share = [0.5, 0.5] if kind == "spine" else [0.34, 0.34, 0.16, 0.16]
    bands: list[list[Item]] = [[] for _ in range(nb)]
    load = [0.0] * nb
    outer = {id(it): any(r.light for c in it.clusters for r in c.rooms) or any(c.fronts for c in it.clusters) for it in items}
    big_first = sorted(items, key=lambda it: -sum(c.area for c in it.clusters) + rng.random())
    for it in big_first:
        cand = range(2) if outer[id(it)] or kind == "spine" else range(nb)
        i = min(cand, key=lambda j: load[j] / share[j])
        bands[i].append(it)
        load[i] += sum(c.area for c in it.clusters)
    for b in range(nb):
        if not bands[b]:
            j = max(range(nb), key=lambda q: len(bands[q]))
            bands[b].append(bands[j].pop())
    for b in bands:
        rng.shuffle(b)
    length = min(spec.max_length, total / (13.0 if kind == "spine" else 20.0))
    cost, _ = _wing_state(spec, kind, bands, length, memo)
    best = (cost, [list(b) for b in bands], length)
    T0, T1 = 12.0, 0.08
    keep: list[Item] = []           # an id stays one item's for the whole search
    for s in range(steps):
        T = T0 * (T1 / T0) ** (s / steps)
        nl = length
        saved = None
        m = rng.random()
        if m < 0.22:
            nl = min(spec.max_length, max(4.0, length * math.exp(rng.gauss(0, 0.06))))
        else:
            i, j = rng.randrange(nb), rng.randrange(nb)
            if not bands[i]:
                continue
            saved = [(q, list(bands[q])) for q in {i, j}]
            a = rng.randrange(len(bands[i]))
            if j >= 2 and outer[id(bands[i][a])]:       # never into the core: it needs an outside wall
                continue
            if m < 0.55:
                it = bands[i].pop(a)
                bands[j].insert(rng.randint(0, len(bands[j])), it)
            elif m < 0.9:
                if not bands[j]:
                    continue
                b = rng.randrange(len(bands[j]))
                if i >= 2 and outer[id(bands[j][b])]:
                    continue
                bands[i][a], bands[j][b] = bands[j][b], bands[i][a]
            else:
                it = bands[i][a]
                if len(it.clusters) < 2:
                    continue
                cs = list(it.clusters)
                p, q = rng.sample(range(len(cs)), 2)
                cs[p], cs[q] = cs[q], cs[p]
                bands[i][a] = new = Item(cs)
                keep.append(new)
                outer[id(new)] = outer[id(it)]
        c, _ = _wing_state(spec, kind, bands, nl, memo)
        if c <= cost or rng.random() < math.exp((cost - c) / T):
            cost, length = c, nl
            if c < best[0]:
                best = (c, [list(b) for b in bands], nl)
        elif saved:
            for q, b in saved:
                bands[q] = b
    return best


def _draw(spec: WingSpec, kind: str, bands: list[list[Item]], length: float, cost: float) -> Wing:
    mm = lambda x: int(round(x * 1000))  # noqa: E731
    _, state = _wing_state(spec, kind, bands, length)
    L, cw = mm(length), mm(spec.corridor)
    d = [mm(s[0]) for s in state]
    hall = f"{spec.name}_corridor"
    pieces: list[tuple[str, int, int, int, int]] = []

    def put(bi: int, u0: int, u1: int, place) -> None:
        bays = state[bi][1]
        whole = sum(c[1] for _, c in bays)
        at = 0.0
        for b, c in bays:
            a = u0 + round((u1 - u0) * at / whole)
            at += c[1]
            for n, p0, q0, p1, q1 in draw_bay(b, a, u0 + round((u1 - u0) * at / whole), d[bi], c[2]):
                x0, x1 = place(q0), place(q1)
                pieces.append((n, min(x0, x1), p0, max(x0, x1), p1))
    put(0, 0, L, lambda v: d[0] - v)
    if kind == "spine":
        put(1, 0, L, lambda v: d[0] + cw + v)
        pieces.append((hall, d[0], 0, d[0] + cw, L))
        return _finish(spec, bands, Wing(spec.name, spec.group, kind, d[0] + cw + d[1], L, pieces, (d[0], d[0] + cw), spec.tops, cost))
    x2 = d[0] + cw                      # inner rooms from here
    x3 = x2 + d[2] + d[3]
    put(2, cw, L - cw, lambda v: x2 + v)
    put(3, cw, L - cw, lambda v: x3 - v)
    put(1, 0, L, lambda v: x3 + cw + v)
    pieces += [(hall, d[0], 0, x3 + cw, cw), (hall, d[0], L - cw, x3 + cw, L), (hall, d[0], cw, x2, L - cw), (hall, x3, cw, x3 + cw, L - cw)]
    return _finish(spec, bands, Wing(spec.name, spec.group, kind, x3 + cw + d[1], L, pieces, (d[0], x3 + cw), spec.tops, cost))


def _finish(spec: WingSpec, bands: list[list[Item]], w: Wing) -> Wing:
    """Number rooms that are alike in the order one walks past them (bed 1, bed 2, ...) and note where light is needed first."""
    order: dict[str, int] = {}
    for i, p in enumerate(w.pieces):        # they come band by band, from the street outwards
        order.setdefault(p[0], i)
    families: dict[tuple, list[Cluster]] = {}
    for band in bands:
        for it in band:
            for c in it.clusters:
                key = tuple(sorted((re.sub(r"_\d+", "_#", r.name), r.area, r.width) for r in c.rooms))
                families.setdefault(key, []).append(c)
    number = lambda n: [int(x) for x in re.findall(r"_(\d+)", n)]  # noqa: E731
    names: dict[str, str] = {}
    for cs in families.values():
        inside = {r.name for c in cs for r in c.rooms}
        if len(cs) < 2 or any((a in inside) != (b in inside) for a, b in spec.contacts):
            continue
        plain = [sorted((re.sub(r"_\d+", "_#", r.name), number(r.name), r.name) for r in c.rooms) for c in cs]
        if any(len({q[0] for q in p}) != len(p) for p in plain):        # two alike in one cluster: leave the names alone
            continue
        walked = sorted(range(len(cs)), key=lambda i: order[cs[i].host.name])
        written = sorted(range(len(cs)), key=lambda i: [q[1] for q in plain[i]])
        for a, b in zip(walked, written):
            names.update({p[2]: q[2] for p, q in zip(plain[a], plain[b])})
    lit = {r.name for band in bands for it in band for c in it.clusters for r in c.rooms if r.light}
    first = [min((y0 for n, x0, y0, x1, y1 in w.pieces if n in lit and (x0 == 0 if side == 0 else x1 == w.w)), default=w.l) for side in (0, 1)]
    return replace(w, pieces=[(names.get(n, n), *q) for n, *q in w.pieces], lit=(first[0], first[1]))


# ----------------------------------------------------------------------------- the building

def _flip(w: Wing) -> Wing:
    return replace(w, pieces=[(n, w.w - x1, y0, w.w - x0, y1) for n, x0, y0, x1, y1 in w.pieces], hall=(w.w - w.hall[1], w.w - w.hall[0]),
                   lit=(w.lit[1], w.lit[0]))


@dataclass
class Placed:
    wing: Wing
    x: int
    north: bool


def _storey_choices(ws: list[Wing], core: int, depth: int, court: int, below: list[Placed], rng: random.Random, tries: int = 400):
    """Ways to hang the wings of one storey on the street: side, order and place. The stairs and lifts stand north, from 0 to `core`."""
    marks = sorted({p.x for p in below} | {p.x + p.wing.w for p in below})
    for _ in range(tries):
        order = rng.sample(ws, len(ws))
        north_left, north_right, south = [], [], []
        for w in order:
            w = rng.choice((w, w, *w.others))
            w = _flip(w) if rng.random() < 0.5 else w
            rng.choice([north_right, south] if not core else [north_left, north_right, south, south]).append(w)
        out = []
        x = core
        for i, w in enumerate(north_right):
            x += court if i else 0 if w.lit[0] >= depth else 3000       # clear of the stairs when they would take its light
            out.append(Placed(w, x, True))
            x += w.w
        x = 0
        for i, w in enumerate(north_left):
            x -= w.w + (court if i else 0 if w.lit[1] >= depth else 3000)
            out.append(Placed(w, x, True))
        if south:
            run = sum(w.w for w in south) + court * (len(south) - 1)
            x = rng.choice([core // 2 - run // 2, 0, core - run] + marks + [m - run for m in marks])
            for w in south:
                out.append(Placed(w, x, False))
                x += w.w + court
        yield out


def _street(placed: list[Placed], core: int, reach: int) -> tuple[int, int]:
    """The street runs from the stairs to the nearest `reach` of every wing's corridor."""
    lo, hi = (0, core) if core else (None, None)
    if lo is None:
        p = placed[0]
        lo, hi = p.x + p.wing.hall[0], p.x + p.wing.hall[1]
    for p in placed:
        a, b = p.x + p.wing.hall[0], p.x + p.wing.hall[1]
        if a >= hi:
            hi = min(b, a + reach)
        elif b <= lo:
            lo = max(a, b - reach)
        else:                       # overlaps already; make sure by at least `reach`
            if min(b, hi) - max(a, lo) < reach:
                if b > hi:
                    hi = min(b, max(a, lo) + reach)
                else:
                    lo = max(a, min(b, hi) - reach)
    return lo, hi


def _outline(p: Placed, sw: int):
    return _rect(p.x, sw, p.x + p.wing.w, sw + p.wing.l) if p.north else _rect(p.x, -p.wing.l, p.x + p.wing.w, 0)


def _reach(up, down) -> float:
    """How far, in metres, the farthest corner of a storey is from the outline of the one below."""
    return float(shapely.distance(shapely.points(shapely.get_coordinates(up)), down).max()) / 1000


def assemble(storeys: list[list[Wing]], core: tuple[int, int], sw: int, reach: int, grounds, groups, seed: int):
    """Hang the wings of every storey on the street, from the ground up. Returns (cost, placed per storey, streets, shift, outside m2)."""
    rng = random.Random(f"assemble|{seed}")
    best = None
    whole = shapely.union_all(list(grounds.values()))
    gx0, gy0, gx1, gy1 = (int(round(v * 1000)) for v in whole.bounds)
    for _start in range(6):
        placed_all: list[list[Placed]] = []
        streets, outlines = [], []
        cost = 0.0
        for k, ws in enumerate(storeys):
            pick = None
            for placed in _storey_choices(ws, core[0], core[1], int(COURT * 1000), placed_all[-1] if placed_all else [], rng):
                lo, hi = _street(placed, core[0], reach) if placed else (0, core[0])
                parts = [_outline(p, sw) for p in placed] + [_rect(lo, 0, hi, sw)] + ([_rect(0, sw, core[0], sw + core[1])] if core[0] else [])
                u = shapely.union_all(parts)
                c = 1.0 * (hi - lo) * sw / 1e6
                c += 0.5 * sum(p.wing.cost for p in placed)
                if outlines:        # what hangs over costs a little, and how far it does costs more
                    c += 0.1 * u.difference(outlines[-1]).area / 1e6 + 0.15 * _reach(u, outlines[-1]) ** 2
                b = shapely.union_all(outlines + [u]).bounds
                over = max(0, b[2] - b[0] - (gx1 - gx0)) + max(0, b[3] - b[1] - (gy1 - gy0))
                c += 50.0 * over / 1000 + 0.15 * ((b[2] - b[0]) + (b[3] - b[1])) / 1000
                c += _wished(placed, placed_all, outlines, groups, sw)
                if pick is None or c < pick[0]:
                    pick = (c, placed, (lo, hi), u)
            if pick is None:
                pick = (0.0, [], (0, core[0]), _rect(0, 0, core[0], sw + core[1]))
            cost += pick[0]
            placed_all.append(pick[1])
            streets.append(pick[2])
            outlines.append(pick[3])
        b = shapely.union_all(outlines).bounds
        dx = gx0 + max(0, (gx1 - gx0 - int(b[2] - b[0])) // 2) - int(b[0])
        dy = gy0 + max(0, (gy1 - gy0 - int(b[3] - b[1])) // 2) - int(b[1])
        moved = [shapely.affinity.translate(o, dx, dy) for o in outlines]
        out = sum(m.difference(shapely.affinity.scale(grounds[k], 1000, 1000, origin=(0, 0))).area for k, m in enumerate(moved)) / 1e6
        cost += 20.0 * out
        if best is None or cost < best[0]:
            best = (cost, placed_all, streets, (dx, dy), out, moved)
    return best


def _wished(placed: list[Placed], below: list[list[Placed]], outlines: list, groups: dict, sw: int) -> float:
    at = {t: _outline(p, sw) for p in placed for t in p.wing.tops}
    under = {t: _outline(p, sw) for ps in below for p in ps for t in p.wing.tops}
    c = 0.0
    for t, o in at.items():
        for a in groups[t].affinities:
            w = 60.0 if a["strength"] == "must" else 12.0
            for other in a["others"]:
                if a["kind"] == "near" and other in at:
                    c += w * min(1.0, o.distance(at[other]) / 60000)
                elif a["kind"] == "apart" and other in at:
                    c += w * (at[other].distance(o) < 1)
                elif a["kind"] == "stack" and other in under:
                    share = o.intersection(under[other]).area / min(o.area, under[other].area)
                    c += w * (1.0 - min(1.0, share / 0.6))
        for u, q in under.items():
            for a in groups[u].affinities:
                if a["kind"] == "stack" and t in a["others"]:
                    c += 12.0 * (1.0 - min(1.0, o.intersection(q).area / min(o.area, q.area) / 0.6))
    return c


def _levels(groups: dict, n: int, areas: dict[str, float], seed: int) -> dict[str, int]:
    """The storey of every outermost group: as written, else the emptiest that its wishes allow."""
    tops = [p for p, g in groups.items() if g.parent is None]
    lv = {p: groups[p].level for p in tops if groups[p].level is not None}
    load = [0.0] * n
    for p, k in lv.items():
        load[k] += areas[p]
    rng = random.Random(f"levels|{seed}")
    for p in sorted((p for p in tops if p not in lv), key=lambda p: (-areas[p], rng.random())):
        def cost(k: int, p: str = p) -> float:
            c = load[k] + areas[p]
            for a in groups[p].affinities:
                w = 1e5 if a["strength"] == "must" else 600.0
                if a["kind"] == "ground":
                    c += w * (k != 0)
                elif a["kind"] == "top":
                    c += w * (k != n - 1)
                for o in a["others"]:
                    if o in lv:
                        c += w * ((lv[o] != k) if a["kind"] in ("near", "same_level") else (abs(lv[o] - k) != 1) if a["kind"] == "stack" else 0)
            return c
        lv[p] = min(range(n), key=cost)
        load[lv[p]] += areas[p]
    return lv


def _cores(brief: Brief, n: int) -> list[tuple[str, str, float, float]]:
    c = brief.circulation or {}
    out = [(str(s["name"]), "stair", float(s["w"]), float(s["l"])) for s in c.get("stairs") or []]
    lifts = [(str(s["name"]), "elevator", float(s["w"]), float(s["l"])) for s in c.get("lifts") or []]
    if n > 1 and not out:
        out = [("stair", "stair", 5.6, 3.2)]
    if n == 1:
        return []
    half = (len(out) + 1) // 2           # stairs at both ends of the row, lifts between them
    return out[:half] + lifts + out[half:]


def validate(brief: Brief, n: int) -> list[Problem]:
    out = []
    if not brief.void:
        out.append(Problem("void", "a brief with groups needs a void: the largest outline each storey may have"))
    for g in brief.groups:
        if isinstance(g, dict) and isinstance(g.get("level"), int) and g["level"] >= n > 0:
            out.append(Problem("group_level", f"group {g.get('name')}: level {g['level']} is not one of the {n} storeys of the void"))
    known = {str(s.get("name")) for k in ("stairs", "lifts") for s in (brief.circulation or {}).get(k) or []}
    for s in brief.spaces:
        if s.program != "room":
            out.append(Problem("program", f"{s.name}: with groups, corridors, stairs and lifts come from the circulation section, not from spaces"))
        if s.name in known:
            out.append(Problem("name", f"{s.name} is the name of a space and of a stair or lift"))
    return out


@dataclass
class Building:
    brief: Brief                    # expanded: rooms, corridors, street, stairs, lifts
    groups: dict
    layout: Layout
    pieces: list[tuple[str, int, int, int, int, int, int]]      # name, x0, y0, x1, y1, z0, z1
    overhang: list[dict]
    outside: float
    wings: list[dict]
    H: float
    n: int
    grounds: dict


def build(brief: Brief, seed: int = 0, steps: int = STEPS) -> Building:
    grounds = storey_grounds(brief) if brief.void else {}
    n = len(grounds)
    problems = validate(brief, n)
    full, groups, bad = _gr.expand(brief)
    if problems or bad:
        raise VolumeInvalid(problems + bad)
    wrong = [p for p in _aff.validate(full) if p.severity == "error"]
    if wrong:
        raise VolumeInvalid(wrong)
    H = float(brief.level_height or max(s.h for s in full.spaces))
    z = int(round(H * 1000))
    spec = door_spec(brief)
    door = spec["room"]["w"] + 2 * spec["jamb"]
    sw = float(((brief.circulation or {}).get("corridor") or {}).get("w") or STREET)
    affs = _aff.expand(full)
    light = {a.a for a in affs if a.kind in ("exterior", "facade") and a.strength in ("must", "should")}
    pairs = [tuple(p) for p in full.contacts]
    room = {s.name: Room(s.name, _gr.area_of(s), float(s.wishes.get("min_width", _gr.default_min_width(_gr.area_of(s)))), s.name in light,
                         s.wishes.get("via")) for s in full.spaces}
    tops = [p for p, g in groups.items() if g.parent is None]
    areas = {p: sum(room[r].area for r in groups[p].rooms) for p in tops}
    lv = _levels(groups, n, areas, seed)
    whole = shapely.union_all(list(grounds.values())).bounds
    deep = whole[3] - whole[1] - sw

    def items(path: str, together: bool) -> list[Item]:
        """The items of one group: every group inside it is one, every other cluster is one; or all of it is one."""
        out, own = [], [r for r in groups[path].rooms if _gr.group_of(full.space(r)) == path]
        for c in (q for q, g in groups.items() if g.parent == path):
            sub = items(c, True)
            out += sub
        out += [Item([c]) for c in clusters([room[r] for r in own], full.door_pairs)]
        return [Item([c for it in out for c in it.clusters])] if together else out

    specs: list[tuple[int, WingSpec]] = []
    for k in range(n):
        small = [p for p in tops if lv[p] == k and groups[p].circulation == "shared"]
        lone = [s.name for s in full.spaces if not _gr.group_of(s) and int(s.wishes.get("level", 0)) == k]
        if len(small) == 1 and not lone:            # nobody to share with: the corridor is its own
            groups[small[0]].circulation = "own"
            small = []
        for p in tops:
            g = groups[p]
            if lv[p] == k and g.circulation == "own":
                specs.append((k, WingSpec(p, p, items(p, False), g.corridor, set(g.front), g.hub, g.hub_distance, pairs, (p,), deep, door)))
        if small or lone:
            its = [items(p, True)[0] for p in small] + [Item([c]) for c in clusters([room[r] for r in lone], full.door_pairs)]
            specs.append((k, WingSpec(f"shared_{k}", None, its, max([2.4] + [groups[p].corridor for p in small]), set(), None, None, pairs, tuple(small), deep, door)))

    made: dict[tuple, Wing] = {}

    def wings(limit: float) -> list[list[Wing]]:
        out: list[list[Wing]] = [[] for _ in range(n)]
        for k, sp in specs:
            sp = replace(sp, max_length=min(limit, sp.max_length))
            key = (sp.name, round(sp.max_length, 2))
            if key not in made:
                both = wing(sp, seed, steps)
                if not both:
                    raise VolumeInvalid([Problem("group_fit", f"group {sp.name} does not fit a wing {sp.max_length:.0f} m long")])
                made[key] = replace(both[0], others=tuple(w for w in both[1:] if w.cost < both[0].cost + 25.0))
            out[k].append(made[key])
        return out

    cores = _cores(brief, n)
    mm = lambda x: int(round(x * 1000))  # noqa: E731
    core = (sum(mm(c[2]) for c in cores), max((mm(c[3]) for c in cores), default=0))
    reach = mm(max(door, min((s.corridor for _, s in specs), default=2.4)))
    found = assemble(wings(deep), core, mm(sw), reach, grounds, groups, seed)
    if found[4] > 1.0:                  # too deep with a wing on both sides of the street: no wing longer than half the ground
        again = assemble(wings(deep / 2), core, mm(sw), reach, grounds, groups, seed)
        found = again if again[4] < found[4] else found
    _, placed, streets, (dx, dy), outside, outlines = found

    pieces: list[tuple[str, int, int, int, int, int, int]] = []
    spaces = [s if "level" in s.wishes or not _gr.top_of(s) else replace(s, wishes={**s.wishes, "level": lv[_gr.top_of(s)]}) for s in full.spaces]
    listed = []
    for k in range(n):
        lo, hi = streets[k]
        pieces.append((f"street_{k}", lo + dx, dy, hi + dx, mm(sw) + dy, k * z, (k + 1) * z))
        spaces.append(Space(f"street_{k}", w=round((hi - lo) / 1000, 3), l=sw, h=H, program="corridor", wishes={"street": True, "level": k, "generated": True}))
        for p in placed[k]:
            hall = f"{p.wing.name}_corridor"
            for nm, x0, y0, x1, y1 in p.wing.pieces:
                a, b = (y0 + mm(sw), y1 + mm(sw)) if p.north else (-y1, -y0)
                pieces.append((nm, x0 + p.x + dx, a + dy, x1 + p.x + dx, b + dy, k * z, (k + 1) * z))
            spaces.append(Space(hall, w=next(s.corridor for _, s in specs if s.name == p.wing.name), l=round(p.wing.l / 1000, 3), h=H, program="corridor",
                                wishes={"level": k, "generated": True, **({"group": p.wing.group} if p.wing.group else {})}))
            listed.append({"name": p.wing.name, "level": k, "kind": p.wing.kind, "width": round(p.wing.w / 1000, 2), "length": round(p.wing.l / 1000, 2),
                           "groups": list(p.wing.tops), "side": "north" if p.north else "south"})
    x = dx
    for nm, prog, w, l in cores:
        pieces.append((nm, x, mm(sw) + dy, x + mm(w), mm(sw) + dy + mm(l), 0, n * z))
        spaces.append(Space(nm, w=w, l=l, h=round(H * n, 3), program=prog, serves=(0, n - 1), wishes={"generated": True}))
        x += mm(w)
    rects: dict[str, list] = {}
    heights: dict[str, tuple[int, int]] = {}
    for nm, x0, y0, x1, y1, z0, z1 in pieces:
        rects.setdefault(nm, []).append(_rect(x0, y0, x1, y1))
        heights[nm] = (z0, z1)
    lay = {}
    for s in spaces:
        if s.name in rects:
            u = shapely.union_all(rects[s.name])
            lay[s.name] = Prism(u, *heights[s.name])
    over = []
    for k in range(1, n):
        up, down = outlines[k], outlines[k - 1]
        o = up.difference(down)
        over.append({"level": k, "area": round(o.area / 1e6, 1), "reach": round(_reach(up, down), 2)})
    out_brief = Brief(name=brief.name, spaces=spaces, contacts=full.contacts, door_pairs=full.door_pairs, levels=n, level_height=H, site=brief.site,
                      affinities=brief.affinities, void=brief.void, groups=brief.groups, expanded=True,
                      circulation={k: v for k, v in (brief.circulation or {}).items() if k == "doors"} or None)
    return Building(out_brief, groups, _layout.conform(lay), pieces, over, round(outside, 1), listed, H, n, grounds)


def evaluate(b: Building) -> dict:
    from .cells import precheck
    t = _layout.Table(b.layout, conformed=True)
    sc = _layout.scores(b.brief, t)
    pre = precheck(b.brief, t)
    pre.update(_gr.check(b.brief, b.groups, t))
    pre["inside_void"] = (b.outside < 0.1, "ok" if b.outside < 0.1 else f"{b.outside:g} m2 stand outside the void")
    wishes = _gr.wishes_between(b.brief, b.groups, t, int(round(b.H * 1000)))
    out = {"scores": sc, "checks": {k: {"passed": bool(p), "detail": d} for k, (p, d) in pre.items()}, "ok": all(p for p, _ in pre.values()),
           "group_wishes": wishes}
    if _aff.written(b.brief):
        out["affinity"] = _layout.affinity(b.brief, t)
    return out


def solve(brief: Brief, seed: int = 0, steps: int = STEPS) -> dict:
    """One building, with every reading of a volume. The keys are those of `volume.solve`; there are no bodies and no springs."""
    t0 = time.perf_counter()
    b = build(brief, seed, steps)
    t1 = time.perf_counter()
    ev = evaluate(b)
    mm2 = 1e6
    z = int(round(b.H * 1000))
    cells = []
    for nm, p in b.layout.items():
        s = b.brief.space(nm)
        d = p.to_dict()
        cells.append({"name": nm, "program": s.program, "level": p.z0 // z, "levels": [p.z0 // z, (p.z1 - 1) // z], "group": _gr.group_of(s),
                      "area": round(p.area / mm2, 2), "want": round(_gr.area_of(s), 2) if s.program == "room" else None,
                      "ring": [[x / 1000.0, y / 1000.0] for x, y in d["ring"]], "holes": [[[x / 1000.0, y / 1000.0] for x, y in r] for r in d["holes"]]})
    rooms = sum(p.area for n, p in b.layout.items() if b.brief.space(n).program == "room") / mm2
    halls = sum(p.area * (p.h // z) for n, p in b.layout.items() if b.brief.space(n).program != "room") / mm2
    ev["scores"]["circulation_share"] = round(halls / (rooms + halls), 6)
    grounds = [{"level": k, "ground": [list(q) for q in b.grounds[k].exterior.coords[:-1]], "has": round(b.grounds[k].area, 1),
                "asked": round(sum(p.area for p in b.layout.values() if p.z0 <= k * z < p.z1) / mm2, 1)} for k in range(b.n)]
    return {"kind": "wings", "seed": seed, "levels": b.n, "level_height": b.H, "fill": 1.0, "positions": {}, "bodies": [], "springs": [],
            "room_levels": {n: p.z0 // z for n, p in b.layout.items() if b.brief.space(n).program == "room"}, "storeys": grounds,
            "ground": grounds[0]["ground"], "cells": cells, "groups": [{"name": p, "parent": g.parent, "circulation": g.circulation, "rooms": len(g.rooms),
                                                                          "level": min(b.layout[r].z0 // z for r in g.rooms)} for p, g in b.groups.items()],
            "wings": b.wings, "overhang": b.overhang, **ev,
            "ms": {"relax": round(1000 * (t1 - t0)), "tessellate": 0, "measure": round(1000 * (time.perf_counter() - t1))}}
