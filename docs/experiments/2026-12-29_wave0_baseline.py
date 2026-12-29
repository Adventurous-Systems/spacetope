"""Wave 0 baseline: how corridor-bound today's layouts are, before M30 and M31 change it (docs/M31.md, D2 and D3).
Reads the tier-0 corpus; no kernel.   PYTHONPATH=. <python> docs/experiments/2026-12-29_wave0_baseline.py [corpus.jsonl]

Read as follows, since M31's own vocabulary is not built: passable spaces are corridors, stairs and lifts; a link is a
planned door or a corridor opening; the entry is the ground-level stair, else the first corridor."""
import json, statistics as st, sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import networkx as nx
from spacetope.brief import Brief
from spacetope.doors import door_graph, plan_doors
from spacetope.learn.corpus import DEFAULT_PATH, PROGRAMMES, load
from spacetope.solve.grid import Box


def measure(row):
    b = Brief.from_dict(row["brief"]); pl = {n: Box.from_dict(x) for n, x in row["placement"].items()}
    g = door_graph(b, plan_doors(b, pl)[0], pl)
    prog = {s.name: s.program for s in b.spaces}
    rooms = [n for n in prog if prog[n] == "room"]; circ = [n for n in prog if prog[n] in ("corridor", "stair", "elevator")]
    c = g.subgraph(circ)
    entry = next((n for n in circ if prog[n] == "stair" and pl[n].z == 0), next(n for n in circ if prog[n] == "corridor"))
    d = nx.single_source_shortest_path_length(g, entry)
    levels = lambda n: max(1, round(pl[n].h / min(x.h for x in pl.values())))
    area = lambda ns: sum(pl[n].w * pl[n].l * levels(n) for n in ns)
    return row["programme"], {
        "corridor_share": sum({prog[x] for x in g[n]} & {"corridor", "stair", "elevator"} == {"corridor"} for n in rooms) / len(rooms),
        "through_rooms": sum(not any(x in circ for x in g[n]) for n in rooms) / len(rooms),
        "branching": sum(sum(1 for _ in c[n]) >= 3 for n in circ),
        "rings": c.number_of_edges() - len(circ) + nx.number_connected_components(c),
        # the same two on one level at a time: a stair and a lift between two corridors are not a ring in plan
        "branching_in_plan": sum(sum(prog[x] == "corridor" for x in c[n]) >= 3 for n in circ if prog[n] == "corridor"),
        "rings_in_plan": (lambda h: h.number_of_edges() - len(h) + nx.number_connected_components(h))(
            g.subgraph([n for n in circ if prog[n] == "corridor"])),
        "linearity": max(max(pl[n].w, pl[n].l) / min(pl[n].w, pl[n].l) for n in circ if prog[n] == "corridor"),
        "depth": st.mean(d[n] for n in rooms if n in d),
        "circulation_share": area(circ) / area(pl),
        **{f"score:{k}": v for k, v in row["scores"].items()}}


def hosts(job):
    """Host program of every attaching beam move, over the briefs of one seed."""
    from spacetope.circulation import prepare
    from spacetope.programme import sample
    from spacetope.solve.registry import GENERATORS
    name, seed = job; ders = []
    try: b = prepare(sample(name, seed)[0])[0]
    except Exception: return name, Counter()
    GENERATORS["beam"](b, None, seed, derivations=ders)
    get = lambda m, k: m[k] if isinstance(m, dict) else getattr(m, k)
    c = Counter()
    for d in ders:
        for m in [m for lv in d["levels"] for m in lv["moves"]] if "levels" in d else d["moves"]:
            h = get(m, "host")
            if h: c[b.space(h).program] += 1
    return name, c


if __name__ == "__main__":
    rows = load(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PATH); out = defaultdict(lambda: defaultdict(list))
    with ProcessPoolExecutor(8) as ex:
        for prog, m in ex.map(measure, rows, chunksize=20):
            for k, v in m.items(): out[k][prog].append(v); out[k]["all"].append(v)
        hc = defaultdict(Counter)
        for name, c in ex.map(hosts, [(p, s) for p in PROGRAMMES for s in range(12)]): hc[name] += c; hc["all"] += c
    cols = (*PROGRAMMES, "all"); print("median per layout".ljust(28), *[c[:12].rjust(13) for c in cols])
    for k in out:
        if not k.startswith("score:"): print(k.ljust(28), *[f"{st.median(out[k][c]):13.3f}" for c in cols])
    print("layouts with a branch".ljust(28), *[f"{sum(v > 0 for v in out['branching'][c]) / len(out['branching'][c]):13.1%}" for c in cols])
    print("layouts with a ring".ljust(28), *[f"{sum(v > 0 for v in out['rings'][c]) / len(out['rings'][c]):13.1%}" for c in cols])
    print("... in plan".ljust(28), *[f"{sum(v > 0 for v in out['rings_in_plan'][c]) / len(out['rings_in_plan'][c]):13.1%}" for c in cols])
    print("moves hosted by a corridor".ljust(28), *[f"{hc[c]['corridor'] / max(1, sum(hc[c].values())):13.1%}" for c in cols], f"  ({sum(hc['all'].values())} moves)")
    print("\nshare of layouts scoring 1.0")
    for k in out:
        if k.startswith("score:"): print(k[6:].ljust(28), *[f"{sum(v >= 0.9995 for v in out[k][c]) / len(out[k][c]):13.1%}" for c in cols])
