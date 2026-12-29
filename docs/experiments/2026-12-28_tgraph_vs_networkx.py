import sys, random
import networkx as nx
from topologicpy.TGraph import TGraph
core = lambda: any(m.startswith(("topologic_core", "OCC")) for m in sys.modules)
rng = random.Random(3)
bad = {k: 0 for k in ("components", "connected", "cut", "bridges", "betweenness", "distance", "connectivity", "dfs", "ecc")}
N = 60
for t in range(N):
    n = rng.randint(4, 14)
    G = nx.gnp_random_graph(n, rng.uniform(0.15, 0.5), seed=t)
    g = TGraph(directed=False)
    for i in range(n): g.AddVertex(dictionary={"name": f"s{i}"}, silent=True)
    for a, b in G.edges: g.AddEdge(a, b, silent=True)
    if sorted(sorted(c) for c in nx.connected_components(G)) != sorted(sorted(c) for c in TGraph.ConnectedComponents(g)): bad["components"] += 1
    if nx.is_connected(G) != TGraph.IsConnected(g): bad["connected"] += 1
    if sorted(nx.articulation_points(G)) != sorted(v["index"] for v in TGraph.CutVertices(g)): bad["cut"] += 1
    if sorted(tuple(sorted(e)) for e in nx.bridges(G)) != sorted(tuple(sorted((e["src"], e["dst"]))) for e in TGraph.Bridges(g)): bad["bridges"] += 1
    bt = TGraph.BetweennessCentrality(g, normalize=True, nxCompatible=True) if True else None
    nb = nx.betweenness_centrality(G)
    try:
        vals = bt if isinstance(bt, list) else list(bt.values())
        if any(abs(vals[i] - nb[i]) > 1e-6 for i in range(n)): bad["betweenness"] += 1
    except Exception as e:
        bad["betweenness"] += 1; err = (type(bt), str(bt)[:120], repr(e))
    a, b = rng.sample(range(n), 2)
    dn = nx.shortest_path_length(G, a, b) if nx.has_path(G, a, b) else None
    dt = TGraph.TopologicalDistance(g, a, b, mode="all", silent=True)
    if dn != dt and not (dn is None and dt in (None, -1, float("inf"))): bad["distance"] += 1; derr = (dn, dt)
    if dn is not None and not G.has_edge(a, b):
        if nx.node_connectivity(G, a, b) != TGraph.VertexConnectivity(g, a, b, silent=True): bad["connectivity"] += 1
    if nx.is_connected(G):
        ecc = nx.eccentricity(G)
        if max(ecc.values()) != TGraph.Diameter(g): bad["ecc"] += 1
    d = TGraph.DepthFirstSearch(g, 0, mode="all")
    if set(d) != set(nx.node_connected_component(G, 0)): bad["dfs"] += 1
print("mismatches over", N, "random graphs:", bad, "| kernel loaded:", core())
for k in ("err", "derr"):
    if k in dir(): print(k, eval(k))
