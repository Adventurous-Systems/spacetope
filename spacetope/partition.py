"""M49 J: units shared out among spaces and circulation (docs/M49.md).

Every storey of the void is cut into small units. Each unit belongs to a space, to the circulation of its storey, to a stair or lift, or to
nobody: then nothing is built there. No arrangement is written down anywhere: there is no wing, no street, no corridor type. What the
brief asks is a list of terms, each with a price while it is not met, and the search moves units between neighbours until the bill is low:

- a space has its area, few corners, and is not thinner than it asks;
- a space is reached: it touches circulation, or the space it is entered from;
- circulation is one body per storey, touches every stair and lift, and costs what it takes up, so it is no longer than it has to be;
- contacts, affinities, and every **whole** set in one body, over as many storeys as it likes. A loose set has no price.

The search is simulated annealing with four moves: one unit changes hands, a straight run of wall steps over by one unit, two spaces change
places, a space goes to empty ground. Some of the last two are aimed: a space of a split set is brought beside the rest of it. A space and the circulation of a storey are never in two pieces, at any moment. It starts from the floating bodies of
`volume.relax`. The geometry of the walls comes afterwards, in `slide`. Pure Python, no kernel.
"""
from __future__ import annotations

import bisect
import heapq
import math
import random
from dataclasses import dataclass, field, replace

import networkx as nx
import shapely
from shapely.geometry import LineString, box as _rect

from . import affinity as _aff
from . import sets as _sets
from .brief import Brief
from .circulation import Problem
from .storeys import VolumeInvalid

UNIT = (1.4, 2.4)           # m, the side of a unit, at least and at most
UNITS_MAX = 1500            # over all storeys; a larger void gets larger units
STAIR = (2.4, 4.8)          # m, when a building of several storeys names no stair
HOME = 0.1                  # a unit that is no longer with the space it began with, when the search begins from a plan
BEND = 0.05                 # per degree by which a wall turns where the site folds it: better a wall that ends there
SOUR = 12.0                 # a corner of a room of 60 degrees; it is free from ACUTE on, and dearer when it is sharper
ACUTE = 67.0
WARM = 4.0                  # where a second search on smaller units begins, see `finer`
REPAIRS = 9                 # short searches after the long one, while something important is not met
RESHAPE = 3                 # and how many of them when only the form of circulation is not as asked
SPARSE = (1.0, 0.6, 0.3)    # of their area: how large the spaces are when the first circulation is led through them
AIR = 0                     # nobody's: outside the void, or not built

AREA = 1.0                  # prices. AREA is for a space 10 % off, and grows with the square
CORNER = 0.35
WALL = 0.12
THIN = 1.6
NARROW = 25.0               # a space that nowhere has the width it asks: no wall can put that right
PINCH = 5.0                 # a space that touches itself at a corner
HALL = 0.55                 # per unit of circulation
FAT = 1.2                   # four units of circulation in a square: a way is one unit wide, and a hall has to be worth it
OVER = 0.10                 # per unit that hangs over
FORM = 26.0                 # per bend, fork or loop by which circulation differs from the form that is asked
REACH = 26.0
MUST = 26.0
SHOULD = 4.0
WHOLE = {"must": 26.0, "should": 14.0}


@dataclass
class Lattice:
    """The units: whole-millimetre lines in x and y, the same on every storey."""
    xs: list[int]
    ys: list[int]
    n: int
    ground: list[list[bool]]        # per storey, per unit (row by row): is it inside the void
    area: list[float] | None = None     # m2 per unit where that is not what the lines say: a plan stretched over its site
    frame: object = None                # the `frame.Frame` that stretches it

    @property
    def nx(self) -> int:
        return len(self.xs) - 1

    @property
    def ny(self) -> int:
        return len(self.ys) - 1


def lattice(grounds: dict, unit: float, also: tuple = ((), ())) -> Lattice:
    """Lines at the straight edges of the void and evenly between them. A unit counts only when it is wholly inside, so along an oblique edge
    the building stands a little back. `also`: more lines in x and in y, in metres."""
    def lines(axis: int) -> list[int]:
        at = {round(1000 * float(v)) for v in also[axis]}
        for g in grounds.values():
            cs = [(round(x * 1000), round(y * 1000)) for x, y in g.exterior.coords]
            at |= {a[axis] for a, b in zip(cs, cs[1:]) if a[axis] == b[axis]}
            at |= {min(c[axis] for c in cs), max(c[axis] for c in cs)}
        out: list[int] = []
        for v in sorted(at):
            if out and v - out[-1] < 700:       # two edges closer than any unit: the inner one gives way
                continue
            if out:
                n = max(1, round((v - out[-1]) / 1000 / unit))
                a = out[-1]
                out += [a + round((v - a) * i / n) for i in range(1, n)]
            out.append(v)
        return out
    xs, ys = lines(0), lines(1)
    ground = []
    for k in range(len(grounds)):
        g = shapely.affinity.scale(grounds[k], 1000, 1000, origin=(0, 0)).buffer(1)
        cells = [_rect(xs[i], ys[j], xs[i + 1], ys[j + 1]) for j in range(len(ys) - 1) for i in range(len(xs) - 1)]
        shapely.prepare(g)
        ground.append([bool(v) for v in shapely.contains(g, cells)])
    return Lattice(xs, ys, len(grounds), ground)


def unit_side(widths: list[float], ground: float) -> float:
    """About the width of the narrower spaces, so that one row of units is a room or a corridor, and no more units than the search can handle."""
    narrow = sorted(widths)[len(widths) // 5] if widths else UNIT[0]
    return max(math.sqrt(ground / UNITS_MAX), min(UNIT[1], max(UNIT[0], narrow)))


@dataclass
class Asked:
    """One space as the search sees it."""
    name: str
    area: float
    width: float
    storeys: int = 1
    level: int = 0
    pinned: bool = False                # its storey is not for the search to change
    via: str | None = None
    reach: bool = True
    at: tuple[float, float] = (0.0, 0.0)


@dataclass
class Term:
    price: float
    a: int
    bs: tuple[int, ...]
    how: str                            # side: a shared wall | over: one stands on the other | face: either | none: no face at all | dir: air on one side
    share: float = 0.0                  # over: of the smaller one
    dirs: tuple[int, ...] = ()
    owed: float = 0.0


@dataclass
class Whole:
    price: float
    ids: tuple[int, ...]
    owed: float = 0.0


class Plan:
    """Who has which unit, and what that costs. Every change goes through `put`, which keeps the bill."""

    def __init__(self, lat: Lattice, rooms: list[Asked], shafts: list[str]):
        self.lat, self.rooms, self.shafts = lat, rooms, shafts
        self.X, self.Y = lat.nx + 2, lat.ny + 2
        self.A = self.X * self.Y
        self.names = ["air"] + [f"circulation_{k}" for k in range(lat.n)] + list(shafts) + [r.name for r in rooms]
        self.N = len(self.names)
        self.ids = {n: i for i, n in enumerate(self.names)}
        self.first_shaft = 1 + lat.n
        self.first_room = self.first_shaft + len(shafts)
        size = self.A * (lat.n + 2)
        self.own = [AIR] * size
        self.locked = [True] * size
        self.ua = [0.0] * size
        self.free: list[int] = []
        for k in range(lat.n):
            for j in range(lat.ny):
                for i in range(lat.nx):
                    if lat.ground[k][j * lat.nx + i]:
                        c = self.at(k, j, i)
                        self.locked[c] = False
                        self.ua[c] = (lat.xs[i + 1] - lat.xs[i]) * (lat.ys[j + 1] - lat.ys[j]) / 1e6
                        self.free.append(c)
        if lat.area:                            # the units are not as large as they are drawn
            for c in self.free:
                self.ua[c] = lat.area[self.where(c)[1] * lat.nx + self.where(c)[2]]
        self.mean = sum(self.ua[c] for c in self.free) / max(1, len(self.free))
        self.cells: list[set[int]] = [set() for _ in range(self.N)]
        self.area = [0.0] * self.N
        self.side = [0] * (self.N * self.N)         # shared unit walls
        self.over = [0] * (self.N * self.N)         # units standing on each other
        self.air = [0] * (self.N * 4)               # unit walls to the air, by side: +x, -x, +y, -y
        self.D = (1, -1, self.X, -self.X)
        self.level = [0] * self.N
        self.tall = [1] * self.N
        self.want = [0.0] * self.N
        self.wide = [False] * self.N
        self.squares = [0] * self.N                 # two by two units of one space: there it has its width
        for r in rooms:
            i = self.ids[r.name]
            self.level[i], self.tall[i], self.want[i] = r.level, r.storeys, r.area
            self.wide[i] = r.width * r.width > 1.3 * self.mean and r.area >= 3.5 * self.mean
        for k in range(lat.n):
            self.level[1 + k] = k
        for i in range(self.first_shaft, self.first_room):
            self.tall[i] = lat.n
        self.terms: list[Term] = []
        self.of_pair: dict[int, list[Term]] = {}
        self.wholes: list[Whole] = []
        self.whole_of: dict[int, list[Whole]] = {}
        self.sized: list[list[Term]] = [[] for _ in range(self.N)]          # terms that depend on how large a space is
        self.in_wholes: list[list[Whole]] = [[] for _ in range(self.N)]
        self.folds: dict[int, tuple] = self._folds() if lat.frame else {}
        self.form: str | None = None        # the shape asked of the circulation of every storey, see `form_off`
        self.form_owed = [0.0] * (1 + lat.n)
        self.kin: list[tuple[int, ...]] = [()] * self.N     # the spaces each one must touch: they need a storey in common
        self.care = [1.0] * self.N          # how much an area counts: more for a space whose walls did not come right, see `again`
        self.home: list[int] | None = None          # who had each unit when the search began, if that is worth something
        self.bill = sum(self._off(a) for a in range(self.N))        # nobody has anything yet

    def at(self, k: int, j: int, i: int) -> int:
        return (k + 1) * self.A + (j + 1) * self.X + i + 1

    def where(self, c: int) -> tuple[int, int, int]:
        k, r = divmod(c, self.A)
        j, i = divmod(r, self.X)
        return k - 1, j - 1, i - 1

    def lock(self, c: int) -> None:
        self.locked[c] = True

    # --- what is asked
    def ask(self, t: Term) -> None:
        self.terms.append(t)
        for b in t.bs:
            self.of_pair.setdefault(t.a * self.N + b, []).append(t)
            if b != t.a:
                self.of_pair.setdefault(b * self.N + t.a, []).append(t)
        if t.how == "over":
            for i in {t.a, *t.bs}:
                self.sized[i].append(t)
        t.owed = self._owed(t)
        self.bill += t.owed

    def ask_whole(self, w: Whole) -> None:
        self.wholes.append(w)
        for a in w.ids:
            self.in_wholes[a].append(w)
        for a in w.ids:
            for b in w.ids:
                if a != b:
                    self.whole_of.setdefault(a * self.N + b, []).append(w)
        w.owed = self._apart(w)
        self.bill += w.owed

    def _owed(self, t: Term) -> float:
        a, N = t.a, self.N
        if t.how == "side":
            return 0.0 if any(self.side[a * N + b] for b in t.bs) else t.price
        if t.how == "face":
            return 0.0 if any(self.side[a * N + b] or self.over[a * N + b] for b in t.bs) else t.price
        if t.how == "none":
            return t.price * min(1.0, 0.5 + 0.25 * sum(self.side[a * N + b] + self.over[a * N + b] for b in t.bs)) if any(
                self.side[a * N + b] or self.over[a * N + b] for b in t.bs) else 0.0
        if t.how == "dir":
            return 0.0 if any(self.air[4 * a + d] for d in t.dirs) else t.price
        best = max((self.over[a * N + b] / max(1, min(len(self.cells[a]) // self.tall[a], len(self.cells[b]) // self.tall[b])) for b in t.bs), default=0.0)
        return t.price * max(0.0, 1.0 - best / (t.share + 0.05))

    def _apart(self, w: Whole) -> float:
        """The price of a whole set in several bodies: so much for every body too many."""
        return w.price * max(0, len(self.bodies(w)) - 1)

    def bodies(self, w: Whole) -> list[list[int]]:
        ids = [i for i in w.ids if self.cells[i]]
        N, side, over = self.N, self.side, self.over
        left = set(ids)
        bodies = []
        while left:
            stack = [left.pop()]
            body = list(stack)
            while stack:
                a = stack.pop() * N
                near = [b for b in left if side[a + b] or over[a + b]]
                left.difference_update(near)
                stack += near
                body += near
            bodies.append(body)
        return bodies

    # --- shape
    def _corner(self, c: int) -> float:
        """How many corners meet between c, the unit to its right, the one behind it and the one behind that. A wall running through is none."""
        o, X = self.own, self.X
        p, q, r, s = o[c], o[c + 1], o[c + X], o[c + X + 1]
        if p == q:
            if r == s:
                return FAT / CORNER if p == r and 0 < p < self.first_shaft else 0
            return (p != r and r != 0) + (q != s and s != 0) + (p != 0 and (p == r or p == s))
        if p == r and q == s:
            return 0
        n = (p != 0 and p != r) + (q != 0 and q != s) + (r != 0 and r != p and r != s) + (s != 0 and s != q and s != r)
        if (p != 0 and p == r == s) or (q != 0 and q == s == r):
            n += 1
        if (p == s and p) or (q == r and q):
            n += PINCH / CORNER
        return n

    def _folds(self) -> dict[int, tuple]:
        """Where the stretched board is no longer square enough. Unit of a storey -> the price of a wall that runs on in x, in y, past its upper right
        corner, and of a sharp corner in each of the four units there: this one, the one to the right, the one behind, the one behind that."""
        lat, f = self.lat, self.lat.frame
        xs, ys = [v / 1000 for v in lat.xs], [v / 1000 for v in lat.ys]
        lines = [{round(1000 * float(v)): m for m, v in enumerate(q)} for q in (f.xs, f.ys)]
        some = [any(g[u] for g in lat.ground) for u in range(lat.nx * lat.ny)]
        out = {}
        for j in range(-1, lat.ny):
            for i in range(-1, lat.nx):
                x, y = xs[i + 1], ys[j + 1]
                run = [BEND * f.bend(ax, lines[ax].get(round(1000 * v), 0), w) if v in q else 0.0 for ax, v, w, q in ((0, x, y, xs), (1, y, x, ys))]
                run = [v if v > BEND else 0.0 for v in run]
                sour = []
                for b, a in ((j, i), (j, i + 1), (j + 1, i), (j + 1, i + 1)):
                    if 0 <= b < lat.ny and 0 <= a < lat.nx and some[b * lat.nx + a]:
                        t = f.lean((x, y), f.block_at((xs[a] + xs[a + 1]) / 2, (ys[b] + ys[b + 1]) / 2))
                        t = t if (b, a) in ((j, i), (j + 1, i + 1)) else 180 - t
                        sour.append(SOUR * min(2.0, max(0.0, (ACUTE - t) / (ACUTE - 60)) ** 3))
                    else:
                        sour.append(0.0)
                if any(run) or any(sour):
                    out[(j + 1) * self.X + i + 1] = (*run, *sour)
        return out

    def _fold(self, c: int) -> float:
        z = self.folds.get(c % self.A)
        if z is None:
            return 0.0
        o, X = self.own, self.X
        p, q, r, s = o[c], o[c + 1], o[c + X], o[c + X + 1]
        e = 0.0
        if p != r and q != s and (p == q or r == s):
            e += z[0]
        if p != q and r != s and (p == r or q == s):
            e += z[1]
        if p and p != q and p != r:
            e += z[2]
        if q and q != p and q != s:
            e += z[3]
        if r and r != p and r != s:
            e += z[4]
        if s and s != q and s != r:
            e += z[5]
        return e

    def _thin(self, c: int) -> bool:
        o = self.own
        a = o[c]
        return self.wide[a] and not ((o[c + 1] == a or o[c - 1] == a) and (o[c + self.X] == a or o[c - self.X] == a))

    def _off(self, a: int) -> float:
        want = self.want[a]
        if not want:
            return HALL * self.area[a] / self.mean if 0 < a < self.first_shaft else 0.0
        x = abs(self.area[a] / self.tall[a] - want) / want * 10
        return AREA * self.care[a] * (x * x if x < 3 else 6 * x - 9) + (NARROW if self.wide[a] and self.cells[a] and not self.squares[a] else 0.0)

    def _local(self, c: int) -> float:
        X = self.X
        e = CORNER * (self._corner(c) + self._corner(c - 1) + self._corner(c - X) + self._corner(c - X - 1))
        if self.folds:
            e += self._fold(c) + self._fold(c - 1) + self._fold(c - X) + self._fold(c - X - 1)
        t = self._thin
        e += THIN * (t(c) + t(c + 1) + t(c - 1) + t(c + X) + t(c - X))
        o, A = self.own, self.A
        if o[c] and c >= 2 * A and not o[c - A]:
            e += OVER
        if o[c + A] and not o[c]:
            e += OVER
        return e

    def put(self, c: int, b: int) -> None:
        """Unit c goes to b. The bill follows."""
        own, N, side, over = self.own, self.N, self.side, self.over
        a = own[c]
        if a == b:
            return
        bill = self.bill - self._local(c) - self._off(a) - self._off(b)
        moved: dict[int, int] = {}
        for d, off in enumerate(self.D):
            n = own[c + off]
            if n != a:
                side[a * N + n] -= 1
                side[n * N + a] -= 1
                moved[a * N + n] = moved.get(a * N + n, 0) - 1
                bill -= WALL
                if not n:
                    self.air[4 * a + d] -= 1
                elif not a:
                    self.air[4 * n + (d ^ 1)] -= 1
            if n != b:
                side[b * N + n] += 1
                side[n * N + b] += 1
                moved[b * N + n] = moved.get(b * N + n, 0) + 1
                bill += WALL
                if not n:
                    self.air[4 * b + d] += 1
                elif not b:
                    self.air[4 * n + (d ^ 1)] += 1
        for n in (own[c + self.A], own[c - self.A]):
            if n and n != a and a:
                over[a * N + n] -= 1
                over[n * N + a] -= 1
                moved[a * N + n] = moved.get(a * N + n, 0) - 1
            if n and n != b and b:
                over[b * N + n] += 1
                over[n * N + b] += 1
                moved[b * N + n] = moved.get(b * N + n, 0) + 1
        for q in (c, c - 1, c - self.X, c - self.X - 1):        # the squares c is part of
            if own[q] == own[q + 1] == own[q + self.X] == own[q + self.X + 1]:
                self.squares[a] -= 1
        own[c] = b
        for q in (c, c - 1, c - self.X, c - self.X - 1):
            if own[q] == own[q + 1] == own[q + self.X] == own[q + self.X + 1]:
                self.squares[b] += 1
        if self.home and self.home[c] >= self.first_room:
            bill += HOME * ((b != self.home[c]) - (a != self.home[c]))
        self.cells[a].discard(c)
        self.cells[b].add(c)
        self.area[a] -= self.ua[c]
        self.area[b] += self.ua[c]
        bill += self._local(c) + self._off(a) + self._off(b)
        if self.form:
            for h in (a, b):
                if 0 < h < self.first_shaft:
                    now = FORM * self.form_off(h)
                    bill += now - self.form_owed[h]
                    self.form_owed[h] = now
        for key in moved:
            for t in self.of_pair.get(key, ()):
                now = self._owed(t)
                bill += now - t.owed
                t.owed = now
        for t in self.sized[a] + self.sized[b]:
            now = self._owed(t)
            bill += now - t.owed
            t.owed = now
        seen = []
        if not self.cells[a]:                                   # a space that is lifted out, or put down on its own, changes its sets
            seen += self.in_wholes[a]
        if len(self.cells[b]) == 1:
            seen += [w for w in self.in_wholes[b] if w not in seen]
        for key, by in moved.items():
            have = side[key] + over[key]
            if key in self.whole_of and (have == 0 or have - by == 0):     # a face appeared or went
                seen += [w for w in self.whole_of[key] if w not in seen]
        for w in seen:
            now = self._apart(w)
            bill += now - w.owed
            w.owed = now
        self.bill = bill

    def ask_form(self, form: str | None) -> None:
        self.form = form
        for h in range(1, self.first_shaft):
            now = FORM * self.form_off(h) if form else 0.0
            self.bill += now - self.form_owed[h]
            self.form_owed[h] = now

    def form_off(self, h: int, form: str | None = None) -> float:
        """How many bends, forks and loops the circulation h is away from the form asked. A way is one unit wide, so units with their neighbours are its middle line."""
        own, X = self.own, self.X
        cs = self.cells[h]
        if not cs:
            return 0.0
        links = bends = forks = squares = most = 0
        for c in cs:
            r, l, u, d = own[c + 1] == h, own[c - 1] == h, own[c + X] == h, own[c - X] == h
            n = r + l + u + d
            links += n
            if n == 2:
                bends += not (r and l or u and d)
            elif n > 2:
                forks += 1
                most = max(most, n)
            squares += r and u and own[c + X + 1] == h
        loops = links // 2 - len(cs) + 1 - squares
        f = form or self.form
        if f == "ring":
            if loops > 0:                           # a way round one or two empty units goes round nothing
                air: dict[int, int] = {}
                for c in cs:
                    for d in self.D:
                        if own[c + d] == AIR:
                            air[c + d] = air.get(c + d, 0) + 1
                loops -= sum(v == 4 for v in air.values()) + sum(v == 3 and air.get(c + d) == 3 for c, v in air.items() for d in (1, X))
            return 0.3 * squares + (0.0 if loops > 0 else 2.0)
        e = loops + 0.5 * squares
        if f == "tree":
            return e + max(0, 2 - forks)
        if f == "T":
            return e + abs(forks - 1) + 0.5 * bends + (most > 3)
        if f == "cross":
            return e + abs(forks - 1) + 0.5 * bends + (most != 4)
        return e + forks + abs(bends - {"straight": 0, "L": 1, "U": 2}[f])

    def missing(self, form: bool = True) -> bool:
        """Is anything unmet that the plan should not go without? `form`: the form of circulation too."""
        return form and any(self.form_owed) or any(w.owed for w in self.wholes) or any(t.owed and t.price >= MUST for t in self.terms)

    def recount(self) -> float:
        """The bill from nothing, for the tests: `put` must never drift from it."""
        q = Plan(self.lat, self.rooms, self.shafts)
        q.level, q.tall = list(self.level), list(self.tall)
        for a in range(q.first_room, q.N):
            q.bill -= q._off(a)
            q.care[a] = self.care[a]
            q.bill += q._off(a)
        for c, a in enumerate(self.own):
            if a:
                q.put(c, a)
        for t in self.terms:
            q.ask(Term(t.price, t.a, t.bs, t.how, t.share, t.dirs))
        for w in self.wholes:
            q.ask_whole(Whole(w.price, w.ids))
        q.ask_form(self.form)
        moved = sum(h >= self.first_room and h != a for h, a in zip(self.home, self.own)) if self.home else 0
        return q.bill + HOME * moved

    # --- moving
    def parts(self, *to: tuple[int, int]) -> bool:
        """Would moving each space to its storey, [(space, storey), ...], leave more of those that must touch without a storey in common?"""
        new = dict(to)
        level, tall = self.level, self.tall
        was = now = 0
        for a, k in to:
            for b in self.kin[a]:
                m = new.get(b, level[b])
                was += not (level[a] < level[b] + tall[b] and level[b] < level[a] + tall[a])
                now += not (k < m + tall[b] and m < k + tall[a])
        return now > was

    def joined(self, a: int, without=()) -> bool:
        """Is `a` in one piece on its first storey when it gives up `without`?"""
        if self.tall[a] > 1:
            k = self.level[a] + 1
            cs = {c for c in self.cells[a] if c // self.A == k}
        else:
            cs = self.cells[a]
        n = len(cs) - sum(1 for c in without if c in cs)
        if n < 1:
            return False
        out = set(without)
        first = next(c for c in cs if c not in out)
        seen, stack = {first}, [first]
        own, D = self.own, self.D
        while stack:
            c = stack.pop()
            for d in D:
                q = c + d
                if own[q] == a and q not in seen and q not in out:
                    seen.add(q)
                    stack.append(q)
        return len(seen) == n

    def hand_over(self, run: list[int], b: int) -> list[tuple[int, int]] | None:
        """The changes that give the units of `run` (on one storey) to b: a tall space takes or gives the whole column. None when somebody
        would be left in two pieces, or a unit is not free."""
        own, A = self.own, self.A
        out: dict[int, int] = {}
        gives: dict[int, set[int]] = {}
        for c in run:
            r = c % A
            ks = range(self.level[b] + 1, self.level[b] + 1 + self.tall[b]) if b and self.tall[b] > 1 else (c // A,)
            for k in ks:
                q = k * A + r
                a = own[q]
                if self.locked[q]:
                    return None
                if a == b:
                    continue
                if a and self.tall[a] > 1:
                    for m in range(self.level[a] + 1, self.level[a] + 1 + self.tall[a]):
                        out.setdefault(m * A + r, AIR)
                    gives.setdefault(a, set()).add((self.level[a] + 1) * A + r)
                elif a:
                    gives.setdefault(a, set()).add(q)
                out[q] = b
        for a, cs in gives.items():
            if a < self.first_room and a >= self.first_shaft or not self.joined(a, cs):
                return None
        return list(out.items())

    def swap(self, a: int, b: int) -> None:
        ca, cb = list(self.cells[a]), list(self.cells[b])
        for c in ca:
            self.put(c, AIR)
        for c in cb:
            self.put(c, a)
        for c in ca:
            self.put(c, b)
        self.level[a], self.level[b] = self.level[b], self.level[a]

    def leap(self, a: int, c: int) -> list[tuple[int, int]] | None:
        """The changes that lift a off its ground and lay it out again on empty ground around c, or None when there is too little there."""
        own, locked, A = self.own, self.locked, self.A
        up = range(self.tall[a])
        old = self.cells[a]
        empty = lambda q: all(not locked[q + m * A] and (not own[q + m * A] or q + m * A in old) for m in up)  # noqa: E731
        if not empty(c):
            return None
        units = max(1, round(self.want[a] / self.mean))
        got, rim = {c}, {}
        x, y = c % A % self.X, c % A // self.X
        def look(q: int) -> None:
            for d in self.D:
                n = q + d
                if n not in got:
                    near = sum(n + e in got for e in self.D)
                    if n in rim or empty(n):
                        rim[n] = max(abs(n % A % self.X - x), abs(n % A // self.X - y)) - 0.6 * near
        look(c)
        while rim and len(got) < units:
            q = min(rim, key=lambda n: (rim[n], n))
            del rim[q]
            got.add(q)
            look(q)
        if len(got) < 0.6 * units:
            return None
        new = {q + m * A for q in got for m in up}
        return [(q, AIR) for q in old if q not in new] + [(q, a) for q in new if q not in old]


# ----------------------------------------------------------------------------- the beginning

def _in_one(cs: list[int], D: tuple[int, ...]) -> bool:
    """Are these units, on one storey, in one piece? An empty list is not."""
    left = set(cs)
    if not left:
        return False
    stack = [left.pop()]
    while stack:
        c = stack.pop()
        near = [c + d for d in D if c + d in left]
        left.difference_update(near)
        stack += near
    return not left


def _stand_shafts(p: Plan, sizes: list[tuple[float, float]], locked: set[int], rng: random.Random, hearts: list[tuple[float, float]]) -> None:
    """Stairs and lifts stand in one place on all storeys: near the middle of what they serve, beside a drawn path when there is
    one, or at its end."""
    lat = p.lat
    taken: set[tuple[int, int]] = set()
    for s, (w, l) in enumerate(sizes):
        best = None
        for a, b in {(w, l), (l, w)}:
            for i in range(lat.nx):
                for j in range(lat.ny):
                    if p.locked[p.at(0, j, i)]:
                        continue
                    wide, deep = lat.frame.holding((lat.xs[i] / 1000 + a / 2, lat.ys[j] / 1000 + b / 2), a, b) if lat.frame else (a, b)
                    i1 = next((q for q in range(i + 1, lat.nx + 1) if lat.xs[q] - lat.xs[i] >= wide * 1000 - 200), None)
                    j1 = next((q for q in range(j + 1, lat.ny + 1) if lat.ys[q] - lat.ys[j] >= deep * 1000 - 200), None)
                    if i1 is None or j1 is None:
                        continue
                    spots = [(y, x) for y in range(j, j1) for x in range(i, i1)]
                    units = {p.at(k, y, x) for k in range(lat.n) for y, x in spots}
                    if any(q in taken for q in spots) or any(p.locked[c] for c in units):
                        continue
                    on = units & locked
                    if on and not all(_in_one([c for c in locked - on if c // p.A == k + 1], p.D) for k in range(lat.n)):
                        continue            # it would cut the drawn path in two
                    cx, cy = (lat.xs[i] + lat.xs[i1]) / 2000, (lat.ys[j] + lat.ys[j1]) / 2000
                    far = sum(math.hypot(cx - x, cy - y) for x, y in hearts) / len(hearts)
                    cost = far + rng.random() * 6.0 + 0.4 * len(spots)
                    if s and taken and not any((y + dy, x + dx) in taken for y, x in spots for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0))):
                        cost += 8.0         # shafts together
                    if on:
                        cost += 12.0
                    if lat.frame:
                        beside = {(y + dy, x + dx) for y, x in spots for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0))} - set(spots)
                        if any(sum(not p.locked[p.at(k, y, x)] for y, x in beside) < 3 for k in range(lat.n)):
                            cost += 40.0    # no way to it on some storey
                        x0, y0, x1, y1 = (v / 1000 for v in (lat.xs[i], lat.ys[j], lat.xs[i1], lat.ys[j1]))
                        if lat.frame.bent(x0, y0, x1, y1) > 1.0:
                            cost += 40.0    # its walls would bend
                        if abs(lat.frame.lean((cx, cy)) - 90) > 90 - ACUTE:
                            cost += 40.0
                    if locked and not any(p.at(0, y, x) + d in locked - on for y, x in spots for d in p.D):
                        cost += 20.0
                    if best is None or cost < best[0]:
                        best = (cost, spots)
        if best is None:
            raise VolumeInvalid([Problem("shaft_fit", f"{p.shafts[s]} ({w:g} × {l:g} m) finds no place that every storey has")])
        taken |= set(best[1])
        for y, x in best[1]:
            for k in range(lat.n):
                c = p.at(k, y, x)
                p.put(c, p.first_shaft + s)
                p.lock(c)
                locked.discard(c)


def _grow(p: Plan, rooms: list[int], at: dict[int, tuple[float, float]], share: float = 1.0) -> None:
    """The spaces grow from their bodies, the hungriest first, each time by the unit nearest to its middle, to this share of their area."""
    lat = p.lat
    xy = lambda c: ((lat.xs[c % p.A % p.X - 1] + lat.xs[c % p.A % p.X]) / 2000, (lat.ys[c % p.A // p.X - 1] + lat.ys[c % p.A // p.X]) / 2000)  # noqa: E731

    def open_(c: int, a: int) -> bool:
        return all(not p.locked[q] and not p.own[q] for q in (c + m * p.A for m in range(p.tall[a])))
    for a in sorted(rooms, key=lambda a: (-p.tall[a], -p.want[a])):
        if p.cells[a]:
            continue
        k = p.level[a]
        spots = [c for c in p.free if c // p.A == k + 1 and open_(c, a)]
        if not spots:
            raise VolumeInvalid([Problem("void_full", f"storey {k} has no ground left for {p.names[a]}; the void is too small for what the brief asks")])
        c = min(spots, key=lambda c: (math.dist(xy(c), at[a]), c))
        for m in range(p.tall[a]):
            p.put(c + m * p.A, a)
    stuck: set[int] = set()
    while True:
        hungry = [a for a in rooms if a not in stuck and p.area[a] / p.tall[a] < share * p.want[a] - 0.4 * p.mean]
        if not hungry:
            return
        a = min(hungry, key=lambda a: (p.area[a] / p.tall[a] / p.want[a], a))
        base = [c for c in p.cells[a] if c // p.A == p.level[a] + 1]
        rim = {c + d for c in base for d in p.D if open_(c + d, a)}
        if not rim:
            stuck.add(a)
            continue
        mx, my = sum(xy(c)[0] for c in base) / len(base), sum(xy(c)[1] for c in base) / len(base)
        c = min(rim, key=lambda c: (math.dist(xy(c), (mx, my)) - 0.9 * sum(p.own[c + d] == a for d in p.D), c))
        for m in range(p.tall[a]):
            p.put(c + m * p.A, a)


def _carve(p: Plan, rooms: list[int], hearts: list[tuple[float, float]], oust: bool = False) -> None:
    """The first circulation: from the stair, or from the edge of a single storey, the cheapest way to every space, along walls sooner than
    through rooms. The search then shortens and moves it. `oust`: a space of one unit that stands in the way goes, and `_grow` puts it down elsewhere."""
    N = p.N
    for k in range(p.lat.n):
        hall = 1 + k
        on = [a for a in rooms if p.level[a] <= k < p.level[a] + p.tall[a]]
        base = [a for a in on if p.level[a] == k]

        def cost(c: int) -> float:
            a = p.own[c]
            if p.locked[c] or (a and p.tall[a] > 1):
                return math.inf
            if not a:
                return 1.0
            if len(p.cells[a]) < 3:
                return 30.0
            return 1.6 if any(p.own[c + d] != a for d in p.D) else 5.0
        if not p.cells[hall]:
            shafts = [c for s in range(p.first_shaft, p.first_room) for c in p.cells[s] if c // p.A == k + 1]
            spots = [c + d for c in shafts for d in p.D] if shafts else [c for c in p.free if c // p.A == k + 1 and any(p.own[c + d] == AIR for d in p.D)]
            spots = [c for c in spots if cost(c) < math.inf]
            if not spots:
                raise VolumeInvalid([Problem("circulation_fit", f"storey {k} has no ground beside the stair for circulation")])
            hx, hy = hearts[k]
            mid = lambda c: ((p.lat.xs[c % p.A % p.X - 1]) / 1000, (p.lat.ys[c % p.A // p.X - 1]) / 1000)  # noqa: E731
            p.put(min(spots, key=lambda c: (cost(c), math.dist(mid(c), (hx, hy)), c)), hall)
        goals = [(lambda q, s=s: any(p.own[q + d] == s for d in p.D), s) for s in list(range(p.first_shaft, p.first_room)) + base]
        for reached, s in goals:
            if p.side[s * N + hall]:
                continue
            far = {c: 0.0 for c in p.cells[hall]}
            back: dict[int, int] = {}
            heap = [(0.0, c) for c in sorted(far)]
            end = None
            while heap:
                f, c = heapq.heappop(heap)
                if f > far[c]:
                    continue
                if f and p.own[c] != s and reached(c):
                    end = c
                    break
                for d in p.D:
                    q = c + d
                    w = cost(q)
                    if p.own[q] == s:
                        w += 3.0
                    if w < math.inf and f + w < far.get(q, math.inf):
                        far[q] = f + w
                        back[q] = c
                        heapq.heappush(heap, (f + w, q))
            while end is not None and end in back:
                a = p.own[end]
                if a != hall and (oust or not (a and len(p.cells[a]) <= 1)):
                    p.put(end, hall)
                end = back[end]
        # what the way cut in two keeps its larger part
        for a in base:
            while p.tall[a] == 1 and p.cells[a] and not p.joined(a):
                g = nx.Graph()
                g.add_nodes_from(p.cells[a])
                g.add_edges_from((c, c + d) for c in p.cells[a] for d in (1, p.X) if c + d in p.cells[a])
                for part in sorted(nx.connected_components(g), key=lambda q: (len(q), min(q)))[:-1]:
                    for c in part:
                        p.put(c, AIR)
        if not p.joined(hall):
            raise VolumeInvalid([Problem("circulation_fit", f"storey {k} is too full for circulation in one piece")])


# ----------------------------------------------------------------------------- the search

def mend(p: Plan, rng: random.Random) -> tuple[int, int] | None:
    """Something that is not met, and two spaces that would help if the first stood beside the second: the smaller body of a split set and
    the larger one, or the two sides of a contact."""
    broken: list = [w for w in p.wholes if w.owed] + [t for t in p.terms if t.owed and t.how in ("side", "face", "over") and t.a >= p.first_room]
    if not broken:
        return None
    q = rng.choice(broken)
    if isinstance(q, Term):
        bs = [b for b in q.bs if b >= p.first_room]
        return (q.a, rng.choice(bs)) if bs else None
    bodies = sorted(([a for a in b if a >= p.first_room] for b in p.bodies(q)), key=lambda b: (sum(p.want[a] for a in b), b))
    bodies = [b for b in bodies if b]
    if len(bodies) < 2:
        return None
    a, b = rng.choice(bodies[0]), rng.choice(rng.choice(bodies[1:]))
    return (a, b) if rng.random() < 0.7 else (b, a)


def anneal(p: Plan, rng: random.Random, steps: int, hot: float = 8.0, cold: float = 0.08, aimed: float = 0.012, still: frozenset[int] = frozenset()) -> None:
    """Leaves the cheapest plan it saw, the one it began with included. `aimed` is the share of moves that `mend` proposes. `still`: spaces that stay where they are."""
    own, D, free, locked = p.own, p.D, p.free, p.locked
    first, shaft = p.first_room, p.first_shaft
    movable = [i for i in range(first, p.N) if i not in still]
    pinned = {p.ids[r.name] for r in p.rooms if r.pinned}
    best = (p.bill, list(own), list(p.level))
    n = len(free)
    rnd, exp = rng.random, math.exp
    for s in range(steps):
        T = hot * (cold / hot) ** (s / steps)
        kind = rnd()
        lift = trade = None                     # (space, unit) to put it down at, (space, space) to change places
        if kind < 0.012:
            lift = (movable[int(rnd() * len(movable))], next((c for c in (free[int(rnd() * n)] for _ in range(40)) if not own[c]), None))
        elif kind < 0.024 and len(movable) > 1:
            trade = rng.sample(movable, 2)
        elif kind < 0.024 + aimed:                      # the same two moves, aimed at something that is not met
            pair = mend(p, rng)
            if pair is None or still and not still.isdisjoint(pair):
                continue
            a, b = pair
            c = rng.choice(sorted(p.cells[b])) + D[int(rnd() * 4)]
            for _ in range(12):
                if own[c] != b and own[c] != a and not locked[c]:
                    break
                c = rng.choice(sorted(p.cells[b])) + D[int(rnd() * 4)]
            if own[c] >= first and own[c] not in pair:
                trade = (a, own[c])
            elif not own[c] and not locked[c]:
                lift = (a, c)
            else:
                continue
        if lift:                                # a space goes to empty ground, on another storey if it may
            a, c = lift
            if c is None:
                continue
            k = c // p.A - 1
            if own[c] or k + p.tall[a] > p.lat.n or (k != p.level[a] and (a in pinned or p.parts((a, k)))):
                continue
            ch = p.leap(a, c)
            if ch is None:
                continue
            was, stood = p.bill, p.level[a]
            for q, to in ch:
                p.put(q, to)
            p.level[a] = k
            if p.bill > was and rnd() >= exp((was - p.bill) / (2 * T)):
                for q, to in reversed(ch):
                    p.put(q, AIR if to else a)
                p.level[a] = stood
                p.bill = was
        elif trade:
            a, b = trade
            if p.tall[a] != p.tall[b] or (p.level[a] != p.level[b] and (a in pinned or b in pinned or p.parts((a, p.level[b]), (b, p.level[a])))) or not 0.45 < p.want[a] / p.want[b] < 2.2:
                continue
            was = p.bill
            p.swap(a, b)
            if p.bill > was and rnd() >= exp((was - p.bill) / (2 * T)):
                p.swap(a, b)
                p.bill = was
        else:
            for _ in range(60):                 # a unit at a wall
                c = free[int(rnd() * n)]
                a = own[c]
                d = D[int(rnd() * 4)]
                b = own[c + d]
                if a != b:
                    break
            else:
                continue
            if locked[c] or shaft <= b < first:
                continue
            run = [c]
            if rnd() < 0.5:                     # the whole straight wall steps over
                e = p.X if abs(d) == 1 else 1
                for way in (e, -e):
                    q = c + way
                    while own[q] == a and own[q + d] == b and not locked[q]:
                        run.append(q)
                        q += way
            ch = p.hand_over(run, b)
            if ch is None:
                continue
            was = p.bill
            old = [(q, own[q]) for q, _ in ch]
            for q, to in ch:
                p.put(q, to)
            if p.bill > was and rnd() >= exp((was - p.bill) / T):
                for q, to in reversed(old):
                    p.put(q, to)
                p.bill = was
        if p.bill < best[0] - 1e-9:
            best = (p.bill, list(own), list(p.level))
    if best[1] != own:
        p.level[:] = best[2]
        for c in free:
            if own[c] != best[1][c]:
                p.put(c, best[1][c])
    p.bill = best[0]


def again(p: Plan, k: int, care: set[int], rng: random.Random, steps: int, hot: float) -> None:
    """Storey k searched again from where it is, warm, while the others stand still. `care`: spaces whose area counts three times from now on."""
    for a in care:
        if p.care[a] < 9:
            p.bill -= p._off(a)
            p.care[a] *= 3.0
            p.bill += p._off(a)
    free, there = p.free, {c for c in p.free if c // p.A == k + 1}
    for c in free:
        p.locked[c] = c not in there
    p.free = [c for c in free if c in there]
    try:
        anneal(p, rng, steps * len(p.free), hot=hot, aimed=0.3, still=frozenset(a for a in range(p.first_room, p.N) if p.level[a] != k or p.tall[a] > 1))
    finally:
        p.free = free
        for c in free:
            p.locked[c] = False


def drawn_units(brief: Brief, p: Plan) -> list[int]:
    """The units under the paths the brief draws. They are circulation and stay it; the search may add to them."""
    out: dict[int, None] = {}
    lat = p.lat
    for path in brief.paths:
        level = 0
        pts = []
        for q in path["points"]:
            level = int(q[2]) if len(q) > 2 else level
            pts.append((float(q[0]), float(q[1]), level if any(len(z) > 2 for z in path["points"]) else None))
        for (x0, y0, k0), (x1, y1, k1) in zip(pts, pts[1:]):
            line = LineString([(x0, y0), (x1, y1)])
            last = None
            for i in range(int(line.length * 5) + 2):
                q = line.interpolate(min(line.length, i / 5))
                i0 = next((i for i in range(lat.nx) if lat.xs[i] <= q.x * 1000 < lat.xs[i + 1]), None)
                j0 = next((j for j in range(lat.ny) if lat.ys[j] <= q.y * 1000 < lat.ys[j + 1]), None)
                if i0 is None or j0 is None:
                    continue
                here = [(j0, i0)]
                if last and last[0] != j0 and last[1] != i0:        # a diagonal step takes the unit beside it too
                    here.insert(0, (last[0], i0))
                for k in range(lat.n) if k0 is None else {k0, k1}:
                    for j, i in here:
                        if not p.locked[p.at(k, j, i)]:
                            out[p.at(k, j, i)] = None
                last = (j0, i0)
    return list(out)


def terms_of(brief: Brief, sets: list, p: Plan) -> None:
    """Everything the brief asks, as terms of the plan."""
    halls = tuple(range(1, 1 + p.lat.n))
    ids = p.ids
    for k in range(p.lat.n):
        for s in range(p.first_shaft, p.first_room):
            if p.level[s] <= k < p.level[s] + p.tall[s]:
                p.ask(Term(REACH, s, (1 + k,), "side"))
    p.ask(Term(REACH, 1, (AIR,), "side"))                       # a way in
    for r in p.rooms:
        if r.via:
            p.ask(Term(REACH, ids[r.name], (ids[r.via],), "side"))
        elif r.reach:
            p.ask(Term(REACH, ids[r.name], halls, "side"))
    for a, b in brief.contacts:
        if a in ids and b in ids:
            p.ask(Term(MUST, ids[a], (ids[b],), "side"))
            p.kin[ids[a]] += (ids[b],)
            p.kin[ids[b]] += (ids[a],)
    north, hemi = _aff.site_of(brief)
    faces = (90.0, 270.0, 0.0, 180.0)                           # the bearings of +x, -x, +y, -y
    for f in _aff.expand(brief) if _aff.written(brief) else []:
        if f.a not in ids:
            continue
        price = MUST if f.strength in _aff.HARD else SHOULD * min(3.0, float(f.weight))
        no = f.strength in _aff.NEGATIVE
        a, others = ids[f.a], tuple(ids[o] for o in f.others if o in ids and o != f.a)
        if f.kind in ("exterior", "facade") and not no:
            dirs: tuple[int, ...] = (0, 1, 2, 3)
            if f.kind == "facade":
                side = f.params["side"]
                want = (north + _aff.COMPASS[("N" if hemi == "S" else "S") if side == "sun" else side]) % 360
                dirs = tuple(d for d in range(4) if min((faces[d] - want) % 360, (want - faces[d]) % 360) <= 45)
            p.ask(Term(price, a, (AIR,), "dir", dirs=dirs))
        elif not others:
            continue
        elif f.kind == "touch":
            p.ask(Term(price, a, others, "none" if no else "side"))
        elif f.kind == "apart" and not no:
            p.ask(Term(price, a, others, "none"))
        elif f.kind == "stack" and not no:
            p.ask(Term(price, a, others, "over", share=float(f.params["overlap"])))
    for s in sets:
        if s.whole and len(s.spaces) + (3 if s.circulation else 0) > 1:
            more = tuple(range(1, p.first_room)) if s.circulation else ()
            p.ask_whole(Whole(WHOLE[s.strength], tuple(ids[n] for n in s.spaces if n in ids) + more))


@dataclass
class Start:
    """What the search begins with."""
    lat: Lattice
    rooms: list[Asked]
    shafts: list[tuple[str, str, float, float]] = field(default_factory=list)      # name, program, w, l
    own: dict[tuple[int, int], str] | None = None       # a plan to begin from: (storey, unit of that storey) -> who has it
    spans: dict[str, tuple[int, int]] = field(default_factory=dict)     # the first and last storey of a shaft that does not stand on all
    hot: float = 8.0
    form: str | None = None             # the shape asked of the circulation
    stay: bool = True                   # a unit likes to stay with the space that `own` gives it to
    fine: Lattice | None = None         # smaller units for a second search, see `finer`


def _line(form: str, U: int, V: int, rng: random.Random) -> set[tuple[int, int]]:
    """The units of a way of this form somewhere on a board of U by V units, as (u, v)."""
    a, b = sorted(rng.sample(range(U), 2)) if U > 1 else (0, 0)
    c, d = sorted(rng.sample(range(V), 2)) if V > 1 else (0, 0)
    row = lambda v, x=a, y=b: {(u, v) for u in range(x, y + 1)}  # noqa: E731
    col = lambda u, x=c, y=d: {(u, v) for v in range(x, y + 1)}  # noqa: E731
    if form == "straight":
        return row(c)
    if form == "L":
        return row(c) | col(b)
    if form == "U":
        return row(c) | col(a) | col(b)
    if form == "ring":
        return row(c) | row(d) | col(a) | col(b)
    m = rng.randint(a, b)
    if form == "T":
        return row(c) | col(m)
    if form == "cross":
        return row(rng.randint(c, d)) | col(m)
    e, f = rng.randint(0, c), rng.randint(c, V - 1)         # a tree: two ways off the first, to one side or to both
    return row(c) | col(m) | (col(rng.randint(a, b), c, f) if rng.random() < 0.5 else col(rng.randint(a, b), e, c))


def _begin_with(p: Plan, form: str, rng: random.Random) -> None:
    """A rough way of the form asked, to begin with: of many thrown on the storey, one of those that come near most of its ground. The search moves, bends
    and shortens it like any other, but it cannot turn one form into another a unit at a time, because all between them are worse."""
    lat = p.lat
    for k in range(lat.n):
        free = {(i, j) for j in range(lat.ny) for i in range(lat.nx) if not p.locked[p.at(k, j, i)] and not p.own[p.at(k, j, i)]}
        beside = [{(p.where(c + d)[2], p.where(c + d)[1]) for c in p.cells[s] if c // p.A == k + 1 for d in p.D} for s in range(p.first_shaft, p.first_room)]
        tries = {}
        for _ in range(400):
            turned = rng.random() < 0.5
            line = _line(form, *((lat.ny, lat.nx) if turned else (lat.nx, lat.ny)), rng)
            flip = rng.random() < 0.5, rng.random() < 0.5
            line = frozenset((lat.nx - 1 - i if flip[0] else i, lat.ny - 1 - j if flip[1] else j) for i, j in ({(v, u) for u, v in line} if turned else line))
            if not line <= free or line in tries:
                continue
            h = 1 + k
            for i, j in line:
                p.own[p.at(k, j, i)] = h
                p.cells[h].add(p.at(k, j, i))
            right = p.form_off(h, form) == 0
            for i, j in line:
                p.own[p.at(k, j, i)] = AIR
            p.cells[h].clear()
            if right:
                far = sum(min(abs(i - x) + abs(j - y) for x, y in line) for i, j in free) / len(free)
                tries[line] = far + 0.06 * len(line) + 4.0 * sum(not (line & b) for b in beside)
        if tries:
            for i, j in sorted(rng.choice(sorted(tries, key=lambda q: (tries[q], sorted(q)))[:6])):
                p.put(p.at(k, j, i), 1 + k)


def _lay_down(start: Start) -> Plan:
    """The plan `start.own` describes, before anything is asked of it."""
    p = Plan(start.lat, start.rooms, [s[0] for s in start.shafts])
    for name, (lo, hi) in start.spans.items():
        p.level[p.ids[name]], p.tall[p.ids[name]] = lo, hi - lo + 1
    for (k, u), name in sorted((start.own or {}).items()):
        c = p.at(k, u // start.lat.nx, u % start.lat.nx)
        p.put(c, p.ids[name])
        if p.first_shaft <= p.ids[name] < p.first_room:
            p.lock(c)
    return p


def faithful(start: Start, pairs: list[tuple[str, str]], near: float = 0.35) -> bool:
    """Has every space of `start.own` its ground in one piece and about its size, and does every pair still share a wall?"""
    p = _lay_down(start)
    there = [a for a in range(p.first_shaft, p.N)] + [p.ids[n] for n in set(start.own.values()) if p.ids[n] < p.first_shaft]
    sized = all(abs(p.area[a] / p.tall[a] - p.want[a]) <= near * p.want[a] for a in range(p.first_room, p.N))
    return sized and all(p.cells[a] and p.joined(a) for a in there) and all(p.side[p.ids[a] * p.N + p.ids[b]] for a, b in pairs)


def finer(p: Plan, start: Start) -> Start | None:
    """The plan on the smaller units of `start.fine`. Every row and column of units becomes one or more of them, so what touches goes on touching. A stair or lift gives the
    rows it does not need to what stands beside it. None when a space would fall apart, which an oblique edge of the void can bring about."""
    lat, old = start.fine, p.lat
    col, row = ([bisect.bisect_right(was, (a + b) / 2) - 1 for a, b in zip(new, new[1:])] for new, was in ((lat.xs, old.xs), (lat.ys, old.ys)))
    own = {(k, j * lat.nx + i): a for k in range(lat.n) for j in range(lat.ny) for i in range(lat.nx) if lat.ground[k][j * lat.nx + i] and (a := p.own[p.at(k, row[j], col[i])])}

    def holds(w: float, l: float, i0: int, j0: int, i1: int, j1: int) -> bool:
        x0, y0, x1, y1 = lat.xs[i0], lat.ys[j0], lat.xs[i1 + 1], lat.ys[j1 + 1]
        for a, b in ((w, l), (l, w)):
            wide, deep = lat.frame.holding(((x0 + x1) / 2000, (y0 + y1) / 2000), a, b) if lat.frame else (a, b)
            if x1 - x0 >= 1000 * wide - 200 and y1 - y0 >= 1000 * deep - 200:
                return True
        return False
    for s, (_, _, w, l) in enumerate(start.shafts):
        a, more = p.first_shaft + s, True
        while more:
            more = False
            spots = {(u % lat.nx, u // lat.nx) for (k, u), b in own.items() if b == a}
            i0, j0, i1, j1 = min(i for i, _ in spots), min(j for _, j in spots), max(i for i, _ in spots), max(j for _, j in spots)
            for dx, dy, box in ((-1, 0, (i0 + 1, j0, i1, j1)), (1, 0, (i0, j0, i1 - 1, j1)), (0, -1, (i0, j0 + 1, i1, j1)), (0, 1, (i0, j0, i1, j1 - 1))):
                if box[0] > box[2] or box[1] > box[3] or not holds(w, l, *box):
                    continue
                gone = [(k, j * lat.nx + i, own.get((k, (j + dy) * lat.nx + i + dx)) if 0 <= i + dx < lat.nx and 0 <= j + dy < lat.ny else None)
                        for i, j in spots if not (box[0] <= i <= box[2] and box[1] <= j <= box[3]) for k in range(lat.n) if own.get((k, j * lat.nx + i)) == a]
                if any(b is not None and p.first_shaft <= b < p.first_room for _, _, b in gone):
                    continue
                for k, u, b in gone:
                    if b is None:
                        del own[(k, u)]
                    else:
                        own[(k, u)] = b
                more = True
                break
    out = replace(start, lat=lat, fine=None, stay=False, hot=WARM, own={u: p.names[a] for u, a in own.items()}, rooms=[replace(r, level=p.level[p.ids[r.name]]) for r in p.rooms])
    return out if faithful(out, [], math.inf) else None


def search(brief: Brief, sets: list, start: Start, seed: int, steps: int) -> Plan:
    rng = random.Random(f"partition|{brief.name}|{seed}")
    p = _lay_down(start)
    if start.own is not None and start.stay:
        p.home = list(p.own)
    drawn = drawn_units(brief, p)
    rooms = [p.ids[r.name] for r in p.rooms]
    at = {p.ids[r.name]: r.at for r in p.rooms}
    hearts = []
    for k in range(start.lat.n):
        on = [r for r in p.rooms if r.level <= k < r.level + r.storeys] or p.rooms
        hearts.append((sum(r.at[0] * r.area for r in on) / sum(r.area for r in on), sum(r.at[1] * r.area for r in on) / sum(r.area for r in on)))
    for k in range(start.lat.n):        # the drawn line first: a stair may stand beside it, not on it
        for c in drawn:
            if c // p.A == k + 1:
                p.put(c, 1 + k)
    line = set(drawn)
    if start.own is None:
        _stand_shafts(p, [(s[2], s[3]) for s in start.shafts], line, rng, hearts)
    for c in line:                      # what the stairs left of it
        p.lock(c)
    for k in range(start.lat.n):
        if p.cells[1 + k] and not p.joined(1 + k):
            raise VolumeInvalid([Problem("path", f"the drawn paths are not joined to each other on storey {k}")])
    if start.form and start.own is None and not line:
        _begin_with(p, start.form, rng)
    bare = list(p.own)
    for share in SPARSE:                # full-grown spaces can leave no way through: then the way is led through smaller ones, and they grow after it
        try:
            _grow(p, rooms, at, share)
            _carve(p, rooms, hearts, share < 1)
            break
        except VolumeInvalid:
            if share == SPARSE[-1]:
                raise
            for c in p.free:
                p.put(c, bare[c])
    _grow(p, rooms, at)
    p.free = [c for c in p.free if not p.locked[c]]
    terms_of(brief, sets, p)
    p.ask_form(start.form)
    anneal(p, rng, steps, hot=start.hot)

    def back(bill: float, own: list[int], level: list[int]) -> None:
        p.level[:] = level
        for c in p.free:
            if p.own[c] != own[c]:
                p.put(c, own[c])
        p.bill = bill
    for i in range(REPAIRS):            # warm, not hot: most of the plan stays while what is missing is looked for
        if not p.missing() or i >= RESHAPE and not p.missing(form=False):
            break
        before = (p.bill, list(p.own), list(p.level))
        if any(t.owed and t.how == "side" and p.first_shaft <= t.a < p.first_room for t in p.terms):
            try:                        # a stair without circulation beside it: lead some there, and see what becomes of it
                _carve(p, rooms, hearts)
            except VolumeInvalid:       # with what it had led so far, circulation would be in pieces
                back(*before)
        anneal(p, rng, steps // 3, hot=(5.0, 3.0)[i % 2], aimed=0.05)
        if p.bill > before[0] + 1e-9:
            back(*before)
    return p
