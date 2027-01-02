"""spacetope CLI. M1: realise a placement, verify, score, render."""
from __future__ import annotations

import argparse
import contextlib
import json
import sys

import yaml

from .brief import Brief, load
from .contract import CONTRACT, EXIT_CODES, ContractError
from .coverage import limit_mm2
from .placement import check_complete, load_placement

DEFAULT_K = 8  # options a generator looks for when nobody says (`k` in the beam, cpsat and dual parameters)
DETERMINISTIC_HELP = ("the same options, coordinate for coordinate, on every run of the same brief, seed and versions on one machine, "
                      "also while the machine is busy (measured; other processors are not). Only cpsat needs it: it then uses one "
                      "worker and counts its budget in work, not seconds, which took 0.6 to 2.9 times as long as the default 8 "
                      "workers on six fixtures and may find fewer options in the budget")
_stdout = sys.stdout  # the real stdout; while a command runs, library messages go to stderr instead


def emit(obj) -> None:
    """Write a command's JSON result: the only thing a command puts on stdout (STATUS §2.6, fix 2)."""
    _stdout.write(json.dumps(obj, indent=1) + "\n")
    _stdout.flush()


def _invalid(problems) -> ContractError:
    """The error for a brief that loads but does not validate."""
    return ContractError("invalid_brief", [p.message for p in problems if p.severity == "error"], [p.to_dict() for p in problems])


def _load(path: str, prepared: bool = True) -> Brief:
    """The brief, expanded and validated unless `prepared` is False. Every way it can fail is an `invalid_brief`."""
    from .circulation import BriefInvalid, prepare
    try:
        brief = load(path)
        return prepare(brief)[0] if prepared else brief
    except BriefInvalid as e:
        raise _invalid(e.problems) from e
    except OSError as e:
        raise ContractError("invalid_brief", [f"cannot read the brief {path}: {e.strerror or e}"]) from e
    except yaml.YAMLError as e:
        raise ContractError("invalid_brief", [f"the brief is not valid YAML: {' '.join(str(e).split())}"]) from e
    except KeyError as e:
        raise ContractError("invalid_brief", [f"the brief misses the key {e}"]) from e
    except (ValueError, TypeError, AttributeError, IndexError) as e:   # BriefError and JSONDecodeError are ValueErrors
        raise ContractError("invalid_brief", [f"the brief cannot be read: {e}"]) from e


def _placement(path: str, brief: Brief) -> dict:
    """A placement file that places exactly the brief's spaces."""
    try:
        placement = load_placement(path)
        check_complete(brief, placement)
    except KeyError as e:
        raise ContractError("unsupported", [f"cannot use the placement {path}: it misses the key {e}"]) from e
    except (OSError, ValueError, TypeError, AttributeError) as e:
        raise ContractError("unsupported", [f"cannot use the placement {path}: {e}"]) from e
    return placement


def _params(text: str | None) -> dict | None:
    if not text:
        return None
    try:
        params = json.loads(text)
    except ValueError as e:
        raise ContractError("unsupported", [f"--params is not valid JSON: {e}"]) from e
    if not isinstance(params, dict):
        raise ContractError("unsupported", ["--params must be a JSON object"])
    return params


def cmd_realise(args) -> int:
    from .score import score
    from .verify import verify
    brief = _load(args.brief)  # the placement names the expanded spaces (review 2026-09-13, #10)
    placement = _placement(args.placement, brief)
    rep = verify(brief, placement)
    out = {"verify": rep.to_dict()}
    if rep.ok and rep.realised is not None:
        out["scores"] = score(rep.realised)
        if args.html:
            from .viz.plotly import write_html
            out["html"] = str(write_html(rep.realised, args.html))
        if args.save:
            from .io.brep import save
            from .io.graph import graph_payload, save_graph
            paths = save(rep.realised, args.save)
            save_graph(graph_payload(rep.realised), str(args.save) + ".graph.json")
            out["saved"] = {k: str(v) for k, v in paths.items()}
    emit(out)
    return 0 if rep.ok else 1


def cmd_affinity(args) -> int:
    """Measure the brief's affinities on a placement; prints the same report the option card shows."""
    from .affinity import measure
    brief = _load(args.brief)
    emit(measure(brief, _placement(args.placement, brief)))
    return 0


def _generate_params(args) -> dict | None:
    """--params with --options and --deterministic folded in; a value written in --params wins."""
    params = _params(args.params)
    extra: dict = {}
    if args.options and args.generator not in ("treemap", "forms"):    # treemap makes one option and has no `k`; forms is asked for N
        extra["k"] = max(DEFAULT_K, args.options)              # never a smaller search: N options are the best N of it
    if args.deterministic and args.generator == "cpsat":       # the others are deterministic as they are
        extra.update(deterministic=True, workers=1)
    return {**extra, **(params or {})} if extra else params


def _nothing_verified(options: list, info: dict, brief: Brief, args) -> ContractError:
    """Why a run has no option to show: proven impossible, out of time, or searched without finding one."""
    if options:
        fails = [f"{name}: {detail}" for name, (ok, detail) in options[0].report.checks.items() if not ok]
        return ContractError("not_found", [f"{len(options)} layouts were made and none passes every check; the first fails " + "; ".join(fails)])
    if info.get("status") == "INFEASIBLE":
        messages = [f"cpsat proved that no layout meets this brief with the spaces on the levels it chose (seed {args.seed})"]
        if limit_mm2(brief) is not None:
            messages.append("it counts site coverage with a safe bound, so a layout just under coverage_max may still exist")
        return ContractError("infeasible", messages)
    if info.get("status") == "UNKNOWN":
        return ContractError("timeout", ["cpsat ran out of its time limit before it found a layout or proved there is none"])
    return ContractError("not_found", [f"{args.generator} finished without finding a layout"])


def cmd_generate(args) -> int:
    """Generate, verify, score and rank options; write a JSON index plus optional HTML/BREP per option."""
    from functools import partial
    from pathlib import Path
    import os
    from .pipeline import generate, generate_forms, rank
    from .solve.registry import GENERATORS
    from .circulation import BriefInvalid
    from .solve.registry import GeneratorUnsupported
    from . import kernel
    brief = _load(args.brief)
    if args.generator == "forms":           # as written: every form makes its own corridors
        brief = _load(args.brief, prepared=False)
    params = _generate_params(args)
    info: dict = {}
    gen = GENERATORS.get(args.generator)
    if args.generator == "cpsat":
        gen = partial(gen, info=info)
    try:
        if args.generator == "forms":       # several forms of circulation, the most coherent of each first (M50 C)
            options, t_gen, t_real = generate_forms(brief, args.seed, args.options or 6, max(1, (os.cpu_count() or 2) - 2), **(params or {}))
        else:
            options, t_gen, t_real = generate(gen, brief, args.seed, params, args.generator)
    except BriefInvalid as e:
        raise _invalid(e.problems) from e
    except GeneratorUnsupported as e:
        raise ContractError("unsupported", [str(e)]) from e
    ranked = options if args.generator == "forms" else rank(options)[:args.options]
    out_dir = Path(args.out) if args.out else None
    index = {"contract": CONTRACT, "brief": brief.name, "generator": args.generator, "seed": args.seed, "t_gen": round(t_gen, 3),
             "t_realise": round(t_real, 3), "kernel": kernel.active(), "options": []}
    for i, o in enumerate(ranked):
        entry = o.to_dict()
        entry["rank"] = i
        if out_dir and o.ok and o.realised is not None:
            out_dir.mkdir(parents=True, exist_ok=True)
            stem = out_dir / f"option_{i:02d}"
            if args.html:
                from .viz.plotly import write_html
                entry["html"] = str(write_html(o.realised, stem.with_suffix(".html")))
            if args.save:
                from .io.brep import save
                from .io.graph import graph_payload, save_graph
                entry["saved"] = {k: str(v) for k, v in save(o.realised, stem).items()}
                save_graph(graph_payload(o.realised), str(stem) + ".graph.json")
        index["options"].append(entry)
    text = json.dumps(index, indent=1)
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "options.json").write_text(text)
    summary = [{k: e[k] for k in ("rank", "ok", "scores")} | ({"forms": e["analysis"]["forms"]} if "forms" in e["analysis"] else {}) for e in index["options"]]
    result = {"contract": CONTRACT, "brief": brief.name, "generator": args.generator, "seed": args.seed, "t_gen": index["t_gen"],
              "t_realise": index["t_realise"], "options": summary, "out": str(out_dir) if out_dir else None}
    if any(o.ok for o in options):
        emit(result)
        return 0
    err = _nothing_verified(ranked, info, brief, args)
    emit({**result, "error": err.to_dict()})
    return err.exit_code


def cmd_floors(args) -> int:
    """How many floors does this brief need? Bounds, then verified options per candidate count (M8)."""
    from .circulation import BriefInvalid
    from .floors import search
    from .pipeline import rank
    from .solve.registry import GENERATORS
    brief = _load(args.brief, prepared=False)     # each candidate count is expanded and validated on its own
    if any(s.is_tall for s in brief.spaces):
        raise ContractError("unsupported", ["a space names the levels it stands on (serves), so the number of floors is not open"])
    try:
        b, results = search(brief, GENERATORS[args.generator], seed=args.seed, keep=args.keep, most=args.most)
    except BriefInvalid as e:
        raise _invalid(e.problems) from e
    out = {"brief": brief.name, "level_height": b.level_height, "footprint": b.footprint,
           "areas": {"rooms": round(b.areas.rooms, 1), "corridor": round(b.areas.corridor, 1), "shafts": round(b.areas.shafts, 1)},
           "bounds": {"min": b.min_levels, "max": b.max_levels, "feasible": b.feasible, "reason": b.reason},
           "candidates": []}
    for r in results:
        best = rank(r.verified)[:1]
        out["candidates"].append({
            "levels": r.levels, "options": len(r.options), "verified": len(r.verified),
            "t_gen": round(r.t_gen, 2), "t_build": round(r.t_build, 2),
            "best_scores": best[0].scores if best else None,
        })
    if b.feasible and any(c["verified"] for c in out["candidates"]):
        emit(out)
        return 0
    err = (ContractError("infeasible", [b.reason or "no number of floors fits this brief"]) if not b.feasible else
           ContractError("not_found", [r.reason for r in results if r.reason] or ["no floor count was tried"]))
    emit({**out, "error": err.to_dict()})
    return err.exit_code


def cmd_export(args) -> int:
    """OBJ and/or JSON of a realised complex, from a saved option stem or from a brief + placement."""
    from .io.mesh import write_json, write_obj, write_obj_per_space
    if not (args.obj or args.json or args.per_space):
        raise ContractError("unsupported", ["give --obj, --per-space and/or --json"])
    if args.stem:
        from .io.brep import load as load_realised
        r = load_realised(args.stem)
    else:
        if not (args.brief and args.placement):
            raise ContractError("unsupported", ["give --stem, or --brief and --placement"])
        brief = _load(args.brief)
        from .realise import RealiseError, realise
        try:
            r = realise(brief, _placement(args.placement, brief))
        except RealiseError as e:
            raise ContractError("unsupported", [f"the placement cannot be built: {e}"]) from e
    out = {}
    if args.obj:
        out["obj"] = str(write_obj(r, args.obj))
    if args.per_space:
        out["per_space"] = str(write_obj_per_space(r, args.per_space))
    if args.json:
        out["json"] = str(write_json(r, args.json))
    emit({"brief": r.brief.name, "cells": r.n_cells, "doors": len(r.doors), **out})
    return 0


def _seed_range(spec: str) -> list[int]:
    """`7`, `0-99`, or `1,4,9`."""
    out: list[int] = []
    for part in str(spec).split(","):
        if "-" in part:
            lo, hi = part.split("-", 1)
            out.extend(range(int(lo), int(hi) + 1))
        else:
            out.append(int(part))
    return out


def cmd_programme(args) -> int:
    """Draw briefs from a programme: write them out, perturb them, or turn them into dataset rows (M17)."""
    from pathlib import Path
    from .circulation import BriefInvalid, prepare
    from .programme import ProgrammeError, names, sample, variations
    if args.list or not args.name:
        emit({"programmes": names()})
        return 0
    seeds = _seed_range(args.seeds)
    out_dir = Path(args.out) if args.out else None
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
    written, tight, invalid, rows = [], 0, [], 0
    if args.dataset:
        from .learn.dataset import rows_from_programme, write_rows
        from .solve.registry import GENERATORS
        rows = write_rows(rows_from_programme(args.name, seeds, GENERATORS[args.generator], args.generator,
                                              _params(args.params), args.per_brief),
                          args.dataset)
    else:
        for seed in seeds:
            try:
                brief, front = sample(args.name, seed)
                expanded, _ = prepare(brief)
            except (ProgrammeError, BriefInvalid) as e:
                invalid.append({"seed": seed, "why": str(e)[:160]})
                continue
            tight += front.tight
            entry = {"seed": seed, "name": brief.name, "spaces": len(expanded.spaces), "levels": brief.levels,
                     "frontage": round(front.ratio, 3), "tight": front.tight}
            if out_dir:
                (out_dir / f"{brief.name}.yaml").write_text(brief.to_yaml())
                entry["path"] = str(out_dir / f"{brief.name}.yaml")
                if args.variations:
                    for kind, v in variations(brief, seed).items():
                        (out_dir / f"{brief.name}__{kind}.yaml").write_text(v.to_yaml())
                    entry["variations"] = len(variations(brief, seed))
            written.append(entry)
    emit({"programme": args.name, "seeds": len(seeds), "briefs": len(written),
          "tight_frontage": tight, "invalid": invalid[:5], "rows": rows,
          "out": str(out_dir) if out_dir else None, "dataset": args.dataset})
    return 0 if (rows or written) else 1


def _volume_groups(brief, args) -> int:
    """M49 C: departments as wings. `--build` proves the result in topologic, `--out` writes the rooms and the departments as solids."""
    from . import storeys, wings
    from .viz.plan import write_svg
    try:
        r = wings.solve(brief, args.seed)
        out = {k: v for k, v in r.items() if k not in ("cells", "positions", "ground", "bodies", "springs", "room_levels", "affinity")}
        if args.svg:
            out["svg"] = str(write_svg([r], args.svg))
        if args.build or args.out:
            from .cells import check_groups, verify_layout
            b = wings.build(brief, args.seed)
            rep = verify_layout(b.brief, b.layout)
            out["topologic"] = rep.to_dict()
            if rep.realised is not None:
                ok, detail, solids = check_groups(b.brief, b.groups, rep.realised)
                out["topologic"]["checks"]["maximal_cells"] = {"passed": ok, "detail": detail}
                out["topologic"]["ok"] = rep.ok and ok
                if args.out:
                    from .cells import save_solids
                    out["written"] = save_solids(rep.realised, solids, args.out)
    except storeys.VolumeInvalid as e:
        raise _invalid(e.problems) from e
    emit(out)
    return 0


def _volume_sets(brief, args) -> int:
    """M49 J: sets of spaces. `--build` asks topologic for the maximal cells of every set, `--out` writes the rooms and the sets as solids."""
    from dataclasses import replace

    from . import gather
    if args.form:
        brief = replace(gather.let_go(brief), circulation={**(gather.let_go(brief).circulation or {}), "form": args.form})
    if args.options:
        return _volume_options(brief, args)
    return _volume_report(args, lambda: (b := gather.build(brief, args.seed, workers=gather.BATCH), gather.describe(b)))


def _volume_options(brief, args) -> int:
    """M50: several buildings for one brief. `--svg` and `--out` write one set of files each, `--build` has topologic build every one."""
    import os
    from pathlib import Path

    from . import gather, storeys
    from .viz.plan import write_svg
    try:
        found = gather.options(brief, args.seed, args.options, workers=max(1, (os.cpu_count() or 2) - 2))
    except storeys.VolumeInvalid as e:
        raise _invalid(e.problems) from e
    rows = []
    for i, b in enumerate(found):
        r = gather.describe(b)
        row = {"option": i, "ok": r["ok"], "forms": r["forms"], "coherence": r["coherence"], "behind": r["behind"], "failed": {k: c["detail"] for k, c in r["checks"].items() if not c["passed"]}}
        if args.svg:
            p = Path(args.svg)
            row["svg"] = str(write_svg([r], p.with_name(f"{p.stem}_{i:02d}{p.suffix or '.svg'}")))
        if args.build or args.out:
            from .cells import check_sets, save_solids, verify_layout
            rep = verify_layout(b.brief, b.layout)
            row["topologic"] = {"ok": rep.ok, "failed": {k: d for k, (p, d) in rep.checks.items() if not p}}
            if rep.realised is not None:
                ok, detail, solids = check_sets(b.brief, b.sets, rep.realised)
                row["topologic"]["ok"] = rep.ok and ok
                if args.out:
                    row["written"] = save_solids(rep.realised, solids, f"{args.out}_{i:02d}", "sets")
        rows.append(row)
    emit({"brief": brief.name, "options": rows})
    return 0


def _volume_from(args) -> int:
    """M49 D: an option `generate --save` wrote, opened as it is, or laid out again from where it stands (`--again`)."""
    from . import carry, gather
    from .layout import from_placement
    stem = str(args.from_option)
    brief = _load(stem + ".brief.json", prepared=False)
    if not brief.expanded:              # written by hand; `generate --save` has written the circulation out already
        brief = _load(stem + ".brief.json")
    lay = from_placement(_placement(stem + ".placement.json", brief))
    if not args.again:
        return _volume_report(args, lambda: carry.opened(brief, lay))

    def run():
        b = carry.again(brief, lay, args.seed, workers=gather.BATCH)
        return b, {**gather.describe(b), "kept": carry.kept(lay, b.layout)}
    return _volume_report(args, run)


def _volume_report(args, run) -> int:
    from . import storeys
    from .viz.plan import write_svg
    try:
        b, r = run()
        out = {k: v for k, v in r.items() if k not in ("cells", "positions", "ground", "bodies", "springs", "room_levels", "affinity")}
        if args.svg:
            out["svg"] = str(write_svg([r], args.svg))
        if args.build or args.out:
            from .cells import check_sets, save_solids, verify_layout
            rep = verify_layout(b.brief, b.layout)
            out["topologic"] = rep.to_dict()
            if rep.realised is not None:
                ok, detail, solids = check_sets(b.brief, b.sets, rep.realised)
                out["topologic"]["checks"]["maximal_cells"] = {"passed": ok, "detail": detail}
                out["topologic"]["ok"] = rep.ok and ok
                if args.out:
                    out["written"] = save_solids(rep.realised, solids, args.out, "sets")
    except storeys.VolumeInvalid as e:
        raise _invalid(e.problems) from e
    emit(out)
    return 0


def cmd_volume(args) -> int:
    """M29: float a schedule as bodies on springs in a void of stacked blocks, and cut storey cells from them."""
    from . import storeys, volume
    from .tessellate import KINDS
    if bool(args.brief) == bool(args.from_option):
        raise ContractError("unsupported", ["give a brief, or an option with --from, and not both"])
    if args.from_option:
        return _volume_from(args)
    brief = _load(args.brief, prepared=False)
    kinds = tuple(args.kind.split(",")) if args.kind != "all" else KINDS
    scales = json.loads(args.scales) if args.scales else None
    if brief.groups:
        return _volume_groups(brief, args)
    if not brief.void:      # a box brief: its envelope becomes the void and its corridor a path
        brief = volume.from_brief(brief)
    if args.suggest:
        from .sets import suggest
        emit({"sets": suggest(brief)})
        return 0
    if brief.sets or args.kind == "sets" or args.options or args.form:
        return _volume_sets(brief, args)
    if args.write:
        from pathlib import Path
        Path(args.write).parent.mkdir(parents=True, exist_ok=True)
        Path(args.write).write_text(brief.to_yaml())
    try:
        solves = [volume.solve(brief, k, args.seed, scales=scales) for k in kinds]
        out = {"solves": [{k: v for k, v in r.items() if k not in ("cells", "positions", "ground", "bodies", "springs")} for r in solves]}
        if args.svg:
            from .viz.plan import write_svg
            out["svg"] = str(write_svg(solves, args.svg))
        if args.free:
            f = storeys.prepare(brief, args.seed)
            sketch = volume.free(f, {n: tuple(v) for n, v in solves[0]["positions"].items()}, scales)
            cc, cells = volume.realise_free(sketch)
            out["free"] = {k: v for k, v in sketch.items() if k != "pieces"} | {"pieces": len(sketch["pieces"]), "cells_built": len(cells)}
    except storeys.VolumeInvalid as e:
        raise _invalid(e.problems) from e
    emit(out)
    return 0


def _positive(text: str) -> int:
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return n


def cmd_planted(args) -> int:
    """Write briefs with a known exact solution, and that solution next to them."""
    from pathlib import Path
    from .circulation import BriefInvalid, prepare
    from .placement import save_placement
    from .planted import plant
    from .preverify import preverify
    params = json.loads(args.params) if args.params else {}
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    written, failed = [], []
    for seed in _seed_range(args.seeds):
        brief, pl = plant(args.family, dict(params), seed)
        try:
            expanded, _ = prepare(brief)
        except BriefInvalid as e:
            failed.append({"seed": seed, "why": str(e)[:160]})
            continue
        ok, checks = preverify(expanded, pl)
        if not ok:  # the sanity rule: a planted placement that fails is a bug, never something to write out
            failed.append({"seed": seed, "why": "; ".join(d for k, (p, d) in checks.items() if not p)[:160]})
            continue
        (out_dir / f"{brief.name}.yaml").write_text(brief.to_yaml())
        save_placement(pl, out_dir / f"{brief.name}.planted.json", brief.name)
        written.append(brief.name)
    emit({"family": args.family.lower(), "params": params, "written": len(written),
          "failed": failed, "out": str(out_dir)})
    return 0 if written and not failed else 1


def main(argv=None) -> int:
    from . import __version__
    ap = argparse.ArgumentParser(prog="spacetope", epilog="exit codes: 0 done; 1 the placement does not verify, or a crash; "
                                 "2 a command line that cannot be read; " + "; ".join(f"{c} {k}" for k, c in EXIT_CODES.items()))
    ap.add_argument("--version", action="version", version=json.dumps({"spacetope": __version__, "contract": CONTRACT}),
                    help="print the package version and the contract version as JSON")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("realise", help="build, verify, score a placement")
    r.add_argument("brief"); r.add_argument("placement")
    r.add_argument("--html"); r.add_argument("--save")
    r.set_defaults(fn=cmd_realise)
    af = sub.add_parser("affinity", help="measure a brief's affinities on a placement")
    af.add_argument("brief"); af.add_argument("placement")
    af.set_defaults(fn=cmd_affinity)
    g = sub.add_parser("generate", help="generate, verify, score and rank options for a brief")
    g.add_argument("brief")
    g.add_argument("--generator", default="beam", choices=["beam", "cpsat", "treemap", "dual", "forms"],
                   help="forms: several plans whose circulation differs, straight, L, T, tree, ring, U, or only the one in circulation.form")
    g.add_argument("--seed", type=int, default=0)
    g.add_argument("--params", help="JSON dict of generator params, e.g. '{\"k\": 4}'")
    g.add_argument("--options", type=_positive, metavar="N", help="return at most N options, the best first (default: all the generator makes)")
    g.add_argument("--deterministic", action="store_true", help=DETERMINISTIC_HELP)
    g.add_argument("--out", help="directory for options.json and per-option files")
    g.add_argument("--html", action="store_true", help="write a Plotly HTML per option (needs --out)")
    g.add_argument("--save", action="store_true", help="write BREP + selectors + graph JSON per option (needs --out)")
    g.set_defaults(fn=cmd_generate)
    f = sub.add_parser("floors", help="search how many floors a brief needs (M8)")
    f.add_argument("brief")
    f.add_argument("--generator", default="beam", choices=["beam", "cpsat"])
    f.add_argument("--seed", type=int, default=0)
    f.add_argument("--keep", type=int, default=3, help="placements built and verified per candidate count")
    f.add_argument("--most", type=int, default=3, help="how many candidate counts to try")
    f.set_defaults(fn=cmd_floors)
    x = sub.add_parser("export", help="OBJ and/or JSON of a realised cell complex, from topologic")
    x.add_argument("--stem", help="option stem written by --save (reads .brief.json + .placement.json)")
    x.add_argument("--brief"); x.add_argument("--placement")
    x.add_argument("--obj", help="output .obj path (a .mtl is written next to it)")
    x.add_argument("--per-space", help="output .obj path: one closed box per space, named after it and grouped by program and tags")
    x.add_argument("--json", help="output .json path")
    x.set_defaults(fn=cmd_export)
    pr = sub.add_parser("programme", help="draw briefs from a programme, or dataset rows from one (M17)")
    pr.add_argument("name", nargs="?", help="programme name, e.g. office; omit with --list")
    pr.add_argument("--list", action="store_true", help="list the programmes that exist")
    pr.add_argument("--seeds", default="0-9", help="7, 0-99 or 1,4,9")
    pr.add_argument("--out", help="directory to write one brief YAML per seed")
    pr.add_argument("--variations", action="store_true", help="also write each brief's variations (needs --out)")
    pr.add_argument("--dataset", help="write JSONL dataset rows here instead of briefs")
    pr.add_argument("--generator", default="beam", choices=["beam", "cpsat", "treemap", "dual"])
    pr.add_argument("--params", help="JSON dict of generator params")
    pr.add_argument("--per-brief", type=int, default=None, help="cap the rows kept per brief")
    pr.set_defaults(fn=cmd_programme)
    vo = sub.add_parser("volume", help="float a schedule as bodies on springs in a void and cut storey cells (M29)")
    vo.add_argument("brief", nargs="?")
    vo.add_argument("--from", dest="from_option", metavar="STEM", help="open an option of `generate --save`: STEM.brief.json and STEM.placement.json")
    vo.add_argument("--again", action="store_true", help="with --from: lay its spaces out again, beginning from where they stand")
    vo.add_argument("--kind", default="power", help="voronoi, power, slice, grid, hex, a comma list, or all; sets: read every tag as a set (a brief with sets always does)")
    vo.add_argument("--suggest", action="store_true", help="print the sets that contacts and affinities hint at, and stop")
    vo.add_argument("--options", type=int, metavar="N", help="up to N different buildings, the most coherent of every form of circulation first; a drawn path is let go")
    vo.add_argument("--form", choices=["straight", "L", "U", "T", "cross", "tree", "ring"], help="the form the circulation of every storey should have")
    vo.add_argument("--seed", type=int, default=0)
    vo.add_argument("--scales", help="JSON dict inflating rooms, e.g. '{\"gym\": 2}'")
    vo.add_argument("--svg", help="write plan drawings of the solves here")
    vo.add_argument("--write", help="write the volume brief here (a box brief is converted first)")
    vo.add_argument("--free", action="store_true", help="also build the free-cell sketch in topologic and report it")
    vo.add_argument("--build", action="store_true", help="a brief with sets or groups: build it in topologic and check their maximal cells")
    vo.add_argument("--out", help="a brief with sets or groups: write STEM.rooms.brep, STEM.sets.brep (or groups) and the names as JSON here")
    vo.set_defaults(fn=cmd_volume)
    pt = sub.add_parser("planted", help="briefs with a known exact solution, written from a planted placement")
    pt.add_argument("--family", required=True, choices=["A", "a", "B", "b"], help="A: cut rectangle; B: corridor-served")
    pt.add_argument("--out", required=True, help="directory for <name>.yaml and <name>.planted.json")
    pt.add_argument("--seeds", default="0", help="7, 0-19 or 1,4,9")
    pt.add_argument("--params", help='JSON for the family, e.g. \'{"n": 12, "slicing": false}\' or \'{"rooms": 16, "levels": 2}\'')
    pt.set_defaults(fn=cmd_planted)
    args = ap.parse_args(argv)
    global _stdout
    _stdout = sys.stdout
    try:
        with contextlib.redirect_stdout(sys.stderr):
            return args.fn(args)
    except ContractError as e:
        emit({"error": e.to_dict()})
        return e.exit_code


if __name__ == "__main__":
    sys.exit(main())
