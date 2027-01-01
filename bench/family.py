"""How many different buildings does one brief give, and of what forms? Every option is built in topologic. (docs/M50.md)

Usage, from the repository root:  python bench/family.py out/family.json planted|sets|volume [workers]"""
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from spacetope import cells, gather, planted, volume  # noqa: E402
from spacetope.brief import Brief  # noqa: E402
from spacetope.layout import Table  # noqa: E402

LARGE = ("small_hospital", "school_three_levels", "site_small_hospital", "site_school_three_levels")


def briefs(what):
    if what == "planted":
        for sh in ("straight", "L", "T", "tree", "ring"):
            for rho in (0.3, 0.6, 0.9):
                yield planted.as_void(*planted.plant_c(planted.PlantedCParams(shape=sh, rho=rho), 0))
    else:
        for p in sorted(Path("fixtures", what).glob("*.yaml")):
            if p.stem not in LARGE:
                yield volume.from_brief(Brief.from_path(p))


def one(b):
    t0 = time.perf_counter()
    try:
        found = gather.options(b, 0, 6)
    except Exception as e:  # noqa: BLE001 a refusal is a result here
        return {"brief": b.name, "why": f"{type(e).__name__}: {e}"[:200], "options": []}
    out = []
    asked = [c for c in gather.let_go(b).contacts]
    for x in found:
        r, t = gather.describe(x), Table(x.layout, conformed=True)
        out.append({"ok": r["ok"], "forms": list(r["forms"].values()), "coherence": r["coherence"], "asked": len(asked), "met": sum(t.touch(*c)[0] >= 1100 for c in asked),
                    "affinity": (r.get("affinity") or {}).get("score"), "failed": [k for k, c in r["checks"].items() if not c["passed"]], "kernel": cells.verify_layout(x.brief, x.layout).ok if r["ok"] else None, "plan": r})
    return {"brief": b.name, "s": round(time.perf_counter() - t0, 1), "options": out}


def main():
    out = Path(sys.argv[1])
    rows = []
    with ProcessPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 6) as pool:
        for r in pool.map(one, list(briefs(sys.argv[2]))):
            rows.append(r)
            os = r["options"]
            print(f"{r['brief']:32}", r.get("s"), "s", sum(o["ok"] for o in os), "options", ["/".join(o["forms"]) for o in os], "contacts", [f"{o['met']}/{o['asked']}" for o in os][:1],
                  "share", [round(o["coherence"]["share"], 2) for o in os], "failed", [o["failed"] for o in os if not o["ok"]], "kernel wrong", sum(o["kernel"] is False for o in os), r.get("why", ""), flush=True)
            out.write_text(json.dumps(rows))


if __name__ == "__main__":
    main()
