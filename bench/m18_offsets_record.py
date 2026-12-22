"""Record 1,000 calls of `beam.offsets_for` with their results, before M18 changes the beam (PLAN M18 gate line 2).

The beam runs on every fixture, seed 0 (no kernel); every call is collected, then 1,000 are drawn with a fixed
seed. Run from the repo root, on the commit before M18, to write tests/gates/m18_offsets_reference.json.gz:

    python -m bench.m18_offsets_record
"""
from __future__ import annotations

import gzip
import json
import random
from pathlib import Path

from spacetope.brief import load
from spacetope.circulation import prepare
from spacetope.solve import beam
from spacetope.solve.registry import GENERATORS

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "gates" / "m18_offsets_reference.json.gz"


def box(b) -> list[int]:
    return [b.x, b.y, b.z, b.w, b.l, b.h]


def main(n: int = 1000) -> None:
    calls: list[dict] = []
    orig = beam.offsets_for

    def rec(target, other_boxes, axis, length, min_overlap, plane=None):
        out = orig(target, other_boxes, axis, length, min_overlap, plane)
        calls.append({"target": box(target), "others": [box(b) for b in other_boxes], "axis": axis, "length": length,
                      "min_overlap": min_overlap, "plane": list(plane) if plane is not None else None, "out": out})
        return out

    beam.offsets_for = rec
    try:
        for p in sorted((ROOT / "fixtures").glob("*.yaml")):
            before = len(calls)
            GENERATORS["beam"](prepare(load(p))[0], None, 0)
            print(f"{p.stem}: {len(calls) - before} calls", flush=True)
    finally:
        beam.offsets_for = orig
    pick = sorted(random.Random(0).sample(range(len(calls)), min(n, len(calls))))
    with gzip.open(OUT, "wt") as f:
        json.dump({"calls_seen": len(calls), "calls": [calls[i] for i in pick]}, f, separators=(",", ":"))
    print(f"wrote {len(pick)} of {len(calls)} calls to {OUT}")


if __name__ == "__main__":
    main()
