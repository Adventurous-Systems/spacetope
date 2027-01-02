"""Larger and fuller: buildings of one to three storeys with 25 to 60 rooms, in a void they nearly fill (docs/M50.md E).

Usage, from the repository root:
    python bench/larger.py out/larger.json volume,rooms [sizes: 2x14,3x14,3x20,1x25,1x40] [seeds: 0, or 6-7] [slack: 0.05] [workers]
A size is storeys x rooms on each. Every brief is planted (`planted.plant_d`, one storey: `plant_c`), so an answer is known to exist; neither engine is told the corridors nor who is on
which storey. `volume` gets the outline of the planted building, larger by `slack` in both directions; `volume-one` stops at the first building that passes (`gather.build`).
Every option is built in topologic."""
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from spacetope import cells, gather, planted  # noqa: E402
from spacetope.layout import Table  # noqa: E402

SHAPES = ("L", "tree", "straight")
RHO = 0.6
WALL = 1100             # mm two spaces that must touch share at least: a door and its jambs


def brief_of(size, sh, seed):
    n, rooms = size
    if n == 1:
        b, pl = planted.plant_c(planted.PlantedCParams(shape=sh, rooms=rooms, rho=RHO), seed)
        names = {s.name for s in b.spaces if s.program != "corridor"}
        return replace(b, spaces=[s for s in b.spaces if s.name in names], contacts=[c for c in b.contacts if set(c) <= names]), pl
    return planted.plant_d(planted.PlantedDParams(shape=sh, rooms=rooms, levels=n, rho=RHO), seed)


def volume(b, pl, seed, slack, workers, one):
    v = planted.as_void(b, pl, slack, True)
    found = [gather.build(v, seed, workers=workers)] if one else gather.options(v, seed, 6, workers=workers)
    for x in found:
        r, t = gather.describe(x), Table(x.layout, conformed=True)
        yield {"ok": r["ok"], "forms": list(r["forms"].values()), "share": r["coherence"]["share"], "met": sum(t.touch(*c)[0] >= WALL for c in v.contacts), "behind": len(r["behind"]),
               "failed": {k: c["detail"] for k, c in r["checks"].items() if not c["passed"]}, "kernel": cells.verify_layout(x.brief, x.layout).ok if r["ok"] else None, "plan": r}


def rooms(b, seed, workers):
    from spacetope.pipeline import generate_forms
    from spacetope.solve.grid import touches
    for o in generate_forms(b, seed, workers=workers)[0]:
        wall = lambda x, y: max(touches(o.placement[x], o.placement[y], s)[0] for s in ("+x", "-x", "+y", "-y"))  # noqa: B023, E731
        yield {"ok": o.ok, "forms": list(o.analysis["forms"].values()), "share": o.analysis["coherence"]["share"], "met": sum(wall(*c) >= WALL for c in b.contacts), "by": o.generator,
               "failed": {} if o.ok else o.report.to_dict(), "kernel": o.ok, "plan": {n: [q.x, q.y, q.z, q.w, q.l, q.h] for n, q in o.placement.items()}}


def main():
    arg = lambda i, d: sys.argv[i] if len(sys.argv) > i else d  # noqa: E731
    out, engines = Path(sys.argv[1]), sys.argv[2].split(",")
    sizes = [tuple(map(int, z.split("x"))) for z in arg(3, "2x14,3x14,3x20,1x25,1x40").split(",")]
    a, _, z = arg(4, "0").partition("-")
    slack, workers = float(arg(5, "0.05")), int(arg(6, "9"))
    rows = []
    for eng in engines:
        for size in sizes:
            for seed in range(int(a), int(z or a) + 1):
                for sh in SHAPES:
                    b, pl = brief_of(size, sh, seed)
                    t0, why = time.perf_counter(), ""
                    try:
                        found = list(rooms(b, seed, workers) if eng == "rooms" else volume(b, pl, seed, slack, workers, eng == "volume-one"))
                    except Exception as e:  # noqa: BLE001 a refusal is a result here
                        found, why = [], f"{type(e).__name__}: {e}"[:160]
                    rows.append({"engine": eng, "size": size, "shape": sh, "seed": seed, "slack": slack, "rooms": sum(s.program == "room" for s in b.spaces), "asked": len(b.contacts),
                                 "s": round(time.perf_counter() - t0, 1), "options": found, "why": why})
                    print(f"{eng} {size[0]}x{size[1]} {sh} s{seed}: {rows[-1]['rooms']} rooms, {sum(o['ok'] for o in found)} plans in {rows[-1]['s']} s", ["/".join(o["forms"]) for o in found],
                          "contacts", [o["met"] for o in found], "of", len(b.contacts), "share", [round(o["share"], 2) for o in found], "behind another", [o.get("behind", 0) for o in found], "failed", [o["failed"] for o in found if not o["ok"]],
                          "kernel wrong", sum(o["kernel"] is False for o in found), why, flush=True)
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_text(json.dumps(rows))


if __name__ == "__main__":
    main()
