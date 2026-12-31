"""M49 E: walls that follow a site which is not square (docs/M49.md).

The plan is laid out at right angles and stretched over the site. For a site with four sides the drawing board is a rectangle: the point a share s along
and a share t across it goes to the point a share s along and t across the site. Lines along and across stay straight, so the walls follow all four
edges and turn gradually between them.

A site with more sides gets a board with right angles of its own, an L or a longer rectangle for example. Every corner of the site becomes a corner of 90 degrees, one of 270,
or a mere point on a straight side, whichever fits the angles best; together they have to close. Lines through all corners cut the board into
blocks. Every block is stretched over its own part of the site as above, and neighbours share a whole side, so what touches on the board touches on
the site. A wall that passes from one block to the next may bend there and nowhere else. The inner corners of the blocks are placed so that lengths and right angles suffer
least. A corner of the site that is too sharp for any room is cut off first and stays unbuilt.

Only lengths and areas change, and `gather` and `slide` account for them. No kernel.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from functools import cached_property, lru_cache

import numpy as np
import shapely
from shapely import affinity as turn
from scipy.optimize import linprog, minimize
from shapely.geometry import LineString, Point, Polygon

from .brief import Brief
from .layout import Prism
from .storeys import storey_grounds

SHARP = 60.0            # degrees: a site corner sharper than this makes corners no room can use
BLUNT = 80.0            # the same, where keeping them leaves no plan at all
CUT = 3.0               # m, the new edge where a sharp corner is cut off
CORNERS = 16            # of a site, at most
NEAR = 3.0              # m: lines of the board closer than this become one where they may
TRIES = 6               # ways to turn the corners that are worked out; the best is kept
STEEP = math.cos(math.radians(60))


@dataclass(frozen=True, eq=False)
class Frame:
    """The board and where it goes. `xs`, `ys`: the lines between the blocks, in metres. `nodes[j, i]`: where the crossing of xs[i] and ys[j] stands on the site.
    `there[j, i]`: is the block after these lines part of the board. `site`: the site without what was cut off."""
    xs: np.ndarray
    ys: np.ndarray
    nodes: np.ndarray
    there: np.ndarray
    board: Polygon
    site: Polygon
    cut: tuple = ()         # what was cut off: ((x, y) of the corner, m2)

    @property
    def w(self) -> float:
        return float(self.xs[-1])

    @property
    def l(self) -> float:  # noqa: E743
        return float(self.ys[-1])

    @cached_property
    def blocks(self) -> list[tuple[int, int]]:
        return [(int(j), int(i)) for j, i in zip(*np.nonzero(self.there))]

    def _of(self, q: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The block of every point: (row, column). On a line between two blocks either will do, but it has to be there."""
        i = np.clip(np.searchsorted(self.xs, q[:, 0], side="right") - 1, 0, len(self.xs) - 2)
        j = np.clip(np.searchsorted(self.ys, q[:, 1], side="right") - 1, 0, len(self.ys) - 2)
        if self.there.all():
            return j, i
        for n in np.nonzero(~self.there[j, i])[0]:
            j[n], i[n] = min(self.blocks, key=lambda b: max(self.xs[b[1]] - q[n, 0], q[n, 0] - self.xs[b[1] + 1], 0) + max(self.ys[b[0]] - q[n, 1], q[n, 1] - self.ys[b[0] + 1], 0))
        return j, i

    def _shares(self, q: np.ndarray, j, i):
        w, l = (self.xs[i + 1] - self.xs[i])[:, None], (self.ys[j + 1] - self.ys[j])[:, None]
        P = self.nodes
        return (q[:, :1] - self.xs[i][:, None]) / w, (q[:, 1:] - self.ys[j][:, None]) / l, w, l, P[j, i], P[j, i + 1], P[j + 1, i + 1], P[j + 1, i]

    def out(self, xy) -> np.ndarray:
        """From the board to the site."""
        q = np.asarray(xy, dtype=float).reshape(-1, 2)
        s, t, _, _, a, b, c, d = self._shares(q, *self._of(q))
        return (1 - s) * (1 - t) * a + s * (1 - t) * b + s * t * c + (1 - s) * t * d

    def jacobian(self, q: np.ndarray, at: tuple | None = None) -> np.ndarray:
        """`at`: the blocks to use, for points on a line between two."""
        s, t, w, l, a, b, c, d = self._shares(q, *(at or self._of(q)))
        return np.stack([((1 - t) * (b - a) + t * (c - d)) / w, ((1 - s) * (d - a) + s * (c - b)) / l], axis=2)

    def back(self, xy) -> np.ndarray:
        """From the site to the board (Newton's method in every block; a point outside goes to the nearest edge)."""
        want = np.asarray(xy, dtype=float).reshape(-1, 2)
        best, far = np.zeros_like(want), np.full(len(want), np.inf)
        for j, i in self.blocks:
            at = (np.full(len(want), j), np.full(len(want), i))
            lo, size = np.array([self.xs[i], self.ys[j]]), np.array([self.xs[i + 1] - self.xs[i], self.ys[j + 1] - self.ys[j]])
            q = np.tile(lo + size / 2, (len(want), 1))
            for _ in range(40):
                s, t, _, _, a, b, c, d = self._shares(q, *at)
                miss = want - ((1 - s) * (1 - t) * a + s * (1 - t) * b + s * t * c + (1 - s) * t * d)
                J = self.jacobian(q, at)
                step = np.linalg.solve(J, miss[..., None])[..., 0]
                q2 = np.clip(q + step, lo - 0.05 * size, lo + 1.05 * size)       # beyond its own block the map means nothing
                done = np.abs(q2 - q).max() < 1e-11
                q = q2
                if done:
                    break
            q = np.clip(q, lo, lo + size)
            s, t, _, _, a, b, c, d = self._shares(q, *at)
            miss = np.linalg.norm(want - ((1 - s) * (1 - t) * a + s * (1 - t) * b + s * t * c + (1 - s) * t * d), axis=1)
            better = miss < far - 1e-9
            best[better], far[better] = q[better], miss[better]
        return best

    def shrink(self, ax: int, x0: float, y0: float, x1: float, y1: float) -> float:
        """How much of a distance is left on the site inside this part of the board, at worst: 0 between two lines at an x, 1 between two at a y."""
        worst = math.inf
        for j, i in self.blocks:
            a, b, c, d = max(x0, self.xs[i]), max(y0, self.ys[j]), min(x1, self.xs[i + 1]), min(y1, self.ys[j + 1])
            if c - a < -1e-9 or d - b < -1e-9 or (c - a < 1e-9 and x1 - x0 > 1e-9) or (d - b < 1e-9 and y1 - y0 > 1e-9):
                continue
            J = self.jacobian(np.array([[a, b], [c, b], [c, d], [a, d]]), (np.full(4, j), np.full(4, i)))
            det = np.abs(J[:, 0, 0] * J[:, 1, 1] - J[:, 0, 1] * J[:, 1, 0])
            worst = min(worst, float((det / np.hypot(J[:, 0, 1 - ax], J[:, 1, 1 - ax])).min()))
        return worst if worst < math.inf else 1.0

    @cached_property
    def tightest(self) -> float:
        """The most a width of the board can shrink on the site."""
        return min(self.shrink(ax, 0.0, 0.0, self.w, self.l) for ax in (0, 1))

    def holding(self, xy, w: float, l: float) -> tuple[float, float]:
        """How large a shaft at `xy` of the board has to be drawn, so that on the site w (along x of the board) by l fits into it."""
        J = self.jacobian(np.asarray(xy, dtype=float).reshape(1, 2))[0]
        su, sv = np.linalg.norm(J, axis=0)
        det = abs(float(np.linalg.det(J)))
        lean = abs(float(J[:, 0] @ J[:, 1])) / (su * sv)         # how far the two directions are from a right angle
        more = min(w, l) * lean / math.sqrt(1 - lean * lean)     # the rectangle lies along the long walls; the slanted ends need this much more
        a, b = (w * float(sv) / det, (l + more) / float(sv)) if l >= w else ((w + more) / float(su), l * float(su) / det)
        for slack in (1.01, 1.03, 1.06, 1.1, 1.15, 1.2, 1.3):    # opposite walls are not quite parallel
            p = shapely.box(*(1000 * v for v in (xy[0] - slack * a / 2, xy[1] - slack * b / 2, xy[0] + slack * a / 2, xy[1] + slack * b / 2)))
            if holds(self.polygon(p), round(1000 * w), round(1000 * l)):
                break
        return slack * a, slack * b

    def lean(self, xy, at: tuple[int, int] | None = None) -> float:
        """The angle between the two directions at a point of the board, in degrees: that of a room's lower left corner. `at`: in this block."""
        J = self.jacobian(np.asarray(xy, dtype=float).reshape(1, 2), at and (np.array([at[0]]), np.array([at[1]])))[0]
        return math.degrees(math.atan2(abs(float(np.linalg.det(J))), float(J[:, 0] @ J[:, 1])))

    @cached_property
    def sour(self) -> float:
        """The share of the board where a room would get a corner sharper than SHARP."""
        bad = whole = 0.0
        s = np.array([(a, b) for a in np.linspace(0, 1, 9) for b in np.linspace(0, 1, 9)])
        for j, i in self.blocks:
            size = np.array([self.xs[i + 1] - self.xs[i], self.ys[j + 1] - self.ys[j]])
            J = self.jacobian(np.array([self.xs[i], self.ys[j]]) + s * size, (np.full(81, j), np.full(81, i)))
            cos = np.abs((J[:, :, 0] * J[:, :, 1]).sum(1)) / np.linalg.norm(J[:, :, 0], axis=1) / np.linalg.norm(J[:, :, 1], axis=1)
            bad += size.prod() * float((cos > math.cos(math.radians(SHARP))).mean())
            whole += size.prod()
        return bad / whole

    def block_at(self, x: float, y: float) -> tuple[int, int]:
        j, i = self._of(np.array([[x, y]]))
        return int(j[0]), int(i[0])

    def bend(self, ax: int, line: int, other: float) -> float:
        """By how many degrees a wall turns where it crosses line `line` (0: of xs, 1: of ys) at `other`. 0 at the rim."""
        lines, across = (self.xs, self.ys)[ax], (self.ys, self.xs)[ax]
        if not 0 < line < len(lines) - 1:
            return 0.0
        most = 0.0
        for m in range(len(across) - 1):
            if across[m] - 1e-9 <= other <= across[m + 1] + 1e-9:
                two = [(m, line - 1), (m, line)] if ax == 0 else [(line - 1, m), (line, m)]
                if all(self.there[b] for b in two):
                    q = np.array([[lines[line], other] if ax == 0 else [other, lines[line]]])
                    u, v = (self.jacobian(q, (np.array([b[0]]), np.array([b[1]])))[0][:, ax] for b in two)
                    most = max(most, abs(math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u @ v))))
        return most

    def bent(self, x0: float, y0: float, x1: float, y1: float) -> float:
        """The most a wall through this part of the board turns, in degrees."""
        return max([self.bend(0, m, y) for m, x in enumerate(self.xs) if x0 + 1e-6 < x < x1 - 1e-6 for y in (y0, y1)]
                   + [self.bend(1, m, x) for m, y in enumerate(self.ys) if y0 + 1e-6 < y < y1 - 1e-6 for x in (x0, x1)], default=0.0)

    def _ring(self, r) -> np.ndarray:
        """A ring of the board (mm) on the site (mm), with a corner where a wall bends."""
        cs = np.asarray(r.coords)[:-1] / 1000
        out = []
        for a, b in zip(cs, np.roll(cs, -1, axis=0)):
            out.append(a)
            ax = 0 if abs(a[1] - b[1]) < abs(a[0] - b[0]) else 1
            lines = (self.xs, self.ys)[ax]
            lo, hi = sorted((a[ax], b[ax]))
            here = [m for m in range(len(lines)) if lo + 1e-6 < lines[m] < hi - 1e-6 and self.bend(ax, m, a[1 - ax]) > 1e-4]
            for m in here if a[ax] < b[ax] else here[::-1]:
                out.append(np.array([lines[m], a[1]] if ax == 0 else [a[0], lines[m]]))
        return 1000 * self.out(np.array(out))

    def polygon(self, p: Polygon) -> Polygon:
        """A plan in millimetres, on the site, with whole millimetres."""
        ring = lambda r: [tuple(int(v) for v in q) for q in np.rint(self._ring(r))]  # noqa: E731
        return Polygon(ring(p.exterior), [ring(h) for h in p.interiors] or None)

    def prism(self, p: Prism) -> Prism:
        return Prism(self.polygon(p.poly), p.z0, p.z1)

    def area(self, p: Polygon) -> float:
        """The area of a plan on the site, in mm2."""
        size = lambda r: abs(Polygon(self._ring(r)).area)  # noqa: E731
        return size(p.exterior) - sum(size(h) for h in p.interiors)


# ----------------------------------------------------------------------------- shapes on the site

def straight(p: Polygon) -> list:
    """The corners of a plan in millimetres, without those that only rounding made."""
    return _corners(shapely.simplify(p, 2.0))


def holds(p: Polygon, w: int, l: int) -> bool:
    """Does a rectangle of w by l fit into p, along one of its sides?"""
    ring = straight(p)
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        q = turn.rotate(p, -np.degrees(np.arctan2(y1 - y0, x1 - x0)), origin=(0, 0)).buffer(5, join_style="mitre")
        for a, b in ((w, l), (l, w)):
            free = q                            # where the lower left corner may stand: the shape less what each other corner forbids
            for dx, dy in ((a, 0), (0, b), (a, b)):
                free = free.intersection(turn.translate(q, -dx, -dy))
            if not free.is_empty:
                return True
    return False


# ----------------------------------------------------------------------------- the site

def _outline(brief: Brief) -> Polygon:
    return shapely.union_all(list(storey_grounds(brief).values()))


def _corners(p: Polygon) -> list[tuple[float, float]]:
    """The corners of an outline, without the points that lie on a straight side."""
    cs = list(shapely.geometry.polygon.orient(p, 1.0).exterior.coords)[:-1]
    out = []
    for i, c in enumerate(cs):
        a, b = cs[i - 1], cs[(i + 1) % len(cs)]
        turn = (c[0] - a[0]) * (b[1] - c[1]) - (c[1] - a[1]) * (b[0] - c[0])
        if abs(turn) > 1e-6 * math.dist(a, c) * math.dist(c, b):
            out.append((float(c[0]), float(c[1])))
    return out


def angles(ring: list) -> list[float]:
    """The inner angle at every corner of a counter-clockwise ring, in degrees."""
    out = []
    for i, c in enumerate(ring):
        a, b = ring[i - 1], ring[(i + 1) % len(ring)]
        turn = math.degrees(math.atan2(b[1] - c[1], b[0] - c[0]) - math.atan2(c[1] - a[1], c[0] - a[0]))
        out.append(180 - ((turn + 180) % 360 - 180))
    return out


def _blunt(cs: list, sharp: float = SHARP) -> tuple[list, list]:
    """The outline without its corners sharper than `sharp`: (corners, what was cut off). Both new corners are blunt."""
    out, cut = [], []
    for i, (c, angle) in enumerate(zip(cs, angles(cs))):
        a, b = cs[i - 1], cs[(i + 1) % len(cs)]
        if angle >= sharp:
            out.append(c)
            continue
        d = min(CUT / 2 / math.sin(math.radians(angle / 2)), 0.4 * math.dist(a, c), 0.4 * math.dist(c, b))
        two = [tuple(round(c[m] + d * (q[m] - c[m]) / math.dist(c, q), 3) for m in (0, 1)) for q in (a, b)]
        out += two
        cut.append((c, round(Polygon([two[0], c, two[1]]).area, 1)))
    return out, cut


# ----------------------------------------------------------------------------- the board

def _turnings(cs: list) -> list[tuple[float, tuple[int, ...]]]:
    """The likeliest ways to make every corner one of 90, 180 or 270 degrees (1, 0, -1) so that the outline closes, the best first: (how far from the angles of the site, the turns)."""
    best: dict[int, list] = {0: [(0.0, ())]}
    for a in angles(cs):
        nxt: dict[int, list] = {}
        for total, ways in best.items():
            for turn in (1, 0, -1):
                off = abs(a - (180 - 90 * turn)) / 90
                if off < 1:
                    nxt.setdefault(total + turn, []).extend((cost + off * off, (*w, turn)) for cost, w in ways)
        best = {t: sorted(w)[:3 * TRIES] for t, w in nxt.items()}
    return best.get(4, [])[:TRIES]


def _board(cs: list, turns: tuple[int, ...]):
    """The outline of the board: (x of every corner, y of every corner), or None when it would run into itself."""
    n = len(cs)
    sides = [math.dist(cs[m], cs[(m + 1) % n]) for m in range(n)]
    way = [0] * n                                       # the direction of every side in quarters
    for m in range(1, n):
        way[m] = way[m - 1] + turns[m]
    # the quarter in which the sides of the site come closest to those of the board, so a bearing keeps its meaning
    bear = [math.degrees(math.atan2(cs[(m + 1) % n][1] - cs[m][1], cs[(m + 1) % n][0] - cs[m][0])) for m in range(n)]
    lean = lambda r: sum(s * abs((b - 90 * (q + r) + 180) % 360 - 180) for s, b, q in zip(sides, bear, way))  # noqa: E731
    r = min(range(4), key=lambda r: (round(lean(r), 6), r))
    way = [(q + r) % 4 for q in way]
    if n == 4:                                          # opposite sides become equal, half way between the two
        long = [(sides[m] + sides[(m + 2) % 4]) / 2 for m in range(4)]
    else:                                               # lengths near those of the site that close
        step = np.array([[(1, 0, -1, 0)[q], (0, 1, 0, -1)[q]] for q in way], dtype=float)
        eye = np.eye(n)
        res = linprog(np.concatenate([np.zeros(n), 1 / np.array(sides)]), A_ub=np.block([[eye, -eye], [-eye, -eye]]), b_ub=np.concatenate([sides, -np.array(sides)]),
                      A_eq=np.hstack([step.T, np.zeros((2, n))]), b_eq=[0, 0], bounds=[(0.35 * s, None) for s in sides] + [(0, None)] * n, method="highs")
        if res.x is None:
            return None
        long = list(res.x[:n])
    at = [[0.0], [0.0]]
    for m in range(n - 1):
        at[0].append(at[0][-1] + (long[m] if way[m] == 0 else -long[m] if way[m] == 2 else 0.0))
        at[1].append(at[1][-1] + (long[m] if way[m] == 1 else -long[m] if way[m] == 3 else 0.0))
    for ax in (0, 1):                                   # corners that nearly stand on one line do; the two ends of one side never
        v = np.array(at[ax]) - min(at[ax])
        while True:
            lines = sorted(set(np.round(v, 6)))
            v = np.array([min(lines, key=lambda q: abs(q - a)) for a in v])
            ends = {frozenset((v[m], v[(m + 1) % n])) for m in range(n)}
            pair = next(((a, b) for a, b in zip(lines, lines[1:]) if b - a < NEAR and frozenset((a, b)) not in ends), None)
            if pair is None:
                break
            v[v == pair[1]] = pair[0]
        at[ax] = list(v)
    p = Polygon(zip(*at))
    return (at[0], at[1], way) if p.is_valid and p.area > 1 else None


def _stretch(cs: list, turns: tuple[int, ...]) -> tuple[float, Frame] | None:
    """The board of these turns laid over the site, with the inner corners of the blocks where they do least harm: (how much harm, the frame)."""
    got = _board(cs, turns)
    if got is None:
        return None
    X, Y, way = got
    n = len(cs)
    C = np.array(cs)
    xs, ys = np.array(sorted(set(X))), np.array(sorted(set(Y)))
    ix, iy = [int(np.searchsorted(xs, v)) for v in X], [int(np.searchsorted(ys, v)) for v in Y]
    board = Polygon(zip(X, Y))
    nx, ny = len(xs) - 1, len(ys) - 1
    there = np.array([[board.contains(Point((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2)) for i in range(nx)] for j in range(ny)])
    start = np.zeros((ny + 1, nx + 1, 2))
    known = {}                                          # node -> (corner before, corner after or None, share)
    for m in range(n):
        known[iy[m], ix[m]] = (m, None, 0.0)
        q = (m + 1) % n
        dj, di = np.sign(iy[q] - iy[m]), np.sign(ix[q] - ix[m])
        long = abs(X[q] - X[m]) + abs(Y[q] - Y[m])
        j, i = iy[m] + dj, ix[m] + di
        while (j, i) != (iy[q], ix[q]):
            known[j, i] = (m, q, (abs(xs[i] - X[m]) + abs(ys[j] - Y[m])) / long)
            j, i = j + dj, i + di
    used = {(j + a, i + b) for j, i in zip(*np.nonzero(there)) for a in (0, 1) for b in (0, 1)}
    slide = [(k, v) for k, v in known.items() if v[1] is not None]
    inner = sorted(k for k in used if k not in known)
    for k, (m, q, t) in known.items():
        start[k] = C[m] if q is None else (1 - t) * C[m] + t * C[q]
    if inner:                                           # to begin with, every inner node in the middle of its neighbours
        num = {k: r for r, k in enumerate(inner)}
        A, rhs = np.zeros((len(inner), len(inner))), np.zeros((len(inner), 2))
        for (j, i), r in num.items():
            for k, d in (((j - 1, i), ys[j] - ys[j - 1]), ((j + 1, i), ys[j + 1] - ys[j]), ((j, i - 1), xs[i] - xs[i - 1]), ((j, i + 1), xs[i + 1] - xs[i])):
                A[r, r] += 1 / d
                if k in num:
                    A[r, num[k]] -= 1 / d
                else:
                    rhs[r] += start[k] / d
        for k, q in zip(inner, np.linalg.solve(A, rhs)):
            start[k] = q
    size = math.sqrt(Polygon(cs).area)
    J, I = np.nonzero(there)
    weight = (np.diff(xs)[I] * np.diff(ys)[J])
    weight = weight / weight.sum()
    gx, gy = np.log(np.diff(xs)), np.log(np.diff(ys))

    def unpack(V: np.ndarray):
        """Many sets of numbers at once: (nodes, widths, lengths of the blocks)."""
        B = len(V)
        P = np.tile(start, (B, 1, 1, 1))
        w, l = np.exp(V[:, :nx]), np.exp(V[:, nx:nx + ny])
        o = nx + ny
        for r, ((j, i), (m, q, _)) in enumerate(slide):
            t = V[:, o + r, None]
            P[:, j, i] = (1 - t) * C[m] + t * C[q]
        o += len(slide)
        for r, (j, i) in enumerate(inner):
            P[:, j, i] = V[:, o + 2 * r:o + 2 * r + 2] * size
        return P, w, l

    def harm(V: np.ndarray, eps: float) -> np.ndarray:
        """Stretching, squeezing and leaning at the corners of all blocks; 4 is none. A block that turns over costs the more the smaller `eps`."""
        P, w, l = unpack(V)
        e = np.zeros(len(V))
        for a in (0, 1):
            for b in (0, 1):
                du = (P[:, J + a, I + 1] - P[:, J + a, I]) / w[:, I, None]
                dv = (P[:, J + 1, I + b] - P[:, J, I + b]) / l[:, J, None]
                det = du[..., 0] * dv[..., 1] - du[..., 1] * dv[..., 0]
                chi = (det + np.sqrt(det * det + eps * eps)) / 2
                uu, vv = (du * du).sum(-1), (dv * dv).sum(-1)
                cos2 = (du * dv).sum(-1) ** 2 / np.maximum(uu * vv, 1e-12)
                e += (weight * ((uu + vv + 1 + det * det) / np.maximum(chi, 1e-9) + 1.5 * (cos2 / STEEP ** 2) ** 3)).sum(-1) / 4
        return e
    v = np.concatenate([gx, gy, [t for _, (_, _, t) in slide], np.array([start[k] for k in inner]).reshape(-1) / size])
    if n > 4:
        h = 1e-6
        room = [(q - 0.7, q + 0.7) for q in v[:nx + ny]] + [(0.02, 0.98)] * len(slide) + [(None, None)] * (2 * len(inner))
        for eps in (0.5, 0.05, 1e-3):
            def f(v, eps=eps):
                D = np.concatenate([np.eye(len(v)) * h, -np.eye(len(v)) * h, np.zeros((1, len(v)))])
                e = harm(v + D, eps)
                return e[-1], (e[:len(v)] - e[len(v):-1]) / (2 * h)
            v = minimize(f, v, jac=True, method="L-BFGS-B", bounds=room, options={"maxiter": 200}).x
    P, w, l = unpack(v[None])
    P = P[0]
    xs, ys = (np.round(np.concatenate([[0], np.cumsum(q[0])]), 3) for q in (w, l))
    for k in inner + [k for k, _ in slide]:
        P[k] = np.round(P[k], 6)
    for a in (0, 1):
        for b in (0, 1):
            du, dv = P[J + a, I + 1] - P[J + a, I], P[J + 1, I + b] - P[J, I + b]
            det = du[:, 0] * dv[:, 1] - du[:, 1] * dv[:, 0]
            if (det < 0.2 * np.linalg.norm(du, axis=1) * np.linalg.norm(dv, axis=1)).any():
                return None                             # a block that is folded, or nearly a line
    f = Frame(xs, ys, P, there, Polygon([(xs[i], ys[j]) for i, j in zip(ix, iy)]), Polygon(cs))
    return (float(harm(v[None], 1e-3)[0]), f) if f.tightest > 0.3 else None


@lru_cache(maxsize=32)
def _follow(corners: tuple) -> tuple[Frame | None, str | None]:
    """(the frame, None), or (None, why there is none), or (None, None) when the site is square already."""
    cs = list(corners)
    if len(cs) > CORNERS:
        return None, f"the outline has {len(cs)} corners; more than {CORNERS} are not followed"
    if all(abs(a[0] - b[0]) < 1e-9 or abs(a[1] - b[1]) < 1e-9 for a, b in zip(cs, cs[1:] + cs[:1])):
        return None, None
    for sharp in (SHARP, BLUNT):                        # a triangle, or nearly one, needs more edges than it has
        some, cut = _blunt(cs, sharp)
        if Polygon(some).is_valid:
            found = [(q[0] + 2 * off + 0.25 * len(q[1].blocks) + 0.5 / q[1].tightest + 10 * q[1].sour, q[1])
                     for off, t in _turnings(some) if (q := _stretch(some, t))]
            if found:                               # few blocks bend few walls
                return replace(min(found, key=lambda q: q[0])[1], cut=tuple(cut)), None
    return None, "no plan with right angles can be stretched over this outline without folding"


def _asked(brief: Brief) -> tuple[Frame | None, str | None]:
    outline = _outline(brief)
    if outline.geom_type != "Polygon" or outline.interiors:
        return None, "the storeys have no single outline without a hole"
    return _follow(tuple(_corners(outline)))


def why_not(brief: Brief) -> str | None:
    """Why the walls cannot follow this site; None when they can."""
    return _asked(brief)[1]


def frame_of(brief: Brief) -> Frame | None:
    """The frame of a brief that asks for `walls: follow`; None when it does not, cannot, or need not."""
    return _asked(brief)[0] if brief.walls == "follow" else None


def squared(brief: Brief, f: Frame) -> Brief:
    """The brief as the board sees it: its void and its paths brought back. Areas stay as asked."""
    whole = [[float(x), float(y)] for x, y in _corners(f.board)]

    def rings(b: list) -> list:
        p = Polygon(b)
        if f.site.difference(p.buffer(1e-6)).area < 1e-3:
            return [whole]
        p = p.intersection(f.site).buffer(0)
        out = []
        for q in getattr(p, "geoms", [p]):
            if q.geom_type == "Polygon" and q.area > 1:
                fine = np.asarray(shapely.segmentize(q, 1.0).exterior.coords)[:-1]           # a side that is no line of the frame bends
                out.append([[round(float(x), 3), round(float(y), 3)] for x, y in _corners(shapely.simplify(Polygon(f.back(fine)), 0.002))])
        return out
    blocks = [{**b, "boundary": r} for b in brief.void["blocks"] for r in rings(b["boundary"])]
    paths = []
    for p in brief.paths:                               # a drawn line that crosses from one block to another bends on the board
        pts = []
        for a, b in zip(p["points"], p["points"][1:]):
            level = len(a) > 2 and len(b) > 2 and a[2] != b[2]
            m = 1 if level or len(f.blocks) == 1 else max(1, math.ceil(LineString([a[:2], b[:2]]).length / 2))
            pts += [[a[c] + (b[c] - a[c]) * r / m for c in (0, 1)] + list(a[2:]) for r in range(m)]
        pts.append(list(p["points"][-1]))
        paths.append({**p, "points": [[*(round(float(v), 3) for v in f.back([q[:2]])[0]), *q[2:]] for q in pts]})
    return replace(brief, void={**brief.void, "blocks": blocks}, paths=paths, walls="square")
