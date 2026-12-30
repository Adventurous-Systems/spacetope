"""Graph payloads for the viewer and for persistence: names, kinds, coordinates, index-pair edges."""
from __future__ import annotations

import json
from pathlib import Path

from ..realise import Realised
from ..tgraph import NamedGraph, wall_node_graph


def graph_payload(r: Realised, wall_nodes: bool = True) -> dict:
    fast = wall_node_graph(r.cc, wall_nodes)  # TGraph; topologicpy.Graph, the fallback until PLAN0, is gone from 0.9.97
    if fast is None:
        raise RuntimeError("the wall-node graph could not be read from the complex")
    names, kinds, coords, edges, verts = fast["names"], fast["kinds"], fast["coords"], fast["edges"], fast["names"]
    dual = NamedGraph.from_networkx(r.realised_assembly().space_adjacency())
    return {"order": len(verts), "size": len(edges), "names": names, "kinds": kinds, "coords": coords,
            "edges": edges, "components": len(dual.components()),
            "contacts": [c.to_list() for c in r.realised_contacts()],
            "doors": [d.to_dict() for d in r.doors],
            "signature": list(map(list, r.realised_assembly().signature()))}


def save_graph(payload: dict, path: str | Path) -> None:
    Path(path).write_text(json.dumps(payload, indent=1))
