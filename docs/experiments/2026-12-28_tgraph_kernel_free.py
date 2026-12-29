import sys
core = lambda: any(m.startswith(("topologic_core", "OCC")) for m in sys.modules)
from topologicpy.TGraph import TGraph
print("after import TGraph: kernel", core(), "networkx", "networkx" in sys.modules)
g = TGraph(directed=False) if True else None
try:
    a = g.AddVertex(dictionary={"name": "a", "kind": "room"}, silent=True)
    b = g.AddVertex(dictionary={"name": "b", "kind": "room"}, silent=True)
    c = g.AddVertex(dictionary={"name": "c", "kind": "corridor"}, silent=True)
    g.AddEdge(a, c, dictionary={"side": "+x"}, silent=True); g.AddEdge(b, c, dictionary={"side": "-x"}, silent=True)
    print("built by AddVertex/AddEdge: kernel", core())
    print("connected", TGraph.IsConnected(g), "components", TGraph.ConnectedComponents(g), "kernel", core())
    print("cut", [v.get("index") for v in TGraph.CutVertices(g)], "bridges", len(TGraph.Bridges(g)), "dist a-b", TGraph.TopologicalDistance(g, a, b, mode="all", silent=True), "kernel", core())
    print("vertex by key", (TGraph.VertexByKeyValue(g, "name", "c") or {}).get("index") if hasattr(TGraph, "VertexByKeyValue") else None, "kernel", core())
except Exception as e:
    print("ERR", type(e).__name__, e)
