"""Graph payloads for the viewer and for persistence: names, kinds, coordinates, index-pair edges."""
from __future__ import annotations

import json
from pathlib import Path

from ..realise import Realised


def graph_payload(r: Realised, wall_nodes: bool = True) -> dict:
    from ..tgraph import wall_node_graph
    fast = wall_node_graph(r.cc, wall_nodes)  # TGraph; topologicpy.Graph, the fallback until PLAN0, is gone from 0.9.97
    if fast is None:
        raise RuntimeError("the wall-node graph could not be read from the complex")
    names, kinds, coords, edges, verts = fast["names"], fast["kinds"], fast["coords"], fast["edges"], fast["names"]
    dual = r.realised_assembly().space_adjacency()
    return {"order": len(verts), "size": len(edges), "names": names, "kinds": kinds, "coords": coords,
            "edges": edges, "components": len([c for c in _components(dual)]),
            "contacts": [c.to_list() for c in r.realised_contacts()],
            "doors": [d.to_dict() for d in r.doors],
            "signature": list(map(list, r.realised_assembly().signature()))}


def _components(g):
    import networkx as nx
    return nx.connected_components(g)


def save_graph(payload: dict, path: str | Path) -> None:
    Path(path).write_text(json.dumps(payload, indent=1))
