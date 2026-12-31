"""M49 J: from units to walls (docs/M49.md).

`partition` says who stands where, in units of a metre or two. Here every straight wall becomes one number that may slide, so a space gets
the area it asks, not the nearest count of units. Which walls exist, what they stand between and in which order they come stays as it was:

- an outer wall may move inwards from the edge of the void, never beyond it;
- walls keep their order, so everything that touches goes on touching; a room keeps its width and circulation its clear width;
- two spaces that need each other (a door, a contact) keep a wall long enough for a door.

With the walls of one direction fixed, every area is a linear expression in the others, so the walls of x and of y are moved in turn, each
time by a linear programme. The walls of a stair, a lift or a tall space are the same number on every storey. The result is rounded to whole
centimetres, a shared wall once, so nothing can gape. Pure Python, no kernel.
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from shapely.geometry import Polygon

from .partition import AIR, Plan

STEP = 10               # mm, what a wall is rounded to
GAP = 900               # mm, the least between two walls when nothing asks for more
KEEP = 300              # mm of shared wall that is never given up
SHAFT = 15.0            # a m2 of stair or lift more than it needs: dear, but no reason to miss an area or a width
NEARLY = 0.05           # off its area by this share, a space is nearly right
MISSED = 0.095          # and by this, the check of areas (10 %) would refuse it
ROUNDS = 10
WAYS = (((0, 1), 2), ((1, 0), 2), ((0, 1), 0), ((1, 0), 0))


class Walls:
    """Every straight wall of a plan as a variable. `v[0]` are the walls that stand at an x, `v[1]` those at a y."""

    def __init__(self, p: Plan):
        self.p = p
        self.short = [0, 0]                         # widths still missing by more than 2 cm after the last move of each direction
        self.frame = None                           # `frame.Frame`, when the plan is stretched over its site: lengths then differ from place to place
        self.shaft: dict[int, tuple[float, float]] = {}     # the least size of a stair or lift in x and y, in mm
        self.want = list(p.want)                    # m2 as drawn here; `slide` changes it when the site stretches the plan
        lat = p.lat
        self.v: list[list[float]] = [[], []]
        self.fixed: list[dict[int, tuple[float, float]]] = [{}, {}]
        root: list[dict] = [{}, {}]                 # unit edge -> its first edge
        outside = lambda c: p.locked[c] and p.own[c] == AIR  # noqa: E731
        edges: list[dict] = [{}, {}]                # (storey, line, place) -> (unit before, unit after)
        for k in range(lat.n):
            for j in range(-1, lat.ny + 1):
                for i in range(-1, lat.nx + 1):
                    c = p.at(k, j, i)
                    for ax, d, line, place in ((0, 1, i + 1, j), (1, p.X, j + 1, i)):
                        if (ax == 0 and i == lat.nx) or (ax == 1 and j == lat.ny):
                            continue
                        q = c + d
                        if p.own[c] != p.own[q]:
                            edges[ax][(k, line, place)] = (c, q)

        def find(ax: int, e):
            r = root[ax]
            r.setdefault(e, e)
            while r[e] != e:
                r[e] = r[r[e]]
                e = r[e]
            return e

        def tie(ax: int, a, b) -> None:
            root[ax][find(ax, a)] = find(ax, b)
        for ax in (0, 1):
            for (k, line, place), (c, q) in edges[ax].items():
                find(ax, (k, line, place))
                if (k, line, place + 1) in edges[ax]:
                    tie(ax, (k, line, place), (k, line, place + 1))
                for c1 in (c, q):
                    a = p.own[c1]
                    if a and p.tall[a] > 1:
                        for m in range(p.level[a], p.level[a] + p.tall[a]):
                            if (m, line, place) in edges[ax]:
                                tie(ax, (k, line, place), (m, line, place))
        self.of: list[dict] = [{}, {}]
        for ax, at in ((0, lat.xs), (1, lat.ys)):
            number: dict = {}
            for e, (c, q) in edges[ax].items():
                r = find(ax, e)
                if r not in number:
                    number[r] = len(self.v[ax])
                    self.v[ax].append(float(at[e[1]]))
                w = self.of[ax][e] = number[r]
                lo, hi = self.fixed[ax].get(w, (-np.inf, np.inf))
                step = 1 if ax == 0 else p.X            # through the air to where the void ends: no farther than that
                m = e[1]
                while p.own[c] == AIR and not outside(c):
                    c, m = c - step, m - 1
                if p.own[c] == AIR:
                    lo = max(lo, at[m])
                m = e[1]
                while p.own[q] == AIR and not outside(q):
                    q, m = q + step, m + 1
                if p.own[q] == AIR:
                    hi = min(hi, at[m])
                self.fixed[ax][w] = (lo, hi)
        self.bounds = [dict(q) for q in self.fixed]         # the same, for where the walls stand now
        self.rings = {a: self._rings(a) for a in range(1, p.N) if p.cells[a]}

    def _rings(self, a: int) -> list[list[tuple[int, int]]]:
        """The outline of a as pairs (wall at x, wall at y), one per corner; the space is on the left. Holes run the other way."""
        p = self.p
        k = p.level[a]
        mine = {p.where(c)[1:] for c in p.cells[a] if c // p.A == k + 1}
        nxt: dict[tuple[int, int], list[tuple[int, int]]] = {}
        for j, i in mine:
            for inside, u, w in (((j - 1, i), (i, j), (i + 1, j)), ((j, i + 1), (i + 1, j), (i + 1, j + 1)),
                                 ((j + 1, i), (i + 1, j + 1), (i, j + 1)), ((j, i - 1), (i, j + 1), (i, j))):
                if inside not in mine:
                    nxt.setdefault(u, []).append(w)
        wall = lambda u, w: (0, self.of[0][(k, u[0], min(u[1], w[1]))]) if u[0] == w[0] else (1, self.of[1][(k, u[1], min(u[0], w[0]))])  # noqa: E731
        rings = []
        while nxt:
            start = min(nxt)
            u, ring, came = start, [], None
            while True:
                outs = nxt[u]
                if len(outs) > 1 and came:          # two corners of the space meet here: turn right, so a hole stays a hole
                    right = (came[1], -came[0])
                    outs.sort(key=lambda w: (w[0] - u[0], w[1] - u[1]) != right)
                w = outs.pop(0)
                if not outs:
                    del nxt[u]
                ring.append(wall(u, w))
                came = (w[0] - u[0], w[1] - u[1])
                u = w
                if u == start:
                    break
            walls = [e for m, e in enumerate(ring) if e != ring[m - 1]]
            rings.append([(walls[m - 1][1], e[1]) if e[0] else (e[1], walls[m - 1][1]) for m, e in enumerate(walls)])
        return rings

    def polygon(self, a: int) -> Polygon:
        x, y = self.v
        rs = [[(int(round(x[i])), int(round(y[j]))) for i, j in r] for r in self.rings[a]]
        rs.sort(key=lambda r: -abs(Polygon(r).area))
        return Polygon(rs[0], rs[1:] or None)

    # --- one direction
    def _spans(self, ax: int) -> list[list[tuple[float, float, int, int, int]]]:
        """Per storey, every unit edge of direction `ax` as it stands now: (from, to, wall, owner before, owner after)."""
        p, other = self.p, 1 - ax
        lines = (p.lat.ys, p.lat.xs)[ax]
        out: list[list] = [[] for _ in range(p.lat.n)]
        ends: dict[tuple[int, int], list[int]] = {}
        for (k, line, place), w in self.of[ax].items():
            ends.setdefault((k, w), []).append(place)
        for (k, w), places in ends.items():
            places.sort()
            line = next(e[1] for e in self._edges_of(ax, w) if e[0] == k)
            for q in places:
                def end(place_line: int) -> float:
                    """Where the crossing wall stands at this end of the edge, when there is one."""
                    for side in (line - 1, line):
                        e = (k, place_line, side)
                        if e in self.of[other]:
                            return self.v[other][self.of[other][e]]
                    return float("nan")
                lo, hi = end(q), end(q + 1)
                c = p.at(k, q, line - 1) if ax == 0 else p.at(k, line - 1, q)
                d = 1 if ax == 0 else p.X
                out[k].append([lo, hi, w, p.own[c], p.own[c + d], q, line])
        for rows in out:                            # edges without a crossing wall at an end run on into the next one
            rows.sort(key=lambda r: (r[6], r[5]))
            merged: list[list] = []
            for r in rows:
                m = merged[-1] if merged else None
                if m and m[2] == r[2] and m[6] == r[6] and m[7] == r[5] and np.isnan(m[1]) and np.isnan(r[0]) and m[3:5] == r[3:5]:
                    m[1], m[7] = r[1], r[5] + 1
                else:
                    merged.append([*r, r[5] + 1])
            for m in merged:
                m[0] = float(lines[m[5]]) if np.isnan(m[0]) else m[0]
                m[1] = float(lines[m[7]]) if np.isnan(m[1]) else m[1]
            rows[:] = merged
        return out

    def _bound(self, ax: int, spans: list) -> None:
        """How far a wall with air beside it may go before the void ends, over the stretch it covers now. Which stretch that is changes when the walls
        across it move, so a space cannot step round an inner corner of the void."""
        lat = self.p.lat
        lines, across = (lat.xs, lat.ys) if ax == 0 else (lat.ys, lat.xs)
        n = len(lines) - 1
        self.bounds[ax] = dict(self.fixed[ax])
        for k, rs in enumerate(spans):
            inside = lat.ground[k]
            for a, b, w, before, after, *_ in rs:
                if before != AIR and after != AIR:
                    continue
                v = self.v[ax][w]
                lo, hi = self.bounds[ax][w]
                for r in range(len(across) - 1):
                    if min(b, across[r + 1]) - max(a, across[r]) <= 1:
                        continue
                    there = lambda q: inside[r * lat.nx + q] if ax == 0 else inside[q * lat.nx + r]  # noqa: E731, B023
                    if after == AIR:
                        q = next((q for q in range(n) if lines[q] >= v - 1 and not there(q)), n)
                        hi = min(hi, max(v, lines[q]))
                    if before == AIR:
                        q = next((q for q in range(n - 1, -1, -1) if lines[q + 1] <= v + 1 and not there(q)), -1)
                        lo = max(lo, min(v, lines[q + 1]))
                self.bounds[ax][w] = (lo, hi)

    def _edges_of(self, ax: int, w: int) -> list:
        if not hasattr(self, "_index"):
            self._index = [{}, {}]
            for a in (0, 1):
                for e, q in self.of[a].items():
                    self._index[a].setdefault(q, []).append(e)
        return self._index[ax][w]

    def move(self, ax: int, clear: float, door: float, need: list[tuple[int, int]], width: list[float], first: bool) -> bool:
        """One linear programme: the walls of one direction, the others held. `first`: widths before areas; afterwards a width once reached is
        kept and the areas count. False when it finds nothing."""
        p = self.p
        v, o = self.v[ax], self.v[1 - ax]
        n = len(v)
        rows, cols, vals, rhs = [], [], [], []
        soft: list[float] = []

        def least(hi: int, lo: int, gap: float, firm: float) -> None:
            """v[hi] - v[lo] >= gap; what is missing now may stay missing, at a price per millimetre, but never below `firm`."""
            r = len(rhs)
            rows.extend((r, r))
            cols.extend((hi, lo))
            vals.extend((-1.0, 1.0))
            rhs.append(-firm)
            if gap > firm:
                r += 1
                rows.extend((r, r, r))
                cols.extend((hi, lo, -1 - len(soft)))
                vals.extend((-1.0, 1.0, -1.0))
                rhs.append(-gap)
                soft.append(1.5 if first else 0.4)
        def there(length: float, a: float, b: float, c: float, d: float) -> float:
            """What a length has to be here so that it is `length` on the site: between walls that stand at a and b, over the stretch c to d of the
            other direction."""
            if not self.frame:
                return length
            box = (a, c, b, d) if ax == 0 else (c, a, d, b)
            return length / self.frame.shrink(ax, *(q / 1000 for q in box))
        spans = self._spans(ax)
        self._bound(ax, spans)
        done: dict[tuple[int, int], float] = {}
        room: dict[int, float] = {}
        widest: dict[int, tuple[float, tuple[int, int]]] = {}      # every room needs its width somewhere, not everywhere
        for rs in spans:
            rs.sort(key=lambda r: v[r[2]])
            for m, r in enumerate(rs):
                left = [(r[0], r[1])]               # what of r still looks to the right
                for q in rs[m + 1:]:
                    if q[2] == r[2] or v[q[2]] <= v[r[2]]:
                        continue
                    if r[4] == q[3] and -GAP < min(r[1], q[1]) - max(r[0], q[0]) <= 1:      # round a corner of one space: they keep apart too
                        now = v[q[2]] - v[r[2]]
                        at = sorted((r[0], r[1], q[0], q[1]))[1:3]
                        done[q[2], r[2]] = max(done.get((q[2], r[2]), 0.0), min(now, there(clear, v[r[2]], v[q[2]], *at) if 0 < r[4] < p.first_shaft else GAP))
                    hit = [(max(a, q[0]), min(b, q[1])) for a, b in left if min(b, q[1]) - max(a, q[0]) > 1]
                    if not hit:
                        continue
                    a = r[4]
                    now = v[q[2]] - v[r[2]]
                    least_of = lambda length: there(length, v[r[2]], v[q[2]], min(h[0] for h in hit), max(h[1] for h in hit))  # noqa: E731
                    want = least_of(clear) if 0 < a < p.first_shaft else float(GAP) if a == AIR else min(width[a], max(now, GAP))
                    if p.first_shaft <= a < p.first_room:
                        want = self.shaft.get(a, (now, now))[ax]
                    key = (q[2], r[2])
                    long = max(b - a0 for a0, b in hit)
                    if a >= p.first_room and min(now, long) > widest.get(a, (0.0, key))[0]:
                        widest[a] = (min(now, long), key)
                        room[a] = least_of(width[a])
                    done[key] = max(done.get(key, 0.0), want)
                    left = [piece for a0, b0 in left for piece in ((a0, max(a0, min(b0, q[0]))), (min(b0, max(a0, q[1])), b0)) if piece[1] - piece[0] > 1]
                    if not left:
                        break
        for a, (_, key) in widest.items():
            done[key] = max(done[key], room[a])
        for (hi, lo), want in done.items():
            least(hi, lo, want, min(want, v[hi] - v[lo], GAP if first else np.inf))
        def ends(k: int, r: list) -> tuple[int | None, int | None]:
            """The walls of this direction at both ends of a wall that crosses it."""
            at = lambda place: next((self.of[ax][e] for e in ((k, place, r[6] - 1), (k, place, r[6])) if e in self.of[ax]), None)  # noqa: E731
            return at(r[5]), at(r[7])
        best: dict[frozenset, tuple[float, int, int, float]] = {}
        for k, rs in enumerate(self._spans(1 - ax)):
            for r in rs:
                lo, hi = ends(k, r)
                if lo is None or hi is None or lo == hi:
                    continue
                now = v[hi] - v[lo]
                least(hi, lo, min(now, GAP), min(now, KEEP))        # what two spaces share may shrink; it never vanishes or turns round
                pair = frozenset((r[3], r[4]))
                if now > best.get(pair, (0.0,))[0]:
                    best[pair] = (now, hi, lo, o[r[2]])
        for a, b in need:                           # and for a door the longest wall two spaces share stays, or becomes, wide enough
            if frozenset((a, b)) in best:
                now, hi, lo, at = best[frozenset((a, b))]
                wide = there(door, v[lo], v[hi], at, at)
                least(hi, lo, wide, min(wide, now))
        ns = len(soft)
        spaces = [a for a in range(p.first_room, p.N) if p.cells[a]]
        nv = n + ns + 2 * len(spaces)              # per space: how far off its area is, and by how much that is more than NEARLY
        for m, a in enumerate(spaces):
            coef: dict[int, float] = {}
            for ring in self.rings[a]:
                for q, corner in enumerate(ring):
                    c2 = ring[(q + 1) % len(ring)]
                    if corner[ax] == c2[ax]:        # an edge along this wall: x·dy for the walls at an x, -y·dx for those at a y
                        d = o[c2[1 - ax]] - o[corner[1 - ax]]
                        coef[corner[ax]] = coef.get(corner[ax], 0.0) + (d if ax == 0 else -d)
            want = self.want[a] * 1e6
            for sign in (1.0, -1.0):
                r = len(rhs)
                for w, d in coef.items():
                    rows.append(r)
                    cols.append(w)
                    vals.append(sign * d / want)
                rows.append(r)
                cols.append(n + ns + m)
                vals.append(-1.0)
                rhs.append(sign)
            rows.extend((len(rhs), len(rhs)))
            cols.extend((n + ns + m, n + ns + len(spaces) + m))
            vals.extend((1.0, -1.0))
            rhs.append(NEARLY)
        cols = [n + (-1 - c) if c < 0 else c for c in cols]
        # circulation and shafts pay for their floor, so none is wider than it has to be; and a wall that need not move stays
        cost = np.zeros(nv + 2 * n)
        cost[n:n + ns] = soft
        cost[n + ns:nv] = 100.0 if first else 400.0
        cost[n + ns + len(spaces):nv] *= 6.0       # one space far off is worse than several a little
        for a in range(1, p.first_room):
            price = 0.15 if a < p.first_shaft else SHAFT
            for ring in self.rings.get(a, []):
                for q, corner in enumerate(ring):
                    c2 = ring[(q + 1) % len(ring)]
                    if corner[ax] == c2[ax]:
                        d = o[c2[1 - ax]] - o[corner[1 - ax]]
                        cost[corner[ax]] += price * (d if ax == 0 else -d) / 1e6
        cost[nv:] = 1e-5
        eq = coo_matrix((np.concatenate([np.ones(n), -np.ones(n), np.ones(n)]), (np.tile(np.arange(n), 3), np.concatenate([np.arange(n), nv + np.arange(n), nv + n + np.arange(n)]))),
                        shape=(n, nv + 2 * n))
        bounds = [self.bounds[ax][w] for w in range(n)] + [(0, None)] * (nv - n + 2 * n)
        res = linprog(cost, A_ub=coo_matrix((vals, (rows, cols)), shape=(len(rhs), nv + 2 * n)).tocsr(), b_ub=np.array(rhs), A_eq=eq.tocsr(), b_eq=np.array(v), bounds=bounds, method="highs")
        if res.x is None:
            return False
        self.v[ax] = [float(q) for q in res.x[:n]]
        self.short[ax] = int((res.x[n:n + ns] > 20).sum())
        return True

    def size(self, a: int) -> float:
        return self.polygon(a).area / 1e6

    def off(self) -> float:
        """The mean difference from the area asked, as a share."""
        p = self.p
        rs = [a for a in range(p.first_room, p.N) if p.cells[a]]
        return sum(abs(self.size(a) - self.want[a]) / self.want[a] for a in rs) / max(1, len(rs))

    def settle(self) -> None:
        """Whole centimetres; an edge of the void stays where the void has it."""
        for ax in (0, 1):
            for w, q in enumerate(self.v[ax]):
                lo, hi = self.bounds[ax][w]
                self.v[ax][w] = float(min(hi, max(lo, round(q / STEP) * STEP)))


def slide(p: Plan, clear: float, door: float, need: list[tuple[int, int]], width: list[float], frame=None, shafts: dict[int, tuple[float, float]] | None = None) -> Walls:
    """The walls of a plan, moved until the areas are right. Lengths in millimetres. `frame`: the plan is drawn on the board of this frame, and
    the areas have to be right on the site. `shafts`: the sides of every stair and lift, which stands on whole units but needs no more than these.

    The walls of x and y take turns, so where it ends depends on where it begins. When a space misses its area or a width stays short, it is begun in
    another way, and the best is kept."""
    best = None
    for order, eager in WAYS:
        w = _slide(p, clear, door, need, width, frame, shafts, order, eager)
        bad = sum(abs(w.size(a) - w.want[a]) > MISSED * w.want[a] for a in w.rings if a >= p.first_room) + sum(w.short)
        if best is None or (bad, w.off()) < best[:2]:
            best = (bad, w.off(), w)
        if not bad:
            break
    return best[2]


def _slide(p: Plan, clear: float, door: float, need: list, width: list[float], frame, shafts, order: tuple[int, int], eager: int) -> Walls:
    """`order`: which walls go first. `eager`: rounds in which widths come before areas."""
    w = Walls(p)
    w.frame = frame
    lying = {a: (lambda b: b[2] - b[0] >= b[3] - b[1])(w.polygon(a).bounds) for a in shafts or {}}

    def size_shafts() -> None:
        for a, sides in (shafts or {}).items():
            x0, y0, x1, y1 = w.polygon(a).bounds
            short, long = sorted(sides)
            sx, sy = (long, short) if lying[a] else (short, long)
            w.shaft[a] = tuple(1000 * v + 10 for v in frame.holding(((x0 + x1) / 2000, (y0 + y1) / 2000), sx / 1000, sy / 1000)) if frame else (sx, sy)
    size_shafts()
    for a in shafts or {} if frame else ():     # a stair does not step over a line where walls bend
        for ax, lines in ((0, frame.xs), (1, frame.ys)):
            mine = {corner[ax] for ring in w.rings[a] for corner in ring}
            lo, hi = (f(w.v[ax][q] for q in mine) for f in (min, max))
            if not any(lo + 1 < 1000 * v < hi - 1 for v in lines):
                low, high = max(1000 * v for v in lines if 1000 * v <= lo + 1), min(1000 * v for v in lines if 1000 * v >= hi - 1)
                for q in mine:
                    w.fixed[ax][q] = (max(w.fixed[ax][q][0], low), min(w.fixed[ax][q][1], high))
    sound = lambda: all(w.polygon(a).is_valid for a in w.rings)  # noqa: E731
    last = w.off()
    for i in range(ROUNDS):
        first = i < eager
        if frame:
            size_shafts()                   # what a stair needs depends on where it stands
            for a in range(p.first_room, p.N):
                if p.cells[a]:
                    q = w.polygon(a)
                    w.want[a] = p.want[a] * q.area / frame.area(q)
        held = [list(q) for q in w.v]
        if not all(w.move(ax, clear, door, need, width, first) for ax in order) or not sound():
            w.v = held                      # never expected; the plan before this round is a plan
            break
        now = w.off()
        if not first and abs(last - now) < 1e-4:
            break
        last = now
    w.settle()
    return w
