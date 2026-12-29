"""Adapter for topologicpy's TGraph: the only module in spacetope that imports it (PLAN M9).

Two parts. `NamedGraph` is an ordinary graph whose vertices are addressed by name; it needs no geometry kernel, so
code that runs before anything is built may use it. The functions below it read the graphs of a built complex and hand
back plain dictionaries; they return `None` when TGraph is missing or a call fails, and the caller reports that.
"""
from __future__ import annotations

from typing import Any, Iterable

try:  # pragma: no cover - import guard
    from topologicpy.TGraph import TGraph
    AVAILABLE = True
except Exception:  # noqa: BLE001
    TGraph = None
    AVAILABLE = False


class NamedGraph:
    """A TGraph that speaks names. TGraph itself knows integer indices; they never leave this class. Answers come in
    insertion order where there is an order. The attribute keys `name`, `index`, `active`, `src`, `dst` and `directed`
    belong to the graph. Behaviour measured in docs/TOPOLOGICPY_NOTES.md §16."""

    def __init__(self, directed: bool = False):
        self.t = TGraph(directed=directed)
        self._index: dict[str, int] = {}
        self._names: list[str] = []          # by index; vertices are never removed, see `without`

    @classmethod
    def from_networkx(cls, g) -> "NamedGraph":
        """The one crossing from code that still returns a networkx graph."""
        out = cls(directed=g.is_directed())
        for n, d in g.nodes(data=True):
            out.add_node(n, **d)
        for a, b, d in g.edges(data=True):
            out.add_edge(a, b, **d)
        return out

    # --- construction -------------------------------------------------------
    def add_node(self, name: str, /, **attrs) -> None:
        if name in self._index:
            for k, v in attrs.items():
                self.t.SetVertexValue(self._index[name], k, v)
            return
        self._index[name] = self.t.AddVertex({**attrs, "name": name})
        self._names.append(name)

    def add_edge(self, a: str, b: str, /, **attrs) -> None:
        """Join two existing nodes. Joining them again updates the attributes (TGraph alone would ignore the call)."""
        ia, ib = self._index[a], self._index[b]
        if self.t.AddEdge(ia, ib, dictionary=attrs) is None:
            TGraph.EdgeBetween(self.t, ia, ib)["dictionary"].update(attrs)

    def without(self, names: Iterable[str]) -> "NamedGraph":
        """A copy with these nodes, and the edges at them, left out."""
        drop = set(names)
        out = NamedGraph(directed=self.t._directed)
        for n, d in self.nodes():
            if n not in drop:
                out.add_node(n, **d)
        for a, b, d in self.edges():
            if a not in drop and b not in drop:
                out.add_edge(a, b, **d)
        return out

    # --- content ------------------------------------------------------------
    def nodes(self) -> list[tuple[str, dict]]:
        return [(n, _attributes(v)) for n, v in zip(self._names, TGraph.Vertices(self.t))]

    def edges(self) -> list[tuple[str, str, dict]]:
        n = self._names
        return [(n[e["src"]], n[e["dst"]], _attributes(e)) for e in TGraph.Edges(self.t)]

    def __contains__(self, name: str) -> bool:
        return name in self._index

    def __iter__(self):
        return iter(self._names)

    def number_of_nodes(self) -> int:
        return len(self._names)

    def number_of_edges(self) -> int:
        return TGraph.Size(self.t)

    # --- questions ----------------------------------------------------------
    def components(self) -> list[set[str]]:
        return [{self._names[i] for i in c} for c in TGraph.ConnectedComponents(self.t)]

    def is_connected(self) -> bool:
        return len(self.components()) == 1

    def reach(self, name: str) -> set[str]:
        """Everything joined to `name`, itself included, whatever the direction of the edges."""
        return {self._names[i] for i in TGraph.DepthFirstSearch(self.t, self._index[name], mode="all")}

    def distance(self, a: str, b: str) -> int | None:
        """Fewest edges between two nodes; None when there is no way between them."""
        return TGraph.TopologicalDistance(self.t, self._index[a], self._index[b], mode="all", silent=True)

    def mean_depth(self, name: str) -> float:
        """Mean distance from `name` to every node it reaches; -1.0 when it reaches none."""
        i = self._index[name]
        return TGraph.MeanDepth(self.t, sources=[i], mode="all")[i]

    def diameter(self) -> int | None:
        """Longest of the shortest ways between two nodes; None when the graph is not connected."""
        return TGraph.Diameter(self.t, mode="all")

    def betweenness(self) -> dict[str, float]:
        """Share of the shortest ways that pass through each node, 0 to 1, as networkx normalises it. Not rounded:
        TGraph rounds to six places by default, which would tie nodes that are not equal."""
        values = TGraph.BetweennessCentrality(self.t, normalize=True, nxCompatible=True, mantissa=None, silent=True)
        return dict(zip(self._names, values))

    def cut_nodes(self) -> set[str]:
        """Nodes whose loss would split their component."""
        return {self._names[v["index"]] for v in TGraph.CutVertices(self.t)}

    def bridges(self) -> set[frozenset[str]]:
        """Edges whose loss would split their component."""
        return {frozenset((self._names[e["src"]], self._names[e["dst"]])) for e in TGraph.Bridges(self.t)}

    def disjoint_ways(self, a: str, b: str) -> int:
        """How many ways lead from a to b that share no node on the way; a direct edge counts as one."""
        return TGraph.VertexConnectivity(self.t, self._index[a], self._index[b], silent=True)

    def is_isomorphic(self, other: "NamedGraph", node_key: str | None = None, edge_key: str | None = None) -> bool:
        """Exact: some renaming of the nodes turns one graph into the other and keeps both attributes."""
        return TGraph.IsIsomorphic(self.t, other.t, vertexIDKey=node_key, edgeWeightKey=edge_key, silent=True)


_OWN = frozenset(("name", "index", "active", "src", "dst", "directed"))


def _attributes(record: dict) -> dict:
    return {k: v for k, v in record["dictionary"].items() if k not in _OWN}


def _vertices(g) -> list[dict]:
    return [v for v in (TGraph.Vertices(g) or []) if v.get("active", True)]


def _edges(g) -> list[dict]:
    return [e for e in (TGraph.Edges(g) or []) if e.get("active", True)]


def wall_node_graph(cc, wall_nodes: bool = True) -> dict[str, Any] | None:
    """Realised graph of a complex: one vertex per cell (named) and, with wall_nodes, one per shared face."""
    if not AVAILABLE:
        return None
    try:
        g = TGraph.ByTopology(cc, direct=True, viaSharedTopologies=wall_nodes, silent=True)
        verts = _vertices(g)
        index = {v["index"]: i for i, v in enumerate(verts)}
        names, kinds, coords = [], [], []
        for v in verts:
            d = v.get("dictionary") or {}
            n = d.get("name")
            names.append(n if n else "wall")
            kinds.append("space" if n else "wall")
            coords.append([float(d.get("x", 0.0)), float(d.get("y", 0.0)), float(d.get("z", 0.0))])
        edges = [[index[e["src"]], index[e["dst"]]] for e in _edges(g) if e["src"] in index and e["dst"] in index]
        return {"order": len(verts), "size": len(edges), "names": names, "kinds": kinds, "coords": coords, "edges": edges}
    except Exception:  # noqa: BLE001
        return None


def door_pairs(cc) -> set[frozenset[str]] | None:
    """Pairs of spaces joined by a door aperture, read from the kernel (cells linked through apertures)."""
    if not AVAILABLE:
        return None
    try:
        g = TGraph.ByTopology(cc, direct=False, directApertures=True, silent=True)
        name = {v["index"]: (v.get("dictionary") or {}).get("name") for v in _vertices(g)}
        out = set()
        for e in _edges(g):
            a, b = name.get(e["src"]), name.get(e["dst"])
            if a and b:
                out.add(frozenset((a, b)))
        return out
    except Exception:  # noqa: BLE001
        return None


def from_networkx(g, id_key: str = "id"):
    """A TGraph from a networkx graph whose nodes carry `id_key`; node attributes become vertex dictionaries."""
    if not AVAILABLE:
        return None
    return TGraph.ByNetworkXGraph(g, vertexID=id_key)


def export_csv(graphs: list, path: str, node_features: list[str] | None = None, graph_label_key: str = "label") -> bool:
    """PyG-ready folder (graphs.csv, nodes.csv, edges.csv, meta.yaml) from a list of TGraphs."""
    if not AVAILABLE or not graphs:
        return False
    ok = TGraph.ExportToCSV(graphs, str(path), graphLabelKey=graph_label_key, nodeFeaturesKeys=node_features,
                            overwrite=True, silent=True)
    return bool(ok)


def set_graph_dictionary(g, d: dict) -> None:
    TGraph.SetDictionary(g, d)
