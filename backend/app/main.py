"""spacetope API: brief -> generate (job) -> options (scores, graph, GLB per cell) -> select (export).
Geometry work runs in a thread (topologicpy holds the GIL but must not block the event loop)."""
from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from spacetope import affinity
from spacetope.brief import Brief, BriefError
from spacetope.circulation import BriefInvalid, prepare
from spacetope.io.brep import save as save_brep
from spacetope.io.glb import cell_catalogue, to_yup, write_glb
from spacetope.io.graph import graph_payload, save_graph
from spacetope.pipeline import Option, generate, generate_forms, rank
from spacetope.solve.registry import CHOICES, GENERATORS, unsupported_reason

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "api"
OUT.mkdir(parents=True, exist_ok=True)
FIXTURES = ROOT / "fixtures"

app = FastAPI(title="spacetope", version="0.1")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=str(OUT)), name="static")

BRIEFS: dict[str, Brief] = {}
WRITTEN: dict[str, Brief] = {}      # the same briefs before expansion, for the generator `forms`
JOBS: dict[str, dict[str, Any]] = {}
MAX_BRIEFS = 1000   # the canvas posts a brief with wishes while it is being written, so the oldest ones go
_lock = threading.Lock()


class GenerateRequest(BaseModel):
    brief_id: str
    generator: str = "beam"
    seed: int = 0
    params: dict[str, Any] | None = None
    wait: bool = False


class SelectRequest(BaseModel):
    job_id: str
    index: int
    # an export name is a file stem, never a path: letters, digits, dash, underscore (review 2026-09-13, #1)
    name: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def _graph(entry: dict) -> dict | None:
    """Realised wall-node graph for one option, computed once and cached on the job entry."""
    o: Option = entry["option"]
    if not o.ok or o.realised is None:
        return None
    with _lock:
        cached = entry.get("graph")
    if cached is None:
        p = graph_payload(o.realised)
        p["coords_yup"] = [to_yup(c) for c in p["coords"]]
        with _lock:
            cached = entry.setdefault("graph", p)
    return cached


def _option_summary(job_id: str, i: int, o: Option, topology_class: int | None = None) -> dict:
    d = {"index": i, "ok": o.ok, "scores": o.scores, "analysis": o.analysis, "topology_class": topology_class,
         "signature": [list(s) for s in o.signature],
         "placement": {n: b.to_dict() for n, b in o.placement.items()}, "verify": o.report.to_dict(),
         "generator": o.generator, "seed": o.seed}
    if "forms" in o.analysis and o.realised is not None:    # its own corridor pieces, so its own contacts (M50 C)
        d["contacts"] = [list(c) for c in o.realised.brief.contacts]
    if o.ok:
        d["glb_url"] = f"/static/{job_id}/option_{i:02d}.glb"
        d["doors"] = len(o.realised.doors) if o.realised is not None else 0
    return d


def _run_job(job_id: str) -> None:
    job = JOBS[job_id]
    try:
        brief = BRIEFS[job["brief_id"]]
        forms = job["generator"] == "forms"
        if forms:                            # the brief as written, before its one corridor was made: every form makes its own
            ranked, t_gen, t_real = generate_forms(WRITTEN[job["brief_id"]], job["seed"], workers=max(1, (os.cpu_count() or 2) - 2), **(job["params"] or {}))
        else:
            options, t_gen, t_real = generate(GENERATORS[job["generator"]], brief, job["seed"], job["params"], job["generator"])
            ranked = rank(options)
        out_dir = OUT / job_id
        results = []
        # PLAN M9: which options are the same plan up to symmetry and swaps of identical rooms
        from spacetope.placement import topology_classes
        ok_idx = [i for i, o in enumerate(ranked) if o.ok and o.realised is not None and not forms]
        classes = dict(zip(ok_idx, topology_classes(ranked[ok_idx[0]].realised.brief, [ranked[i].placement for i in ok_idx]))) if ok_idx else {}
        for i, o in enumerate(ranked):
            entry = {"option": o, "summary": _option_summary(job_id, i, o, classes.get(i))}
            if o.ok and o.realised is not None:
                write_glb(o.realised, out_dir / f"option_{i:02d}.glb")
                entry["cells"] = cell_catalogue(o.realised)
                # graph payload (~0.25 s per option) is built lazily on first detail request
            results.append(entry)
        with _lock:
            job.update({"status": "done", "results": results, "t_gen": round(t_gen, 3), "t_realise": round(t_real, 3),
                        "finished": time.time()})
    except Exception as e:  # report, never hide
        with _lock:
            job.update({"status": "failed", "error": f"{type(e).__name__}: {e}", "finished": time.time()})


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "generators": list(CHOICES), "capabilities": CHOICES}


@app.get("/api/fixtures")
def fixtures() -> list[dict]:
    out = []
    for p in sorted(FIXTURES.glob("*.yaml")):
        b = Brief.from_path(p)
        out.append({"name": b.name, "spaces": len(b.spaces), "contacts": len(b.contacts), "levels": b.levels})
    return out


@app.get("/api/fixtures/{name}")
def fixture(name: str) -> dict:
    p = FIXTURES / f"{name}.yaml"
    if not p.exists():
        raise HTTPException(404, "unknown fixture")
    return Brief.from_path(p).to_dict()


def _where(brief: Brief, problems: list) -> list[dict]:
    """The problems as dicts; one about a written affinity or the site also says `where` it is, so the canvas can show it
    beside that wish: {space: index or None for the brief's own list, index: position}, or {site: true}. Each entry is
    validated alone and its messages are looked up, so the engine's wording is never parsed."""
    at: dict[tuple[str, str], list[dict]] = {}
    bare = [dataclasses.replace(s, affinities=()) for s in brief.spaces]
    written = [(i, k, e) for i, s in enumerate(brief.spaces) for k, e in enumerate(s.affinities)]
    for i, k, e in written + [(None, k, e) for k, e in enumerate(brief.affinities)]:
        spaces = [dataclasses.replace(s, affinities=(e,)) if j == i else s for j, s in enumerate(bare)]
        alone = dataclasses.replace(brief, spaces=spaces, affinities=[e] if i is None else [])
        for p in affinity.validate(alone):
            at.setdefault((p.code, p.message), []).append({"space": i, "index": k})
    for p in affinity.validate_site(brief):
        at.setdefault((p.code, p.message), []).append({"site": True})
    return [{**p.to_dict(), **({"where": at[p.code, p.message]} if (p.code, p.message) in at else {})} for p in problems]


@app.post("/api/brief")
def post_brief(body: dict) -> dict:
    try:
        b = Brief.from_dict(body)
    except (BriefError, KeyError, TypeError, ValueError) as e:
        raise HTTPException(422, {"message": f"invalid brief: {e}", "problems": [{"code": "parse", "message": str(e), "severity": "error"}]})
    # M7: every brief is validated before it is stored; circulation sections are expanded into concrete spaces.
    try:
        ready, warn = prepare(b)
    except BriefInvalid as e:
        raise HTTPException(422, {"message": "invalid brief", "problems": _where(b, e.problems)})
    warnings = _where(b, warn)
    b, written = ready, b
    bid = uuid.uuid4().hex[:12]
    with _lock:
        BRIEFS[bid], WRITTEN[bid] = b, written
        while len(BRIEFS) > MAX_BRIEFS:
            WRITTEN.pop(next(iter(BRIEFS)))
            BRIEFS.pop(next(iter(BRIEFS)))
    return {"brief_id": bid, "brief": b.to_dict(), "compact": body, "warnings": warnings}


@app.get("/api/brief/{brief_id}")
def get_brief(brief_id: str) -> dict:
    if brief_id not in BRIEFS:
        raise HTTPException(404, "unknown brief")
    return {"brief_id": brief_id, "brief": BRIEFS[brief_id].to_dict()}


@app.post("/api/generate")
async def post_generate(req: GenerateRequest) -> dict:
    if req.brief_id not in BRIEFS:
        raise HTTPException(404, "unknown brief")
    if req.generator not in CHOICES:
        raise HTTPException(422, f"unknown generator {req.generator}; choose from {list(CHOICES)}")
    reason = unsupported_reason(req.generator, BRIEFS[req.brief_id])
    if reason:
        raise HTTPException(422, {"message": reason, "problems": [{"code": "generator", "message": reason, "severity": "error"}]})
    job_id = uuid.uuid4().hex[:12]
    JOBS[job_id] = {"job_id": job_id, "status": "running", "brief_id": req.brief_id, "generator": req.generator,
                    "seed": req.seed, "params": req.params, "started": time.time()}
    if req.wait:
        await asyncio.to_thread(_run_job, job_id)
    else:
        asyncio.get_running_loop().run_in_executor(None, _run_job, job_id)
    return _job_view(job_id)


def _job_view(job_id: str) -> dict:
    with _lock:  # the worker thread updates this dict in place (review 2026-09-13, #7)
        job = dict(JOBS[job_id])
    view = {k: v for k, v in job.items() if k != "results"}
    if job.get("status") == "done":
        view["options"] = len(job["results"])
        view["verified"] = sum(1 for r in job["results"] if r["summary"]["ok"])
    return view


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    if job_id not in JOBS:
        raise HTTPException(404, "unknown job")
    return _job_view(job_id)


@app.get("/api/options/{job_id}")
def get_options(job_id: str) -> list[dict]:
    job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(404, "unknown job")
    if job["status"] != "done":
        raise HTTPException(409, f"job is {job['status']}")
    return [r["summary"] for r in job["results"]]


@app.get("/api/options/{job_id}/{index}")
def get_option(job_id: str, index: int) -> dict:
    job = JOBS.get(job_id)
    if job is None or job["status"] != "done":
        raise HTTPException(404, "unknown or unfinished job")
    if not (0 <= index < len(job["results"])):
        raise HTTPException(404, "no such option")
    r = job["results"][index]
    return {**r["summary"], "graph": _graph(r), "cells": r.get("cells")}


# ----------------------------------------------------------------------------- bodies in a void (M29)

VOLUME_FIXTURES = FIXTURES / "volume"
GROUP_FIXTURES = FIXTURES / "groups"     # the wing template (M49 C), listed last as groups/<name>
SET_FIXTURES = FIXTURES / "sets"         # briefs of sets (M49 J), listed first as sets/<name>


def _volume_brief(body: dict) -> Brief:
    try:
        return Brief.from_dict(body)
    except (BriefError, KeyError, TypeError, ValueError) as e:
        raise HTTPException(422, {"message": f"invalid brief: {e}", "problems": [{"code": "parse", "message": str(e), "severity": "error"}]})


class VolumeSolveRequest(BaseModel):
    brief: dict[str, Any]
    kind: str = "power"
    seed: int = 0
    positions: dict[str, list[float]] | None = None
    pins: list[str] = []
    scales: dict[str, float] | None = None
    relax: bool = True
    layout: dict[str, Any] | None = None     # an option of rooms to begin from (M49 D), as /api/volume/from-option gave it


class FromOptionRequest(BaseModel):
    job_id: str
    index: int


@app.get("/api/volume/fixtures")
def volume_fixtures() -> list[dict]:
    from spacetope.groups import expand
    plain = [{"name": Brief.from_path(p).name, "spaces": len(Brief.from_path(p).spaces)} for p in sorted(VOLUME_FIXTURES.glob("*.yaml"))]
    sets = [{"name": f"sets/{p.stem}", "spaces": len(Brief.from_path(p).spaces), "sets": len(Brief.from_path(p).sets)} for p in sorted(SET_FIXTURES.glob("*.yaml"))]
    return sets + plain + [{"name": f"groups/{p.stem}", "spaces": len(expand(Brief.from_path(p))[0].spaces), "groups": len(Brief.from_path(p).groups)}
                    for p in sorted(GROUP_FIXTURES.glob("*.yaml"))]


@app.get("/api/volume/fixtures/{folder}/{name}")
def folder_fixture(folder: str, name: str) -> dict:
    base = {"groups": GROUP_FIXTURES, "sets": SET_FIXTURES}.get(folder)
    p = base / f"{name}.yaml" if base else None
    if p is None or not p.exists() or p.parent != base:
        raise HTTPException(404, "unknown fixture")
    return {**Brief.from_path(p).to_dict(), "name": f"{folder}/{name}"}


@app.get("/api/volume/fixtures/{name}")
def volume_fixture(name: str) -> dict:
    p = VOLUME_FIXTURES / f"{name}.yaml"
    if not p.exists() or p.parent != VOLUME_FIXTURES:
        raise HTTPException(404, "unknown fixture")
    return Brief.from_path(p).to_dict()


@app.post("/api/volume/solve")
def volume_solve(req: VolumeSolveRequest) -> dict:
    """One state of the contraption: bodies, springs, storey cells, readings. No kernel."""
    from spacetope import storeys, volume
    from spacetope.tessellate import KINDS
    if req.kind not in (*KINDS, "sets"):
        raise HTTPException(422, f"unknown tessellation {req.kind}; choose from {[*KINDS, 'sets']}")
    try:
        if req.layout:
            from spacetope import carry
            try:
                lay = carry.layout_of(req.layout)
            except (KeyError, TypeError, ValueError) as e:
                raise HTTPException(422, f"the layout cannot be read: {e}")
            return carry.solve(_volume_brief(req.brief), lay, req.seed, workers=4)
        return volume.solve(_volume_brief(req.brief), req.kind, req.seed, positions=req.positions, pins=tuple(req.pins),
                            scales=req.scales, relaxed=req.relax, workers=4)
    except storeys.VolumeInvalid as e:
        raise HTTPException(422, {"message": "invalid brief", "problems": [p.to_dict() for p in e.problems]})


class VolumeOptionsRequest(BaseModel):
    brief: dict[str, Any]
    seed: int = 0
    k: int = Field(6, ge=1, le=12)


@app.post("/api/volume/options")
def volume_options(req: VolumeOptionsRequest) -> dict:
    """Several buildings for one brief, the most coherent of every form of circulation first (M50). Seconds, not milliseconds. No kernel."""
    import os

    from spacetope import gather, storeys
    try:
        found = gather.options(_volume_brief(req.brief), req.seed, req.k, workers=max(1, (os.cpu_count() or 2) - 2))
    except storeys.VolumeInvalid as e:
        raise HTTPException(422, {"message": "invalid brief", "problems": [p.to_dict() for p in e.problems]})
    return {"options": [{**gather.describe(b), "option": i} for i, b in enumerate(found)]}


class EditRequest(BaseModel):
    brief: dict[str, Any]           # `built` of the plan that is edited
    layout: dict[str, Any]          # and its `layout`
    edit: dict[str, Any]            # one drag of a wall or a corridor, as `spacetope.edit.apply` reads it
    adjust: bool = True             # the other walls make up for it


@app.post("/api/volume/edit")
def volume_edit(req: EditRequest) -> dict:
    """A plan after one drag, with all readings (M49 F). Nothing is stored; a few hundredths of a second, so it can follow the pointer."""
    from spacetope import carry, edit, storeys
    try:
        lay = carry.layout_of(req.layout)
    except (KeyError, TypeError, ValueError) as e:
        raise HTTPException(422, f"the layout cannot be read: {e}")
    try:
        return edit.solve(_volume_brief(req.brief), lay, req.edit, req.adjust)
    except storeys.VolumeInvalid as e:
        raise HTTPException(422, {"message": "the edit was refused", "problems": [p.to_dict() for p in e.problems]})


@app.post("/api/volume/from-option")
def volume_from_option(req: FromOptionRequest) -> dict:
    """An option of `rooms`, opened in `volume` as it is: {brief, layout, result}. Nothing moves until it is solved again with `layout`."""
    from spacetope import carry
    from spacetope.layout import from_placement
    from spacetope.storeys import VolumeInvalid
    job = JOBS.get(req.job_id)
    if job is None or job["status"] != "done":
        raise HTTPException(404, "unknown or unfinished job")
    if not (0 <= req.index < len(job["results"])):
        raise HTTPException(404, "no such option")
    o: Option = job["results"][req.index]["option"]
    if not o.ok or o.realised is None:
        raise HTTPException(409, "option did not verify; it cannot be opened")
    lay = from_placement(o.placement)
    try:
        _, result = carry.opened(o.realised.brief, lay)
    except VolumeInvalid as e:
        raise HTTPException(422, {"message": "invalid brief", "problems": [p.to_dict() for p in e.problems]})
    return {"brief": o.realised.brief.to_dict(), "layout": {n: p.to_dict() for n, p in lay.items()}, "result": result}


@app.post("/api/volume/free")
async def volume_free(req: VolumeSolveRequest) -> dict:
    """The sketch mode: free polyhedral cells from the same bodies, built in topologic (a few seconds)."""
    from types import SimpleNamespace
    from spacetope import storeys, volume
    brief = _volume_brief(req.brief)
    if brief.groups or brief.sets:
        raise HTTPException(422, "a brief with sets or groups has no bodies to sketch from")
    if not req.positions:
        raise HTTPException(422, "send the bodies' positions")

    def run() -> dict:
        f = storeys.prepare(brief, req.seed)
        sketch = volume.free(f, {n: tuple(v) for n, v in req.positions.items()}, req.scales)
        cc, cells = volume.realise_free(sketch)
        run_id = uuid.uuid4().hex[:12]
        from topologicpy.Dictionary import Dictionary
        from topologicpy.Topology import Topology
        built = (Topology.Cells(cc) or cells) if cc is not None else cells
        names = [Dictionary.ValueAtKey(Topology.Dictionary(c), "name") or "?" for c in built]
        r = SimpleNamespace(brief=f.brief, cells=built, names=names, placement={}, doors=[])
        write_glb(r, OUT / run_id / "free.glb", source="topology")
        return {**{k: v for k, v in sketch.items() if k != "pieces"}, "pieces": len(sketch["pieces"]), "cells_built": len(built),
                "glb_url": f"/static/{run_id}/free.glb",
                "catalogue": [{"index": i, "name": n, "program": "room"} for i, n in enumerate(names)]}
    try:
        return await asyncio.to_thread(run)
    except storeys.VolumeInvalid as e:
        raise HTTPException(422, {"message": "invalid brief", "problems": [p.to_dict() for p in e.problems]})


@app.post("/api/select")
def post_select(req: SelectRequest) -> dict:
    job = JOBS.get(req.job_id)
    if job is None or job["status"] != "done":
        raise HTTPException(404, "unknown or unfinished job")
    if not (0 <= req.index < len(job["results"])):
        raise HTTPException(404, "no such option")
    r = job["results"][req.index]
    o: Option = r["option"]
    if not o.ok or o.realised is None:
        raise HTTPException(409, "option did not verify; it cannot be selected")
    stem = (OUT / "selected" / (req.name or f"{req.job_id}_{req.index:02d}")).resolve()
    if not stem.is_relative_to(OUT.resolve()):
        raise HTTPException(422, "export name must stay inside the output directory")
    paths = save_brep(o.realised, stem)
    save_graph(_graph(r), str(stem) + ".graph.json")
    (stem.with_suffix(".option.json")).write_text(json.dumps(r["summary"], indent=1))
    return {"selected": {k: str(v.relative_to(ROOT)) for k, v in paths.items()},
            "graph": str((Path(str(stem) + ".graph.json")).relative_to(ROOT)),
            "glb_url": r["summary"].get("glb_url")}
