"""networkx against TGraph in the two places that run inside searches: topology classes and the AssemblyGraph.

Both versions run interleaved in one process, best of several rounds, on the same placements, and must agree.
    python docs/experiments/2026-12-29_tgraph_timing.py [fixture ...]
"""
import sys
import time

import networkx as nx
from networkx.algorithms.isomorphism import categorical_edge_match, categorical_node_match

from spacetope import placement
from spacetope.brief import load
from spacetope.circulation import prepare
from spacetope.placement import _symmetries
from spacetope.solve.grid import OPPOSITE, contact_area
from spacetope.solve.registry import GENERATORS
from spacetope.spacegraph import AssemblyGraph, NORMAL, SIDES, SPAN, Contact, split_wall_id, wall_id
from spacetope.tgraph import NamedGraph, TGraph

ROUNDS = 5


# --- topology classes: both sides get the shared walls ready-made, so only graph work is timed ---------------------
def walls(brief, pl):
    kinds = {s.name: f"{s.program}:{min(s.w, s.l):g}x{max(s.w, s.l):g}x{s.h:g}" for s in brief.spaces}
    names = [s.name for s in brief.spaces]
    e = [(a, b, s) for i, a in enumerate(names) for b in names[i + 1:] for s in SIDES if contact_area(pl[a], pl[b], s) > 0]
    return kinds, e


def nx_side(kinds, e):
    g = nx.DiGraph()
    for n, k in kinds.items():
        g.add_node(n, kind=k)
    for a, b, s in e:
        g.add_edge(a, b, side=s); g.add_edge(b, a, side=OPPOSITE[s])
    return g


def t_side(kinds, e):
    g = NamedGraph(directed=True)
    for n, k in kinds.items():
        g.add_node(n, kind=k)
    for a, b, s in e:
        g.add_edge(a, b, side=s); g.add_edge(b, a, side=OPPOSITE[s])
    return g


NM, EM, SYMS = categorical_node_match("kind", None), categorical_edge_match("side", None), _symmetries()


def nx_turn(g, T):
    gt = g.copy()
    for _a, _b, d in gt.edges(data=True):
        d["side"] = T[d["side"]]
    return gt


def t_turn(g, T):
    out = NamedGraph(directed=True)
    for n, d in g.nodes():
        out.add_node(n, **d)
    for a, b, d in g.edges():
        out.add_edge(a, b, side=T[d["side"]])
    return out


def nx_same(a, b):
    return nx.is_isomorphic(a, b, node_match=NM, edge_match=EM)


def t_same(a, b):
    return a.is_isomorphic(b, "kind", "side")


def classes(data, side, turn, same, keep):
    """`keep`: make each turned copy once per placement (not what the code did, but fair to offer both libraries)."""
    reps, out = [], []
    for kinds, e in data:
        g = side(kinds, e)
        turned = {}
        found = None
        for k, r in enumerate(reps):
            if g.number_of_edges() != r.number_of_edges():
                continue
            for i, T in enumerate(SYMS):
                gt = turned.get(i) if keep else None
                if gt is None:
                    gt = turned[i] = turn(g, T)
                if same(gt, r):
                    found = k; break
            if found is not None:
                break
        if found is None:
            reps.append(g); found = len(reps) - 1
        out.append(found)
    return out


def keyed(kinds, e, make, turned):
    """No turned copies: each edge carries its side under every symmetry as s0..s7 (candidate) or as it is (class)."""
    g = make()
    for n, k in kinds.items():
        g.add_node(n, kind=k)
    for a, b, s in e:
        o = OPPOSITE[s]
        g.add_edge(a, b, **{f"s{i}": T[s] if turned else s for i, T in enumerate(SYMS)})
        g.add_edge(b, a, **{f"s{i}": T[o] if turned else o for i, T in enumerate(SYMS)})
    return g


EMS = [categorical_edge_match(f"s{i}", None) for i in range(8)]


def classes_keyed(data, make, same):
    reps, out = [], []
    for kinds, e in data:
        g, found = None, None
        for k, (r, size) in enumerate(reps):
            if size != len(e):
                continue
            g = g if g is not None else keyed(kinds, e, make, True)
            if any(same(g, r, i) for i in range(8)):
                found = k; break
        if found is None:
            reps.append((keyed(kinds, e, make, False), len(e))); found = len(reps) - 1
        out.append(found)
    return out


# --- AssemblyGraph -------------------------------------------------------------------------------------------------
def star(s, g):
    g.add_node(s.name, kind="space", program=s.program)
    for side in SIDES:
        u, v = SPAN[side]
        g.add_node(wall_id(s.name, side), kind="wall", space=s.name, side=side, normal=NORMAL[side], span=(u, v),
                   extent_mm=(s.nominal_mm(u), s.nominal_mm(v)))
        g.add_edge(s.name, wall_id(s.name, side), kind="star")


def build(make, brief, contacts):
    g = make()
    for s in brief.spaces:
        star(s, g)
    for a, sa, b, sb in contacts:
        g.add_edge(wall_id(a, sa), wall_id(b, sb), kind="contact")
    return g


def raw(brief, rows):
    """The least TGraph itself needs: no names kept beyond one local map."""
    for contacts in rows:
        g, ix = TGraph(), {}
        for s in brief.spaces:
            c = ix[s.name] = g.AddVertex({"name": s.name, "kind": "space", "program": s.program})
            for side in SIDES:
                u, v = SPAN[side]
                w = ix[s.name, side] = g.AddVertex({"kind": "wall", "space": s.name, "side": side, "normal": NORMAL[side],
                                                    "span": (u, v), "extent_mm": (s.nominal_mm(u), s.nominal_mm(v))})
                g.AddEdge(c, w, dictionary={"kind": "star"})
        for a, sa, b, sb in contacts:
            g.AddEdge(ix[a, sa], ix[b, sb], dictionary={"kind": "contact"})
    return len(rows)


def signature(edges):
    out = []
    for u, v, d in edges:
        if d["kind"] == "contact":
            a, sa = split_wall_id(u); b, sb = split_wall_id(v)
            out.append(Contact(a, sa, b, sb).canonical())
    return tuple((c.a, c.side_a, c.b, c.side_b) for c in sorted(out))


# --- the shipped functions, and the same code on the other library --------------------------------------------------
class NxSides(nx.DiGraph):
    """networkx behind the few NamedGraph calls topology_classes makes."""
    def __init__(self, directed=True):
        super().__init__()

    def is_isomorphic(self, other, node_key, edge_key):
        return nx.is_isomorphic(self, other, node_match=NM, edge_match=EM)


class TAssembly(AssemblyGraph):
    def __init__(self, brief):
        self.brief, self.g = brief, NamedGraph()
        for s in brief.spaces:
            self._add_space(s)


def with_(name, value, f):
    kept = getattr(placement, name)
    setattr(placement, name, value)
    try:
        return f()
    finally:
        setattr(placement, name, kept)


def race(label, runs):
    best, res = [9e9] * len(runs), [None] * len(runs)
    for _ in range(ROUNDS):
        for i, (_n, f) in enumerate(runs):
            t = time.perf_counter(); res[i] = f(); best[i] = min(best[i], time.perf_counter() - t)
    assert all(r == res[0] for r in res), label
    print(f"  {label}: " + ", ".join(f"{n} {1e3 * b:.2f} ms ({b / best[0]:.2f}x)" for (n, _f), b in zip(runs, best)), flush=True)
    return res[0]


for fx in sys.argv[1:] or ["office_30", "clinic", "house_ground", "small_hospital"]:
    brief = prepare(load(f"fixtures/{fx}.yaml"))[0]
    pls = [p for seed in range(4) for p in GENERATORS["beam"](brief, None, seed)]
    data = [walls(brief, p) for p in pls]
    print(f"{fx}: {len(brief.spaces)} spaces, {len(pls)} placements")
    c = race("topology classes", [("networkx", lambda: classes(data, nx_side, nx_turn, nx_same, False)),
                                  ("networkx, turns kept", lambda: classes(data, nx_side, nx_turn, nx_same, True)),
                                  ("TGraph, turns kept", lambda: classes(data, t_side, t_turn, t_same, True)),
                                  ("networkx, keys", lambda: classes_keyed(data, nx.DiGraph, lambda a, b, i: nx.is_isomorphic(a, b, node_match=NM, edge_match=EMS[i]))),
                                  ("TGraph, keys", lambda: classes_keyed(data, lambda: NamedGraph(directed=True), lambda a, b, i: a.is_isomorphic(b, "kind", f"s{i}")))])
    print("   ", len(set(c)), "classes")
    race("topology classes, shipped (walls counted first, contact tests included)",
         [("on networkx", lambda: with_("NamedGraph", NxSides, lambda: placement.topology_classes(brief, pls))),
          ("on TGraph", lambda: placement.topology_classes(brief, pls))])
    rows = [[(a, s, b, OPPOSITE[s]) for a, b, s in e] for _k, e in data]
    graphs = {}
    def built(name, make):
        graphs[name] = [build(make, brief, r) for r in rows]
        return len(rows)
    race("AssemblyGraph construction", [("networkx", lambda: built("n", nx.Graph)), ("TGraph", lambda: built("t", NamedGraph)),
                                        ("TGraph without the adapter", lambda: raw(brief, rows))])
    race("signature()", [("networkx", lambda: [signature(g.edges(data=True)) for g in graphs["n"]]),
                         ("TGraph", lambda: [signature(g.edges()) for g in graphs["t"]])])
    race("assembly_from_placement (contact tests included)",
         [("networkx", lambda: len([placement.assembly_from_placement(brief, p) for p in pls])),
          ("TGraph", lambda: with_("AssemblyGraph", TAssembly, lambda: len([placement.assembly_from_placement(brief, p) for p in pls])))])
