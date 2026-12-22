"""Beam placement hashes before M18 (PLAN M18 gate line 1, alongside the scoreboard rows).

For every fixture and seeds 0-4: the SHA-256 of the placements the beam returns, in the canonical form of
`bench.beam_reference`. Kernel-free and exact, so it catches a changed placement even where the scoreboard's
rounded means would not. Run from the repo root, on the commit before M18:

    python -m bench.m18_beam_reference
"""
from __future__ import annotations

import json
from pathlib import Path

from bench.beam_reference import placement_hash
from spacetope.brief import load
from spacetope.circulation import prepare
from spacetope.solve.registry import GENERATORS

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "gates" / "m18_beam_reference.json"
SEEDS = (0, 1, 2, 3, 4)


def hashes() -> dict:
    ref = {}
    for p in sorted((ROOT / "fixtures").glob("*.yaml")):
        brief = prepare(load(p))[0]
        for seed in SEEDS:
            pls = GENERATORS["beam"](brief, None, seed)
            ref[f"{p.stem}/{seed}"] = {"sha256": placement_hash(pls), "placements": len(pls)}
        print(p.stem, flush=True)
    return ref


def main() -> None:
    OUT.write_text(json.dumps({"seeds": list(SEEDS), "fixtures": hashes()}, indent=1) + "\n")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
