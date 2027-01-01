"""What shape a storey's circulation has: straight, L, U, T, cross, tree, ring, hall (docs/M50.md).

Read from the floor alone, so boxes, units and outlines with walls of any direction are read the same way. Pure: numpy and shapely.
"""
from __future__ import annotations

import math

import networkx as nx
import shapely
from shapely.geometry import Polygon

KINDS = ("none", "hall", "straight", "L", "U", "winding", "T", "cross", "tree", "ring", "parts")
TURN = 35.0             # degrees: less is one line that bends with the site
STUB = 0.75             # a loose leg that sticks out less than this many widths beyond the corridor it leaves is a niche
HOLE = 4.0              # m2: a smaller hole is a column, not something to walk round
COURT = 25.0            # m2: an empty hole this large is a courtyard; a way round a smaller one is a way round nothing


def graph(poly: Polygon) -> nx.Graph:
    """The legs of a corridor as a graph, without niches and without the joints of a straight run. Outline in mm."""
    from .edit import way
    w = way(poly)
    g = nx.Graph()
    for i, v in enumerate(w.nodes):
        g.add_node(i, at=v)
    for a, z, wide in w.legs:
        g.add_edge(a, z, wide=wide, long=math.dist(w.nodes[a], w.nodes[z]))
    while True:             # niches: shortest first, because one may carry another
        loose = []
        for v in g:
            if g.degree(v) != 1:
                continue
            o = next(iter(g[v]))
            if g.degree(o) < 2:
                continue
            across = max(g[o][u]["wide"] for u in g[o] if u != v)
            out = g[v][o]["long"] - across / 2
            if out < STUB * max(g[v][o]["wide"], 1200):
                loose.append((out, v))
        if not loose:
            break
        g.remove_node(min(loose)[1])
    for v in list(g):
        if g.degree(v) != 2:
            continue
        a, b = g[v]
        p, q, r = (g.nodes[n]["at"] for n in (a, v, b))
        turn = abs((math.degrees(math.atan2(r[1] - q[1], r[0] - q[0]) - math.atan2(q[1] - p[1], q[0] - p[0])) + 180) % 360 - 180)
        if turn < TURN and not g.has_edge(a, b):
            wide = min(g[a][v]["wide"], g[v][b]["wide"])
            g.remove_node(v)
            g.add_edge(a, b, wide=wide, long=math.dist(p, r))
    for a, b, d in sorted(g.edges(data=True), key=lambda e: e[2]["long"]):      # two forks closer than the way is wide are one: its arms are a wall apart
        if g.has_edge(a, b) and g.degree(a) > 2 and g.degree(b) > 2 and d["long"] < d["wide"]:
            for c, e in list(g[b].items()):
                if c != a and not g.has_edge(a, c):
                    g.add_edge(a, c, **e)
            g.remove_node(b)
    g.remove_nodes_from([v for v in list(g) if g.degree(v) == 0])
    return g


def shape(floor, built=None) -> str:
    """The name of the shape. `floor`: a polygon in mm, or several that touch (corridors, with the stairs and lifts left out).
    `built`: everything that stands on the storey; without it every hole counts as built."""
    u = floor if hasattr(floor, "geom_type") else shapely.union_all([p for p in floor]) if floor else None
    if u is None or u.is_empty:
        return "none"
    if u.geom_type != "Polygon":
        return "parts"
    round_it = lambda q: q.area > COURT * 1e6 or q.area > HOLE * 1e6 and (built is None or q.intersection(built).area > 0.5 * q.area)  # noqa: E731
    if any(round_it(Polygon(r)) for r in u.interiors):
        return "ring"
    g = graph(Polygon(u.exterior))
    if g.number_of_edges() == 0:
        return "hall"
    if not nx.is_forest(g):             # wide floor read twice, without anything in its middle
        g = nx.minimum_spanning_tree(g, weight="wide")
    forks = [g.degree(v) for v in g if g.degree(v) > 2]
    if len(forks) > 1:
        return "tree"
    if forks:
        return {3: "T", 4: "cross"}.get(forks[0], "tree")
    bends = sum(g.degree(v) == 2 for v in g)
    if not bends:
        a, b, d = next(iter(g.edges(data=True)))
        return "straight" if d["long"] > 1.6 * d["wide"] else "hall"
    return {1: "L", 2: "U"}.get(bends, "winding")


UNLIKE = 0.15           # two plans of one form are two options when this share of what touches what differs


def pick(found: list, name, pairs, k: int) -> list:
    """Up to `k` of `found`, which comes best first: the best of every form, then the next of every form that is really another plan.
    `name(x)`: its form. `pairs(x)`: what touches what in it."""
    by: dict = {}
    for x in found:
        by.setdefault(name(x), []).append(x)
    out: list = []
    seen: dict = {}
    while by and len(out) < k:
        for form in list(by):
            while by[form]:
                x = by[form].pop(0)
                p = pairs(x)
                if all(len(p ^ q) >= UNLIKE * len(p | q) for q in seen.get(form, [])):
                    seen.setdefault(form, []).append(p)
                    out.append(x)
                    break
            if not by[form]:
                del by[form]
            if len(out) == k:
                break
    return out


def of_layout(brief, layout) -> dict[int, str]:
    """The shape on every storey of a layout."""
    H = min(q.z1 - q.z0 for q in layout.values())
    out: dict = {}
    for n, q in layout.items():
        if brief.space(n).program == "corridor":
            out.setdefault(q.z0 // H, []).append(q.poly)
    return {k: shape(v, shapely.union_all([q.poly for n, q in layout.items() if q.z0 <= k * H < q.z1 and brief.space(n).program != "corridor"])) for k, v in sorted(out.items())}


def coherence(brief, layout, clear: float) -> dict[str, float]:
    """How much of a plan is there for no reason; every part is 0 at best. `clear`: the width asked of circulation, in mm.

    swollen   circulation beyond what its middle lines need at the clear width, as a share of all floor
    ragged    corners per room beyond the four of a rectangle
    gaps      empty ground caught between rooms: what closing the outline by 2 m would fill, as a share of the floor
    share     circulation as a share of all floor
    cost      one number to rank by"""
    H = min(q.z1 - q.z0 for q in layout.values())
    storeys: dict = {}
    halls: dict = {}
    corners = []
    for n, q in layout.items():
        prog = brief.space(n).program
        for k in range(q.z0 // H, max(q.z0 // H + 1, q.z1 // H)):
            storeys.setdefault(k, []).append(q.poly)
        if prog == "corridor":
            halls.setdefault(q.z0 // H, []).append(q.poly)
        elif prog == "room":
            corners.append(max(0, len(q.poly.simplify(5).exterior.coords) - 5))
    floor = sum(p.area for ps in storeys.values() for p in ps)
    swollen = gaps = share = 0.0
    for k, ps in storeys.items():
        u = shapely.union_all(ps)
        gaps += u.buffer(1000, join_style="mitre").buffer(-1000, join_style="mitre").area - u.area
        gaps += sum(Polygon(r).area for g in getattr(u, "geoms", [u]) for r in g.interiors)
    for ps in halls.values():
        u = shapely.union_all(ps)
        share += u.area
        for g in getattr(u, "geoms", [u]):
            legs = graph(Polygon(g.exterior, [r for r in g.interiors if Polygon(r).area > HOLE * 1e6]))
            swollen += max(0.0, g.area - clear * (sum(d["long"] for *_, d in legs.edges(data=True)) + clear))
    out = {"swollen": swollen / floor, "ragged": sum(corners) / max(1, len(corners)), "gaps": max(0.0, gaps) / floor, "share": share / floor}
    out["cost"] = out["share"] + out["swollen"] + 0.04 * out["ragged"] + 0.5 * out["gaps"]
    return {k: round(v, 4) for k, v in out.items()}
