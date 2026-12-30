"""Scoreboard: run every registered generator on every fixture over fixed seeds.

Usage: python bench.py [--out bench/scoreboard.csv] [--fixtures three_rooms ... | all] [--generators beam ...]
                       [--seeds 0-4] [--params-json '{"beam": {"redim": false}}'] [--deterministic]
                       [--per-option CSV] [--save-placements DIR] [--resume]
       python bench.py --trace DIR [--fixtures ...]   # beam derivations, DIR/<fixture>_<seed>.jsonl (M18)
Generators register themselves in spacetope.solve.registry (M2+). M0 writes the header only.
Rows are written as each (generator, fixture, seed) finishes, so a stopped run loses at most one of them; `--resume`
skips what the file already has, and without it the files start empty. `bench/validate.py` reads the saved placements.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import subprocess
import time
from pathlib import Path

COLUMNS = ["generator", "fixture", "seed", "options", "verified", "distinct", "distinct_topologies", "adjacency", "deviation",
           "compactness", "circulation", "stacking", "vertical", "envelope_fit", "daylight", "affinity", "t_gen", "t_realise"]
RUN_COLUMNS = ["git_commit", "machine"]           # which code and which kind of computer; never the computer's name
METRICS = ["adjacency", "deviation", "compactness", "circulation", "stacking", "vertical", "envelope_fit", "daylight", "affinity"]
OPTION_COLUMNS = ["generator", "fixture", "seed", "option", "placement_hash", "preverified", "verified", "failed_checks", *METRICS,
                  "topology_class", "touching_pairs", "required_pairs", "unwished_room_room", *RUN_COLUMNS]
SEEDS = (0, 1, 2, 3, 4)
FIXTURES = ("three_rooms", "eight_rooms_corridor", "two_levels_stair")


def registry() -> dict:
    try:
        from spacetope.solve.registry import GENERATORS
        return GENERATORS
    except ImportError:
        return {}


# Fixed budgets so the scoreboard compares quality at equal cost; gates use their own budgets.
BENCH_PARAMS = {"cpsat": {"time_limit": 20.0, "per_solve_max": 5.0}, "dual": {"time_limit": 20.0}}


def git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""


def placement_hash(pl) -> str:
    text = ";".join(f"{n}:{b.x},{b.y},{b.z},{b.w},{b.l},{b.h}" for n, b in sorted(pl.items()))
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def contact_counts(brief, pl) -> tuple[int, int, int]:
    """(touching pairs, required pairs, room-to-room pairs nobody asked for) on the boxes."""
    from spacetope.preverify import SIDES
    from spacetope.solve.grid import contact_area
    names = list(pl)
    req = brief.required_pairs()
    touching = {frozenset((a, b)) for i, a in enumerate(names) for b in names[i + 1:]
                if any(contact_area(pl[a], pl[b], s) > 0 for s in SIDES)}
    rooms = {n for n in names if brief.space(n).program == "room"}
    unwished_rr = [p for p in touching if p <= rooms and p not in req]
    return len(touching), len(req), len(unwished_rr)


def option_rows(brief, options, gname: str, fx: str, seed: int) -> list[dict]:
    from spacetope.pipeline import topology_classes
    from spacetope.score import cheap_scores
    from spacetope.verify import preverify
    classes = topology_classes(brief, [o.placement for o in options]) if options else []
    rows = []
    for i, (o, cls) in enumerate(zip(options, classes)):
        sc = cheap_scores(brief, o.placement)
        touch, req, unwished = contact_counts(brief, o.placement)
        rows.append({"generator": gname, "fixture": fx, "seed": seed, "option": i,
                     "placement_hash": placement_hash(o.placement),
                     "preverified": preverify(brief, o.placement)[0], "verified": o.ok,
                     "failed_checks": " ".join(k for k, (p, _) in o.report.checks.items() if not p),
                     **{m: round(sc.get(m, 0.0), 4) for m in METRICS},
                     "topology_class": cls, "touching_pairs": touch, "required_pairs": req,
                     "unwished_room_room": unwished})
    return rows


class StreamCsv:
    """Append rows as they come; without `resume` the file starts empty."""

    def __init__(self, path: Path, columns: list[str], resume: bool):
        path.parent.mkdir(parents=True, exist_ok=True)
        if not resume:
            path.unlink(missing_ok=True)
        self.columns = columns
        new = not path.exists() or path.stat().st_size == 0
        self.f = path.open("a", newline="")
        self.w = csv.DictWriter(self.f, fieldnames=columns)
        if new:
            self.w.writeheader()
            self.f.flush()

    def write(self, row: dict) -> None:
        self.w.writerow({k: row.get(k, "") for k in self.columns})
        self.f.flush()


def done_cells(path: Path) -> set[tuple[str, str, str]]:
    if not path.exists():
        return set()
    with path.open() as f:
        return {(r["generator"], r["fixture"], r["seed"]) for r in csv.DictReader(f)}


def run(out: Path | None, fixtures: tuple[str, ...], generators: dict, seeds=SEEDS, params_json: dict | None = None,
        per_option: Path | None = None, save_placements: Path | None = None, resume: bool = False,
        deterministic: bool = False) -> list[dict]:
    """The rows of this run. Each is also written to `out` as it comes, unless `out` is None."""
    from spacetope.brief import load
    from spacetope.circulation import prepare
    from spacetope.pipeline import generate, summarise
    from spacetope.placement import save_placement

    run_info = {"git_commit": git_commit(), "machine": f"{platform.system()} {platform.machine()}"}
    skip = done_cells(out) if resume and out else set()
    board = StreamCsv(out, COLUMNS + RUN_COLUMNS, resume) if out else None
    options_csv = StreamCsv(per_option, OPTION_COLUMNS, resume) if per_option else None
    rows = []
    for gname, gen in generators.items():
        params = {**BENCH_PARAMS.get(gname, {}), **(params_json or {}).get(gname, {})}
        if deterministic and gname == "cpsat":
            params.update(deterministic=True, workers=1)
        for fx in fixtures:
            brief, _ = prepare(load(Path("fixtures") / f"{fx}.yaml"))
            for seed in seeds:
                if (gname, fx, str(seed)) in skip:
                    continue
                try:
                    options, t_gen, t_real = generate(gen, brief, seed, dict(params) or None, gname)
                    row = summarise(brief, options, t_gen, t_real)
                except Exception as e:  # noqa: BLE001  (e.g. GeneratorUnsupported: single-level generator, multi-level brief)
                    print(f"  {gname:8s} {fx:22s} seed {seed}: skipped ({type(e).__name__}: {str(e)[:60]})", flush=True)
                    continue
                rows.append({"generator": gname, "fixture": fx, "seed": seed, **row})
                if options_csv:
                    for o in option_rows(brief, options, gname, fx, seed):
                        options_csv.write({**o, **run_info})
                if save_placements:
                    folder = save_placements / gname / fx
                    folder.mkdir(parents=True, exist_ok=True)
                    for i, o in enumerate(options):
                        p = folder / f"seed{seed}_opt{i}.json"
                        save_placement(o.placement, p, brief_name=brief.name)
                        p.write_text(json.dumps({**json.loads(p.read_text()), "fixture": fx, "generator": gname, "seed": seed,
                                                 "option": i, "verified": o.ok, "commit": run_info["git_commit"]}, indent=2))
                if board:                        # last, so that a row in the scoreboard means its other files are written
                    board.write({**rows[-1], **run_info})
                print(f"  {gname:8s} {fx:22s} seed {seed}: verified {row['verified']}/{row['options']} distinct {row['distinct']} adj {row['adjacency']} dev {row['deviation']} t {row['t_gen']}+{row['t_realise']}s", flush=True)
    return rows


def trace(out_dir: Path, fixtures: tuple[str, ...], seeds=SEEDS) -> int:
    """M18: one JSON line per beam option, its derivation (`beam.derivation_entry`), with moves as dicts."""
    from spacetope.brief import load
    from spacetope.circulation import prepare
    from spacetope.solve.registry import GENERATORS

    out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for fx in fixtures:
        brief = prepare(load(Path("fixtures") / f"{fx}.yaml"))[0]
        for seed in seeds:
            ders: list = []
            GENERATORS["beam"](brief, None, seed, derivations=ders)
            with (out_dir / f"{fx}_{seed}.jsonl").open("w") as f:
                for d in ders:
                    d = {**d, "levels": [{**lv, "moves": [m.to_dict() for m in lv["moves"]]} for lv in d["levels"]]}
                    f.write(json.dumps(d, separators=(",", ":")) + "\n")
            n += len(ders)
            print(f"  trace {fx:22s} seed {seed}: {len(ders)} derivations", flush=True)
    return n


def write(out: Path, rows: list[dict]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in COLUMNS})


def parse_seeds(text: str) -> tuple[int, ...]:
    out: list[int] = []
    for part in text.replace(",", " ").split():
        if "-" in part[1:]:
            lo, hi = part.split("-", 1)
            out.extend(range(int(lo), int(hi) + 1))
        else:
            out.append(int(part))
    return tuple(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="bench/scoreboard.csv")
    ap.add_argument("--fixtures", nargs="*", default=list(FIXTURES))
    ap.add_argument("--generators", nargs="*", default=None)
    ap.add_argument("--trace", metavar="DIR", help="write beam derivations instead of the scoreboard (M18)")
    ap.add_argument("--seeds", default="0-4", help="e.g. '0-4' or '0 1 7'")
    ap.add_argument("--params-json", help='generator parameters, keyed by generator: \'{"beam": {"redim": false}}\'')
    ap.add_argument("--per-option", type=Path, help="write one CSV row per option to this path")
    ap.add_argument("--save-placements", type=Path, help="write every placement as JSON under this directory")
    ap.add_argument("--resume", action="store_true", help="skip what --out already has")
    ap.add_argument("--deterministic", action="store_true", help="cpsat: one worker and a deterministic budget")
    args = ap.parse_args()
    fixtures = tuple(sorted(p.stem for p in Path("fixtures").glob("*.yaml"))) if args.fixtures == ["all"] else tuple(args.fixtures)
    seeds = parse_seeds(args.seeds)
    if args.trace:
        t0 = time.time()
        n = trace(Path(args.trace), fixtures, seeds)
        print(f"wrote {n} derivations to {args.trace} in {time.time() - t0:.1f}s")
        return
    gens = registry()
    if args.generators:
        gens = {k: v for k, v in gens.items() if k in args.generators}
    t0 = time.time()
    rows = run(Path(args.out), fixtures, gens, seeds, json.loads(args.params_json) if args.params_json else None,
               args.per_option, args.save_placements, args.resume, args.deterministic) if gens else []
    print(f"wrote {len(rows)} rows to {args.out} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
