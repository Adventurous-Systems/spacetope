# Runs on commit 2455299 or earlier: `side_graph` has returned a TGraph since. tests/gates/test_graph.py carries the check on.
import sys, time, itertools
import networkx as nx
from networkx.algorithms.isomorphism import categorical_edge_match, categorical_node_match
before = any(m.startswith("topologic_core") for m in sys.modules)
from topologicpy.TGraph import TGraph
print("kernel loaded: before import", before, "| after import", any(m.startswith("topologic_core") for m in sys.modules))
from spacetope import brief as B
from spacetope.circulation import prepare
from spacetope.solve.registry import GENERATORS
from spacetope.placement import side_graph, topology_classes, _symmetries

def to_t(g):
    names = list(g.nodes)
    idx = {n: i for i, n in enumerate(names)}
    verts = [{"name": n, "kind": g.nodes[n]["kind"]} for n in names]
    t = TGraph(directed=True) if False else None
    t = TGraph.ByVerticesEdges(verts, [], directed=True, silent=True)
    for a, b, d in g.edges(data=True):
        t.AddEdge(idx[a], idx[b], directed=True, dictionary={"side": d["side"]}, silent=True)
    return t

nm, em = categorical_node_match("kind", None), categorical_edge_match("side", None)
for fx in sys.argv[1:]:
    br = B.load(f"fixtures/{fx}.yaml")
    if not br.expanded:
        br, _ = prepare(br)
    pls = []
    for seed in range(4):
        pls += GENERATORS["beam"](br, None, seed)
    graphs = [side_graph(br, p) for p in pls]
    syms = _symmetries()
    agree = disagree = 0; tn = tt = 0.0
    for g, r in itertools.combinations(graphs, 2):
        if g.number_of_edges() != r.number_of_edges():
            continue
        rt = to_t(r)
        for T in syms:
            gt = g.copy()
            for _a, _b, d in gt.edges(data=True):
                d["side"] = T[d["side"]]
            t0 = time.perf_counter(); a = nx.is_isomorphic(gt, r, node_match=nm, edge_match=em); tn += time.perf_counter() - t0
            tg = to_t(gt)
            t0 = time.perf_counter(); b = TGraph.IsIsomorphic(tg, rt, vertexIDKey="kind", edgeWeightKey="side", silent=True); tt += time.perf_counter() - t0
            if a == b: agree += 1
            else: disagree += 1
    print(f"{fx}: {len(pls)} placements, {len(br.spaces)} spaces, classes {len(set(topology_classes(br, pls)))}, tests agree {agree} disagree {disagree}, nx {tn:.2f}s tgraph {tt:.2f}s")
