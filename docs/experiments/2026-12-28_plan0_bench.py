"""PLAN0 step 0.6: the same placements realised and verified on two environments.
Run from the repository root with each interpreter:  PYTHONPATH=. <python> docs/experiments/2026-12-28_plan0_bench.py out.json"""
import json, sys, time
import topologicpy
from spacetope.brief import load
from spacetope.circulation import prepare
from spacetope.solve.registry import GENERATORS
from spacetope.pipeline import evaluate_placements

FIXTURES = ("three_rooms", "eight_rooms_corridor", "two_levels_stair", "clinic", "apartments_four_levels", "office_30")
rows = {}
for fx in FIXTURES:
    brief = load(f"fixtures/{fx}.yaml")
    if not brief.expanded:
        brief, _ = prepare(brief)
    placements = GENERATORS["beam"](brief, {"k": 4}, 0)[:4]
    t0 = time.perf_counter()
    opts = evaluate_placements(brief, placements, "beam", 0)
    dt = time.perf_counter() - t0
    rows[fx] = {"spaces": len(brief.spaces), "options": len(opts), "verified": sum(o.ok for o in opts),
                "seconds_per_option": round(dt / max(1, len(opts)), 3),
                "build_seconds": [round(o.realised.build_seconds, 3) if o.realised else None for o in opts],
                "signatures": [[list(s) for s in o.signature] for o in opts],
                "scores": [{k: round(v, 6) for k, v in o.scores.items()} for o in opts],
                "failed": [{k: d for k, (p, d) in o.report.checks.items() if not p} for o in opts]}
    print(fx, rows[fx]["spaces"], "spaces:", rows[fx]["verified"], "of", rows[fx]["options"], "verified,",
          rows[fx]["seconds_per_option"], "s per option")
json.dump({"topologicpy": topologicpy.__version__, "rows": rows}, open(sys.argv[1], "w"), indent=1)
