"""Gate for the graph layer: TGraph in place of networkx gives the same answers, and needs no geometry kernel.

The networkx versions of what moved are kept here as the reference, and both run on every brief's stored placements
(tests/gates/graph_reference.json.gz, recorded by bench/graph_reference.py before the move). Rerun this gate at every
topologicpy pin bump."""
import gzip
import json
import math
import random
import subprocess
import sys
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

import networkx as nx
import pytest
from networkx.algorithms.isomorphism import categorical_edge_match, categorical_node_match

from bench.graph_reference import OUT, key, paths, placements, read_built, read_plan
from spacetope.brief import load
from spacetope.circulation import prepare
from spacetope.doors import access_graph, door_graph, plan_doors
from spacetope.placement import _symmetries, assembly_from_placement, side_graph, topology_classes
from spacetope.score import analysis, vertical
from spacetope.solve.grid import OPPOSITE, contact_area
from spacetope.spacegraph import SIDES
from spacetope.tgraph import NamedGraph

pytestmark = pytest.mark.gate_graph
ROOT = Path(__file__).resolve().parents[2]
REFERENCE = json.loads(gzip.decompress(OUT.read_bytes()))
BRIEFS = pytest.mark.parametrize("name", list(REFERENCE))


@lru_cache(maxsize=None)
def case(name):
    brief = prepare(load(ROOT / "fixtures" / f"{name}.yaml"))[0]
    return brief, placements(REFERENCE[name])


def assert_same(got, want, where=""):
    """Equal in structure and text; numbers to 1e-9."""
    if isinstance(want, dict):
        assert got.keys() == want.keys(), where
        for k in want:
            assert_same(got[k], want[k], f"{where}/{k}")
    elif isinstance(want, (list, tuple)):
        assert len(got) == len(want), where
        for i, (g, w) in enumerate(zip(got, want)):
            assert_same(g, w, f"{where}/{i}")
    elif isinstance(want, float):
        assert math.isclose(got, want, rel_tol=0, abs_tol=1e-9), (where, got, want)
    else:
        assert got == want, (where, got, want)


# --- the networkx code that was replaced ---------------------------------------------------------------------------
def nx_ways(g, a, b):
    if not nx.has_path(g, a, b):
        return 0
    if not g.has_edge(a, b):
        return nx.node_connectivity(g, a, b)
    return 1 + nx.node_connectivity(nx.restricted_view(g, [], [(a, b)]), a, b)


def nx_analysis(brief, placement, doors):
    g = door_graph(brief, doors, placement) if brief.circulation else access_graph(brief, placement)
    btw = nx.betweenness_centrality(g)
    top = max(btw, key=btw.get)
    out = {}
    if nx.is_connected(g) and len(g) > 1:
        out = {"diameter": max(nx.eccentricity(g).values()),
               "mean_depth": round(sum(dict(nx.shortest_path_length(g, top)).values()) / (len(g) - 1), 4)}
    corridors = {}
    for s in brief.spaces:
        if s.program == "corridor" and s.wishes.get("level") is not None:
            corridors.setdefault(int(s.wishes["level"]), s.name)
    if int(brief.levels or 1) > 1 and brief.circulation and 0 in corridors and len(corridors) > 1:
        walk = g.copy()
        walk.remove_nodes_from([s.name for s in brief.spaces if s.program == "elevator"])
        for k, h in (("vertical_routes", g), ("stair_routes", walk)):
            out[k] = min(nx_ways(h, c, corridors[0]) for level, c in corridors.items() if level > 0)
    return {**out, "walk_nodes": g.number_of_nodes(), "walk_edges": g.number_of_edges(), "connected": nx.is_connected(g),
            "busiest": top, "busiest_betweenness": round(btw[top], 4), "cut_spaces": sorted(nx.articulation_points(g)),
            "bridge_doors": sorted(sorted(e) for e in nx.bridges(g))}


def nx_side_graph(brief, placement):
    g = nx.DiGraph()
    for s in brief.spaces:
        g.add_node(s.name, kind=f"{s.program}:{min(s.w, s.l):g}x{max(s.w, s.l):g}x{s.h:g}")
    for a, b in combinations(list(g), 2):
        for side in SIDES:
            if contact_area(placement[a], placement[b], side) > 0:
                g.add_edge(a, b, side=side)
                g.add_edge(b, a, side=OPPOSITE[side])
    return g


def nx_classes(brief, pls):
    nm, em = categorical_node_match("kind", None), categorical_edge_match("side", None)
    reps, out = [], []
    for pl in pls:
        turned = []
        for T in _symmetries():
            g = nx_side_graph(brief, pl)
            for _a, _b, d in g.edges(data=True):
                d["side"] = T[d["side"]]
            turned.append(g)
        k = next((k for k, r in enumerate(reps) if any(nx.is_isomorphic(g, r, node_match=nm, edge_match=em) for g in turned)), None)
        if k is None:
            k = len(reps)
            reps.append(turned[0])
        out.append(k)
    return out


# --- line 1: the adapter agrees with networkx ----------------------------------------------------------------------
def compare(G, rng):
    g = NamedGraph.from_networkx(G)
    names = list(G)
    assert list(g) == names and g.number_of_nodes() == len(names) and g.number_of_edges() == G.number_of_edges()
    assert dict(g.nodes()) == dict(G.nodes(data=True))
    assert {frozenset((a, b)): d for a, b, d in g.edges()} == {frozenset((a, b)): d for a, b, d in G.edges(data=True)}
    assert sorted(map(sorted, g.components())) == sorted(map(sorted, nx.connected_components(G)))
    assert g.is_connected() == nx.is_connected(G)
    assert g.cut_nodes() == set(nx.articulation_points(G))
    assert g.bridges() == {frozenset(e) for e in nx.bridges(G)}
    assert g.diameter() == (max(nx.eccentricity(G).values()) if nx.is_connected(G) else None)
    assert_same(g.betweenness(), nx.betweenness_centrality(G))
    for a in rng.sample(names, min(4, len(names))):
        depths = nx.single_source_shortest_path_length(G, a)
        assert g.reach(a) == set(depths)
        assert math.isclose(g.mean_depth(a), sum(depths.values()) / (len(depths) - 1) if len(depths) > 1 else -1.0, abs_tol=1e-9)
        for b in rng.sample(names, min(4, len(names))):
            assert g.distance(a, b) == depths.get(b)
            if a != b:
                assert g.disjoint_ways(a, b) == nx_ways(G, a, b)
    drop = rng.sample(names, len(names) // 4)
    H = G.copy()
    H.remove_nodes_from(drop)
    h = g.without(drop)
    assert list(h) == list(H) and {frozenset(e[:2]) for e in h.edges()} == {frozenset(e) for e in H.edges}


@BRIEFS
def test_adapter_agrees_on_the_graphs_of_every_brief(name):
    brief, pls = case(name)
    rng = random.Random(0)
    for pl in pls[:3]:
        compare(access_graph(brief, pl), rng)
        ag = assembly_from_placement(brief, pl)
        compare(ag.space_adjacency(), rng)
        if brief.circulation:
            doors = plan_doors(brief, pl)[0]
            compare(door_graph(brief, doors, pl), rng)
            compare(door_graph(brief, doors[::2], pl), rng)      # doors missing: unreachable rooms, several components
    compare(ag.g, rng)


def test_adapter_agrees_on_random_graphs():
    rng = random.Random(1)
    for seed in range(100):
        G = nx.gnp_random_graph(rng.randint(2, 14), rng.uniform(0.1, 0.6), seed=seed)
        compare(nx.relabel_nodes(G, {i: f"s{i}" for i in G}), rng)


def test_joining_twice_updates_the_edge():
    g = NamedGraph()
    g.add_node("a", kind="room"); g.add_node("b")
    g.add_edge("a", "b", kind="door", level=0); g.add_edge("b", "a", kind="opening")
    g.add_node("a", kind="corridor")
    assert g.edges() == [("a", "b", {"kind": "opening", "level": 0})] and g.nodes() == [("a", {"kind": "corridor"}), ("b", {})]
    with pytest.raises(KeyError):
        g.add_edge("a", "nowhere")


# --- line 2: no geometry kernel, one importer ----------------------------------------------------------------------
def test_no_kernel_is_loaded():
    code = """
import sys
from spacetope.placement import load_placement, assembly_from_placement, topology_classes
from spacetope.brief import load
from spacetope.tgraph import NamedGraph
b, p = load("fixtures/three_rooms.yaml"), load_placement("fixtures/placed/three_rooms.json")
assert topology_classes(b, [p, p]) == [0, 0]
g = NamedGraph.from_networkx(assembly_from_placement(b, p).space_adjacency())
a, c = list(g)[:2]
g.components(), g.is_connected(), g.reach(a), g.distance(a, c), g.mean_depth(a), g.diameter(), g.betweenness()
g.cut_nodes(), g.bridges(), g.disjoint_ways(a, c), g.without([a]), g.is_isomorphic(g)
bad = [m for m in sys.modules if m.split(".")[0] in ("OCC", "topologic_core") or m in ("topologicpy.Core", "topologicpy.Topology")]
assert not bad, bad
"""
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, env={"PYTHONPATH": str(ROOT)})
    assert r.returncode == 0, r.stderr


def test_tgraph_has_one_importer():
    users = [p.name for p in (ROOT / "spacetope").rglob("*.py") if "topologicpy.TGraph" in
             "".join(line for line in p.read_text().splitlines(True) if line.lstrip().startswith(("import ", "from ")))]
    assert users == ["tgraph.py"]


# --- line 3: topology classes --------------------------------------------------------------------------------------
@BRIEFS
def test_topology_classes_are_unchanged(name):
    brief, pls = case(name)
    got = topology_classes(brief, pls)
    assert got == REFERENCE[name]["classes"] == nx_classes(brief, pls)
    g, G = side_graph(brief, pls[0]), nx_side_graph(brief, pls[0])
    assert g.nodes() == list(G.nodes(data=True)) and sorted(e[:2] for e in g.edges()) == sorted(G.edges)
    assert all(G.edges[a, b] == d for a, b, d in g.edges())


# --- line 4: scores and analyses -----------------------------------------------------------------------------------
@BRIEFS
def test_plan_readings_are_unchanged(name):
    brief, pls = case(name)
    for i, pl in enumerate(pls):
        assert_same(read_plan(brief, pl), REFERENCE[name]["plans"][i], f"{name}/{i}")


@BRIEFS
def test_analysis_equals_the_networkx_version(name):
    brief, pls = case(name)
    for pl in pls:
        doors = plan_doors(brief, pl)[0] if brief.circulation else []
        for some in (doors, doors[::2]):
            r = SimpleNamespace(brief=brief, placement=pl, doors=some)
            assert_same(analysis(r), nx_analysis(brief, pl, some), name)
            g = door_graph(brief, some, pl) if brief.circulation else access_graph(brief, pl)
            assert vertical(brief, pl, some) == max(map(len, nx.connected_components(g))) / len(g)


@BRIEFS
def test_built_options_are_unchanged(name):
    """The nine scores, the analysis and the graph payload, read from the built complex."""
    brief, pls = case(name)
    for i, want in enumerate(REFERENCE[name]["built"]):
        assert want["ok"]
        assert_same(read_built(brief, pls[i]), want, f"{name}/{i}")


def test_every_fixture_is_covered():
    assert list(REFERENCE) == [key(p) for p in paths()]
