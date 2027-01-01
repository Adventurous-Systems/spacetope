"""How honest are the plans to an adjacency brief, and what shape has their circulation? (docs/M50.md)

Every engine answers the same planted briefs (`planted.plant_c`): an answer is known to exist. Usage, from the repository root:
    python bench/honesty.py out/honesty.json volume,rooms,beam,cpsat,dual [seeds: 3, or 6-8] [workers]
`rooms` is the engine (`spacetope.rooms`), the other three are the generators on their own."""
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from spacetope import planted, shape  # noqa: E402

SHAPES = ("straight", "L", "T", "tree", "ring")
RHOS = (0.3, 0.6, 0.9)
BUDGET = {"cpsat": {"time_limit": 30}, "dual": {"time_limit": 30}}


def one(job):
    eng, sh, rho, seed = job
    brief, pl = planted.plant_c(planted.PlantedCParams(shape=sh, rho=rho), seed)
    row = {"engine": eng, "planted": sh, "rho": rho, "seed": seed, "rooms": sum(s.program == "room" for s in brief.spaces)}
    t0 = time.perf_counter()
    try:
        if eng == "volume":
            from spacetope import gather
            v = planted.as_void(brief, pl)
            b = gather.build(v, seed)
            r = gather.describe(b)
            t = gather._layout.Table(b.layout, conformed=True)
            met = sum(t.touch(x, y)[0] >= 1100 for x, y in v.contacts)
            row |= {"coherence": shape.coherence(b.brief, b.layout, 1000 * gather._clear(v))}
            row |= {"asked": len(v.contacts), "met": met, "ok": r["ok"], "bad": [k for k, c in r["checks"].items() if not c["passed"]],
                    "shape": shape.of_layout(b.brief, b.layout).get(0), "share": r["scores"]["circulation_share"], "options": 1, "plan": r}
        elif eng == "rooms":
            from spacetope import rooms
            from spacetope.solve.grid import touches
            rr = [c for c in brief.contacts if c[0][0] == c[1][0] == "r"]
            found = rooms.options(brief, seed)
            row |= {"asked": len(rr), "met": 0, "ok": bool(found) and all(p.ok for p in found), "options": len(found)}
            if found:
                p = found[0]
                met = min(sum(max(touches(q.placement[a], q.placement[b], s)[0] for s in ("+x", "-x", "+y", "-y")) >= 1100 for a, b in rr) for q in found)
                row |= {"met": met, "forms": ["/".join(q.forms.values()) for q in found], "by": [q.by for q in found], "shape": p.forms.get(0), "share": p.coherence["share"],
                        "coherence": p.coherence, "plan": {n: [b.x, b.y, b.w, b.l] for n, b in p.placement.items()}}
        else:
            from spacetope.preverify import preverify
            from spacetope.solve.registry import GENERATORS
            opts = GENERATORS[eng](brief, BUDGET.get(eng), seed)
            rr = [c for c in brief.contacts if c[0][0] == c[1][0] == "r"]
            row |= {"asked": len(rr), "met": 0, "ok": False, "options": len(opts)}
            good = [o for o in opts if preverify(brief, o)[0]]
            for o in (good or opts)[:1]:
                have = {frozenset(x[:2]) for x in planted._touching_rooms(o)}
                row |= {"ok": bool(good), "met": sum(frozenset(c) in have for c in rr), "good": len(good)}
    except Exception as e:  # noqa: BLE001 a refusal is a result here
        row |= {"ok": False, "met": 0, "why": f"{type(e).__name__}: {e}"[:160]}
    row["s"] = round(time.perf_counter() - t0, 1)
    return row


def main():
    out, engines = Path(sys.argv[1]), sys.argv[2].split(",")
    a, _, z = (sys.argv[3] if len(sys.argv) > 3 else "1").partition("-")
    seeds, workers = range(int(a), int(z) + 1) if z else range(int(a)), int(sys.argv[4]) if len(sys.argv) > 4 else 6
    jobs = [(e, sh, rho, s) for e in engines for s in seeds for sh in SHAPES for rho in RHOS]
    rows = []
    with ProcessPoolExecutor(workers) as pool:
        for f in as_completed([pool.submit(one, j) for j in jobs]):
            rows.append(f.result())
            print({k: v for k, v in rows[-1].items() if k != "plan"}, flush=True)
            out.write_text(json.dumps(sorted(rows, key=lambda r: (r["engine"], r["planted"], r["rho"], r["seed"]))))


if __name__ == "__main__":
    main()
