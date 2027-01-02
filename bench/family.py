"""How many different buildings does one brief give, and of what forms? Every option is built in topologic. (docs/M50.md)

Usage, from the repository root:  python bench/family.py out/family.json planted|sets|volume|rooms-planted|rooms-fixtures [workers] [seed]
`rooms-planted`: the planted briefs without their corridors, so that the form is open, for the engine of boxes; `rooms-fixtures`: `fixtures/*.yaml`."""
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from spacetope import cells, gather, planted, volume  # noqa: E402
from spacetope.brief import Brief  # noqa: E402
from spacetope.circulation import door_spec  # noqa: E402
from spacetope.layout import Table  # noqa: E402

LARGE = ("small_hospital", "school_three_levels", "site_small_hospital", "site_school_three_levels")


def without_corridors(brief):
    """The same rooms and the contacts between them; nothing is said about circulation."""
    keep = [s for s in brief.spaces if s.program != "corridor"]
    names = {s.name for s in keep}
    return replace(brief, spaces=keep, contacts=[c for c in brief.contacts if set(c) <= names])


def briefs(what, seed=0):
    if what == "rooms-planted":
        for sh in ("straight", "L", "T", "tree", "ring"):
            for rho in (0.3, 0.6, 0.9):
                yield without_corridors(planted.plant_c(planted.PlantedCParams(shape=sh, rho=rho), seed)[0])
    elif what == "rooms-fixtures":
        for p in sorted(Path("fixtures").glob("*.yaml")):
            if p.stem not in LARGE:
                yield Brief.from_path(p)
    elif what == "planted":
        for sh in ("straight", "L", "T", "tree", "ring"):
            for rho in (0.3, 0.6, 0.9):
                yield planted.as_void(*planted.plant_c(planted.PlantedCParams(shape=sh, rho=rho), 0))
    else:
        for p in sorted(Path("fixtures", what).glob("*.yaml")):
            if p.stem not in LARGE:
                yield volume.from_brief(Brief.from_path(p))


def one(b, workers=1):
    t0 = time.perf_counter()
    try:
        found = gather.options(b, 0, 6, workers=workers)
    except Exception as e:  # noqa: BLE001 a refusal is a result here
        return {"brief": b.name, "why": f"{type(e).__name__}: {e}"[:200], "options": []}
    out = []
    asked = [c for c in gather.let_go(b).contacts]
    for x in found:
        r, t = gather.describe(x), Table(x.layout, conformed=True)
        out.append({"ok": r["ok"], "forms": list(r["forms"].values()), "coherence": r["coherence"], "asked": len(asked), "met": sum(t.touch(*c)[0] >= 1100 for c in asked), "behind": len(r["behind"]),
                    "affinity": (r.get("affinity") or {}).get("score"), "failed": [k for k, c in r["checks"].items() if not c["passed"]], "kernel": cells.verify_layout(x.brief, x.layout).ok if r["ok"] else None, "plan": r})
    return {"brief": b.name, "s": round(time.perf_counter() - t0, 1), "options": out}


def one_rooms(job):
    from spacetope.pipeline import generate_forms
    from spacetope.solve.grid import touches
    b, seed = job
    t0 = time.perf_counter()
    try:
        found, *_ = generate_forms(b, seed)
    except Exception as e:  # noqa: BLE001
        return {"brief": b.name, "why": f"{type(e).__name__}: {e}"[:200], "options": []}
    names = {s.name for s in b.spaces if s.program != "corridor"}
    door = door_spec(b)
    need = round(1000 * (door["room"]["w"] + 2 * door["jamb"]))
    asked = [c for c in b.contacts if set(c) <= names]
    wall = lambda o, x, y: max(touches(o.placement[x], o.placement[y], s)[0] for s in ("+x", "-x", "+y", "-y"))  # noqa: E731
    return {"brief": b.name, "s": round(time.perf_counter() - t0, 1), "options": [
        {"ok": o.ok, "forms": list(o.analysis["forms"].values()), "coherence": o.analysis["coherence"], "asked": len(asked), "met": sum(wall(o, *c) >= need for c in asked), "by": o.generator,
         "failed": [] if o.ok else [str(o.report.to_dict())[:200]], "kernel": o.ok, "plan": {n: [q.x, q.y, q.z, q.w, q.l, q.h] for n, q in o.placement.items()}} for o in found]}


def main():
    out = Path(sys.argv[1])
    rows = []
    what, workers, seed = sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 6, int(sys.argv[4]) if len(sys.argv) > 4 else 0
    jobs = list(briefs(what, seed))
    with ProcessPoolExecutor(workers) as pool:          # `rooms`: briefs side by side, one processor each. `volume`: one brief after another, its searches side by side, so the time is what an architect waits
        for r in pool.map(one_rooms, [(b, seed) for b in jobs]) if what.startswith("rooms") else (one(b, workers) for b in jobs):
            rows.append(r)
            os = r["options"]
            print(f"{r['brief']:32}", r.get("s"), "s", sum(o["ok"] for o in os), "options", ["/".join(o["forms"]) for o in os], "contacts", [f"{o['met']}/{o['asked']}" for o in os][:1],
                  "share", [round(o["coherence"]["share"], 2) for o in os], "failed", [o["failed"] for o in os if not o["ok"]], "behind another", [o.get("behind", 0) for o in os], "kernel wrong", sum(o["kernel"] is False for o in os), r.get("why", ""), flush=True)
            out.write_text(json.dumps(rows))


if __name__ == "__main__":
    main()
