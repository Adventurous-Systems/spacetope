"""Scores, analyses, signatures and topology classes before the graph work moved to TGraph (gate_graph).

For every brief in fixtures/ and fixtures/site/: the eight placements of one beam run, stored as boxes, with what the
code read from them while every graph was a networkx graph. The placements are stored, so a later change of the beam
does not disturb the comparison. Recorded once, on the commit before the move; run it again only when a score, a door
rule or a fixture is changed on purpose:

    python -m bench.graph_reference
"""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

from spacetope.brief import Brief, load
from spacetope.circulation import prepare
from spacetope.io.graph import graph_payload
from spacetope.placement import Placement, assembly_from_placement, topology_classes
from spacetope.score import analysis, cheap_scores, score
from spacetope.solve.grid import Box
from spacetope.solve.registry import GENERATORS
from spacetope.verify import verify

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "gates" / "graph_reference.json.gz"
BUILT = 2                         # placements per brief that are also built, scored and analysed in full
SEEDS = {"school_l_corridor": 7}  # the beam verifies this brief on some seeds only; 0 elsewhere


def paths() -> list[Path]:
    return sorted((ROOT / "fixtures").glob("*.yaml")) + sorted((ROOT / "fixtures" / "site").glob("*.yaml"))


def key(path: Path) -> str:
    return str(path.relative_to(ROOT / "fixtures").with_suffix(""))


def digest(x) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()


def read_plan(brief: Brief, pl: Placement) -> dict:
    """What is read from boxes alone."""
    ag = assembly_from_placement(brief, pl)
    return {"signature": digest(ag.signature()), "contacts": len(ag), "cheap": cheap_scores(brief, pl)}


def read_built(brief: Brief, pl: Placement) -> dict:
    """What is read from the built complex. Coordinates are left out: they belong to the kernel, not to the graph."""
    rep = verify(brief, pl)
    if not rep.ok:
        return {"ok": False}
    p = graph_payload(rep.realised)
    return {"ok": True, "score": score(rep.realised), "analysis": analysis(rep.realised),
            "payload": {"order": p["order"], "size": p["size"], "components": p["components"],
                        "contacts": digest(p["contacts"]), "doors": digest(p["doors"]), "signature": digest(p["signature"])}}


def placements(entry: dict) -> list[Placement]:
    return [{n: Box(*b) for n, b in pl.items()} for pl in entry["placements"]]


def record(path: Path) -> dict:
    brief = prepare(load(path))[0]
    pls = GENERATORS["beam"](brief, None, SEEDS.get(path.stem, 0))
    return {"placements": [{n: [b.x, b.y, b.z, b.w, b.l, b.h] for n, b in pl.items()} for pl in pls],
            "plans": [read_plan(brief, pl) for pl in pls], "built": [read_built(brief, pl) for pl in pls[:BUILT]],
            "classes": topology_classes(brief, pls)}


def main() -> None:
    ref = {}
    for p in paths():
        ref[key(p)] = r = record(p)
        print(key(p), len(r["placements"]), "placements,", sum(b["ok"] for b in r["built"]), "built,",
              len(set(r["classes"])), "classes", flush=True)
    OUT.write_bytes(gzip.compress(json.dumps(ref).encode(), mtime=0))
    print("wrote", OUT, OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
