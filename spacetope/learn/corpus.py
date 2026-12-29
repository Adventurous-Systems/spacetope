"""The tier-0 corpus: dataset rows drawn evenly from four programmes, for gates that need more rows than they can make
inline (docs/INTEGRATED_PLAN_M30-M38.md, Wave 0). Kernel-free.

    python -m spacetope.learn.corpus build --rows 1000 --out .cache/corpus/tier0_1k.jsonl

Seeds are tried in order from 0 and rows are kept in seed order, so the file does not depend on `--workers`. A manifest
beside it (`<out>.manifest.json`) records the seeds used and what the beam failed on."""
from __future__ import annotations

import argparse
import json
import os
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .dataset import ROW_SCHEMA, placement_row, read_rows

PROGRAMMES = ("clinic", "housing", "office", "secondary_school")
DEFAULT_PATH = Path(".cache/corpus/tier0_1k.jsonl")
BUILD_COMMAND = f"python -m spacetope.learn.corpus build --rows 1000 --out {DEFAULT_PATH}"
PER_BRIEF = 4       # rows kept per brief: more briefs rather than more options of one brief
MAX_SEEDS = 4000    # a programme that cannot fill its share stops here instead of running for ever


def _one(job: tuple[str, int, int]) -> dict:
    """The rows of one (programme, seed), with the reasons its other placements were refused."""
    from ..circulation import BriefInvalid, prepare
    from ..preverify import preverify
    from ..programme import ProgrammeError, sample
    from ..solve.registry import GENERATORS
    programme, seed, per_brief = job
    out = {"rows": [], "placements": 0, "passed": 0, "failed": Counter(), "brief": "ok"}
    try:
        brief = prepare(sample(programme, seed)[0])[0]
    except (ProgrammeError, BriefInvalid):
        out["brief"] = "invalid"
        return out
    for pl in GENERATORS["beam"](brief, None, seed):
        out["placements"] += 1
        ok, checks = preverify(brief, pl)
        if ok:
            out["passed"] += 1
            if len(out["rows"]) < per_brief:
                out["rows"].append(placement_row(brief, pl, "beam", seed, programme))
        else:
            out["failed"].update(k for k, (good, _why) in checks.items() if not good)
    if not out["placements"]:
        out["brief"] = "no placement"
    return out


def build(rows: int, out: str | Path, workers: int | None = None, per_brief: int = PER_BRIEF,
          programmes: tuple[str, ...] = PROGRAMMES) -> dict:
    """Write `rows` rows, split evenly over `programmes`, and the manifest. Returns the manifest."""
    out = Path(out)
    workers = workers or max(1, min(8, (os.cpu_count() or 2) - 2))
    t0 = time.perf_counter()
    manifest = {"row_schema": ROW_SCHEMA, "rows": 0, "generator": "beam", "per_brief": per_brief, "programmes": {}}
    lines: list[str] = []
    with ProcessPoolExecutor(workers) as pool:
        for i, name in enumerate(programmes):
            share = rows // len(programmes) + (i < rows % len(programmes))
            got, seed, failed = [], 0, Counter()
            stats = {"placements": 0, "passed": 0, "briefs_invalid": 0, "briefs_without_placement": 0}
            while len(got) < share and seed < MAX_SEEDS:
                batch = range(seed, seed + 2 * workers)
                for s, r in zip(batch, pool.map(_one, [(name, s, per_brief) for s in batch])):
                    if len(got) >= share:
                        break  # seeds past the last one needed leave no trace, whatever the batch size
                    got += r["rows"]
                    seed = s + 1
                    stats["placements"] += r["placements"]
                    stats["passed"] += r["passed"]
                    stats["briefs_invalid"] += r["brief"] == "invalid"
                    stats["briefs_without_placement"] += r["brief"] == "no placement"
                    failed.update(r["failed"])
            got = got[:share]
            lines += [json.dumps(r) for r in got]
            manifest["programmes"][name] = {"rows": len(got), "asked": share, "seeds": [0, seed - 1], **stats,
                                            "failed_checks": dict(sorted(failed.items()))}
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text("".join(line + "\n" for line in lines))
    tmp.replace(out)  # never a half-written cache
    manifest["rows"] = len(lines)
    Path(f"{out}.manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    return {**manifest, "seconds": round(time.perf_counter() - t0, 1)}


def load(path: str | Path = DEFAULT_PATH) -> list[dict]:
    """The cached rows; FileNotFoundError with the command that builds them when the cache is missing."""
    if not Path(path).exists():
        raise FileNotFoundError(f"{path} is missing; build it with: {BUILD_COMMAND}")
    return read_rows(path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m spacetope.learn.corpus")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="draw rows from the four programmes with the beam")
    b.add_argument("--rows", type=int, default=1000)
    b.add_argument("--out", default=str(DEFAULT_PATH))
    b.add_argument("--workers", type=int, default=None)
    a = ap.parse_args(argv)
    m = build(a.rows, a.out, a.workers)
    print(json.dumps(m, indent=1))
    return 0 if m["rows"] == a.rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
