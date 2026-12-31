"""M49 E: walls that follow a site which is not square (docs/M49.md).

A site with four sides is the image of a rectangle: the point a share s along and a share t across the rectangle goes to the point a share s along and
t across the site. Every line of the rectangle that runs along or across stays a straight line, so a plan drawn at right angles in the
rectangle becomes a plan of straight walls that follow all four edges, and between two edges the walls turn gradually from one direction to
the other. What touches in one touches in the other. Only lengths and areas change, and `gather` accounts for them. No kernel.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
import shapely
from shapely.geometry import Polygon

from .brief import Brief
from .layout import Prism
from .storeys import storey_grounds

SHARP = 60.0            # degrees: a site corner sharper than this makes corners no room can use


@dataclass(frozen=True)
class Frame:
    """The four corners of a site in metres, counter-clockwise from the one that is the origin of the rectangle, and the rectangle's sides."""
    corners: tuple[tuple[float, float], ...]
    w: float
    l: float

    def out(self, xy) -> np.ndarray:
        """From the rectangle to the site."""
        q = np.asarray(xy, dtype=float).reshape(-1, 2)
        s, t = q[:, :1] / self.w, q[:, 1:] / self.l
        a, b, c, d = np.array(self.corners)
        return (1 - s) * (1 - t) * a + s * (1 - t) * b + s * t * c + (1 - s) * t * d

    def back(self, xy) -> np.ndarray:
        """From the site to the rectangle (Newton's method; the map of a convex site has one answer)."""
        want = np.asarray(xy, dtype=float).reshape(-1, 2)
        q = np.full_like(want, 0.5) * [self.w, self.l]
        for _ in range(30):
            J = self.jacobian(q)
            step = np.linalg.solve(J, (want - self.out(q))[..., None])[..., 0]
            q = q + step
            if np.abs(step).max() < 1e-10:
                break
        return q

    def jacobian(self, q: np.ndarray) -> np.ndarray:
        s, t = q[:, :1] / self.w, q[:, 1:] / self.l
        a, b, c, d = np.array(self.corners)
        du = ((1 - t) * (b - a) + t * (c - d)) / self.w
        dv = ((1 - s) * (d - a) + s * (c - b)) / self.l
        return np.stack([du, dv], axis=2)

    @property
    def tightest(self) -> float:
        """The most a width of the rectangle can shrink on the site."""
        J = self.jacobian(np.array([[0, 0], [self.w, 0], [self.w, self.l], [0, self.l]], dtype=float))
        across = np.abs(np.linalg.det(J))[:, None] / np.linalg.norm(J, axis=1)      # between two lines along v, and between two along u
        return float(across.min())

    def holding(self, xy, w: float, l: float) -> tuple[float, float]:
        """How large a shaft at `xy` of the rectangle has to be drawn, so that on the site w (along the first side) by l fits into it."""
        J = self.jacobian(np.asarray(xy, dtype=float).reshape(1, 2))[0]
        su, sv = np.linalg.norm(J, axis=0)
        det = abs(float(np.linalg.det(J)))
        lean = abs(float(J[:, 0] @ J[:, 1])) / (su * sv)         # how far the two directions are from a right angle
        more = min(w, l) * lean / math.sqrt(1 - lean * lean)     # the rectangle lies along the long walls; the slanted ends need this much more
        slack = 1.04                                            # opposite walls are not quite parallel
        if l >= w:
            return slack * w * float(sv) / det, slack * (l + more) / float(sv)
        return slack * (w + more) / float(su), slack * l * float(su) / det

    def polygon(self, p: Polygon) -> Polygon:
        """A plan in millimetres, on the site, with whole millimetres."""
        ring = lambda r: [tuple(int(v) for v in q) for q in np.rint(1000 * self.out(np.asarray(r.coords)[:-1] / 1000))]  # noqa: E731
        return Polygon(ring(p.exterior), [ring(h) for h in p.interiors] or None)

    def prism(self, p: Prism) -> Prism:
        return Prism(self.polygon(p.poly), p.z0, p.z1)

    def area(self, p: Polygon) -> float:
        """The area of a plan on the site, in mm2."""
        size = lambda r: abs(Polygon(1000 * self.out(np.asarray(r.coords)[:-1] / 1000)).area)  # noqa: E731
        return size(p.exterior) - sum(size(h) for h in p.interiors)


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


def why_not(brief: Brief) -> str | None:
    """Why the walls cannot follow this site; None when they can."""
    outline = _outline(brief)
    if outline.geom_type != "Polygon" or outline.interiors:
        return "the storeys have no single outline"
    cs = _corners(outline)
    if len(cs) != 4:
        return f"the outline has {len(cs)} corners; only a site with four sides can be followed"
    if max(angles(cs)) >= 175:
        return "the outline is not convex, or nearly a triangle"
    if min(angles(cs)) < SHARP:
        return f"the site has a corner of {min(angles(cs)):.0f} degrees; walls that follow it would leave corners sharper than {SHARP:.0f}"
    return None


def frame_of(brief: Brief) -> Frame | None:
    """The frame of a brief that asks for `walls: follow`; None when it does not, cannot, or need not."""
    if brief.walls != "follow" or why_not(brief):
        return None
    cs = _corners(_outline(brief))
    # the corner to begin with is the one that leaves the rectangle's first side closest to the direction of x, so bearings keep their quarter
    lean = [abs(math.atan2(cs[(i + 1) % 4][1] - cs[i][1], cs[(i + 1) % 4][0] - cs[i][0])) for i in range(4)]
    i = min(range(4), key=lambda q: (round(lean[q], 6), q))
    cs = cs[i:] + cs[:i]
    if all(abs(cs[q][m] - cs[(q + 1) % 4][m]) < 1e-9 for q, m in ((0, 1), (1, 0), (2, 1), (3, 0))):
        return None                                 # a rectangle already
    side = lambda q: math.dist(cs[q], cs[(q + 1) % 4])  # noqa: E731
    return Frame(tuple(cs), round((side(0) + side(2)) / 2, 3), round((side(1) + side(3)) / 2, 3))


def squared(brief: Brief, f: Frame) -> Brief:
    """The brief as the rectangle sees it: its void and its paths brought back. Areas stay as asked."""
    def ring(b: list) -> list:
        fine = np.asarray(shapely.segmentize(Polygon(b), 1.0).exterior.coords)[:-1]      # a side that is no line of the frame bends
        return [[round(float(x), 3), round(float(y), 3)] for x, y in _corners(shapely.simplify(Polygon(f.back(fine)), 0.002))]
    blocks = [{**b, "boundary": ring(b["boundary"])} for b in brief.void["blocks"]]
    paths = [{**p, "points": [[*(round(float(v), 3) for v in f.back([q[:2]])[0]), *q[2:]] for q in p["points"]]} for p in brief.paths]
    return replace(brief, void={**brief.void, "blocks": blocks}, paths=paths, walls="square")
