"""M49 J: a brief of sets laid out in a void (docs/M49.md).

`sets` reads who belongs together, `volume.relax` floats the bodies, `partition` shares out the units, `slide` puts the walls where the
areas are right, and this module turns the result into a `layout.Layout` with every reading of a volume. Circulation has no form of its
own in the brief: what comes out as `circulation_<storey>` is what the spaces needed to be reached. No kernel.
"""
from __future__ import annotations

import random
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace

import networkx as nx
import shapely
from shapely.geometry import Polygon

from . import affinity as _aff
from . import layout as _layout
from . import partition as _pt
from . import sets as _sets
from . import shape as _shape
from . import storeys as _st
from . import volume as _vol
from .brief import Brief, Space
from .circulation import Problem, door_spec
from .frame import angles, frame_of, holds, squared, straight, why_not
from .groups import AREA_BAND, default_min_width
from .layout import Layout, Prism
from .slide import slide
from .storeys import VolumeInvalid, storey_grounds
from .units import to_mm

CLEAR = 1.5             # m, the clear width of circulation when the brief gives none
STEPS = 900             # moves for every unit of the void
BATCH = 4               # searches at a time; the best is kept, and when it passes everything there is no other batch
STARTS = 12             # searches at most
FULL = 0.5              # of the floor taken by spaces: in a fuller void a second search goes on with small units, so that a passage takes no more than it needs and a room is two units wide
SMALL = 1.5             # m, the side of those
FINE = 0.4              # moves for every one of them, as a share of `steps`
ROOM = 15               # small units for every space: where spaces are large there are more, and the moves are shared out among them
AGAIN = 8               # times a storey with a fault is searched again before it is left as it is
OPEN = 4                # the same for one where a room has no door on circulation of its own
FORMS = ("straight", "L", "U", "T", "cross", "tree", "ring")       # what `circulation: {form: ...}` may ask
FAMILY = (None, "straight", "L", "T", "tree", "ring", "U")      # what `options` looks for when the brief leaves the form open
TRIES = 4               # searches for each of them


@dataclass
class Building:
    brief: Brief                    # with circulation, stairs and lifts written out as spaces
    sets: list
    layout: Layout
    grounds: dict
    H: float
    warnings: list
    bill: float
    seed: int
    moves: int


def _shafts(brief: Brief, n: int) -> list[tuple[str, str, float, float]]:
    if n < 2:
        return []
    c = brief.circulation or {}
    names = {s.name for s in brief.spaces}
    out = [(str(s["name"]), prog, float(s["w"]), float(s["l"])) for key, prog in (("stairs", "stair"), ("lifts", "elevator")) for s in c.get(key) or []]
    out += [(s.name, s.program, s.w, s.l) for s in brief.spaces if s.is_vertical]
    if not any(p == "stair" for _, p, _, _ in out):
        name = "stair"
        while name in names:
            name += "_"
        out.insert(0, (name, "stair", *_pt.STAIR))
    return out


def _clear(brief: Brief) -> float:
    c = (brief.circulation or {}).get("corridor") or {}
    return float(c.get("w") or max((float(p.get("width", 0)) for p in brief.paths), default=0) or CLEAR)


def form_of(brief: Brief) -> str | None:
    return (brief.circulation or {}).get("form")


def validate(brief: Brief) -> tuple[list, list[Problem]]:
    """(the sets, what is wrong or doubtful). Errors raise in `build`."""
    out = [] if brief.void else [Problem("void", "a brief of sets needs a void: the outline each storey may have at most")]
    if not any(s.program == "room" for s in brief.spaces):
        out.append(Problem("empty", "the brief has no rooms"))
    if brief.walls not in ("square", "follow"):
        out.append(Problem("walls", f"walls is square or follow, not {brief.walls}"))
    elif brief.walls == "follow" and brief.void and (why := why_not(brief)):
        out.append(Problem("walls", f"the walls stay square: {why}", "warning"))
    elif brief.void and (f := frame_of(brief)):
        out += [Problem("walls", f"the sharp corner at ({x:g}, {y:g}) is cut off and {m2:g} m2 stay unbuilt", "warning") for (x, y), m2 in f.cut]
    if form_of(brief) not in (None, *FORMS):
        out.append(Problem("form", f"circulation.form is one of {', '.join(FORMS)}, not {form_of(brief)}"))
    if brief.groups:
        out.append(Problem("sets_groups", "a brief has sets or groups, not both: groups are the wing template"))
    out += [p for p in _st.validate(brief) if p.code == "path"] + _aff.validate_site(brief) + _aff.validate(brief)
    found, bad = _sets.read(brief)
    return found, out + bad


def _start(brief: Brief, sets: list, seed: int, site: Brief | None = None) -> _pt.Start:
    """The bodies float first, with every whole set as a wish of its spaces for each other, and tell each space its storey and its place."""
    n = len(storey_grounds(brief))
    rooms = [s for s in brief.spaces if not s.is_circulation]
    names = {s.name for s in rooms}
    tag = lambda i: f"set {i}"  # noqa: E731
    spaces = [replace(s, tags=(*s.tags, *(tag(i) for i, q in enumerate(sets) if q.whole and s.name in q.spaces))) for s in rooms]
    pulls = [{"tag": tag(i), "rule": "cluster", "strength": "should", "weight": 2} for i, q in enumerate(sets) if q.whole and len(q.spaces) > 1]
    b = replace(brief, spaces=spaces, affinities=[*brief.affinities, *pulls], paths=[], sets=[], circulation=None,
                contacts=[c for c in brief.contacts if c[0] in names and c[1] in names],
                door_pairs=[c for c in brief.door_pairs if c[0] in names and c[1] in names])
    f = _st.prepare(b, seed)
    pos = _vol.relax(f, seed)
    grounds = storey_grounds(brief)
    ground, taken = sum(g.area for g in grounds.values()), sum(_area(s) * _vol.storeys_of(f, s) for s in rooms)
    unit = _pt.unit_side([_width(s) for s in rooms], ground)
    small = max(SMALL, _pt.unit_side([0.0], ground))
    must = {a.a: a.kind for a in _aff.expand(brief) if a.kind in ("ground", "top") and a.strength == "must"} if _aff.written(brief) else {}
    asked = []
    for s in rooms:
        st = _vol.storeys_of(f, s)
        if s.serves is not None:
            st = s.serves[1] - s.serves[0] + 1
        lv = int(round(pos[s.name][2] / f.H - st / 2))
        pinned = "level" in s.wishes or s.serves is not None or s.name in must
        if s.serves is not None:
            lv = s.serves[0]
        area = _area(s)
        asked.append(_pt.Asked(s.name, area, _width(s), st, max(0, min(n - st, lv)), pinned, s.wishes.get("via"), s.program == "room", pos[s.name][:2]))
    f = frame_of(site) if site else None
    also = (f.xs, f.ys) if f else ((), ())
    fine = _pt.lattice(grounds, small, also) if taken > FULL * ground and small < unit - 0.1 else None
    return _pt.Start(_pt.lattice(grounds, unit, also), asked, _shafts(brief, n), fine=fine)


def _area(s: Space) -> float:
    return float(s.wishes.get("area", s.w * s.l))


def _width(s: Space) -> float:
    """The least width: as asked, else by area, but never more than the shorter side the brief gives, with its tolerance."""
    if "min_width" in s.wishes:
        return float(s.wishes["min_width"])
    return round(min(default_min_width(_area(s)), 0.9 * min(s.w, s.l)), 3)


def _one(brief: Brief, sets: list, seed: int, steps: int, i: int, start: _pt.Start | None = None, form: str | None = None) -> tuple[Building, dict, int]:
    """One search, as a building with its faults (`faults`): the rooms, the circulation of every storey, the shafts. A storey with a fault is searched again while the others stand
    still, so that one room that did not come right does not cost a whole building."""
    f = frame_of(brief)                 # the search and the sliding see a board with right angles; the result is laid on the site at the end
    site, grounds = brief, storey_grounds(brief)
    if f:
        brief = squared(brief, f)
        start = _start(brief, sets, 1000 * seed + i, site)
        for lat in (start.lat, start.fine):
            if lat:
                lat.area = [f.area(_pt._rect(lat.xs[x], lat.ys[y], lat.xs[x + 1], lat.ys[y + 1])) / 1e6 for y in range(lat.ny) for x in range(lat.nx)]
                lat.frame = f
    start = start or _start(brief, sets, 1000 * seed + i)
    start = replace(start, form=form)
    p, start, moves = _searched(brief, sets, start, 1000 * seed + i, steps)
    b = _walls(brief, site, sets, p, start, f, grounds, seed, moves)
    wrong, shut = faults(b), behind(b)
    rng = random.Random(f"again|{brief.name}|{1000 * seed + i}")
    tried: dict[int, int] = {}          # storey -> searches since the building last got better
    while True:
        names, most = (wrong, AGAIN) if wrong else (shut, OPEN)
        where = {n: p.level[p.ids[n]] for n in names if n in p.ids and p.tall[p.ids[n]] == 1}
        left = [k for k in sorted(set(where.values())) if tried.get(k, 0) < most]
        if not left:
            return b, wrong, moves
        k = min(left, key=lambda k: tried.get(k, 0))
        if p.form and not form_of(site):        # a form that only `options` is after has shaped the search; a repair does not hold on to it
            p.ask_form(None)
        own = list(p.own)
        _pt.again(p, k, {p.ids[n] for n, at in where.items() if at == k and p.ids[n] >= p.first_room} if wrong else set(), rng, int(steps // 2 * _few(start)), (3.0, 5.0)[tried.get(k, 0) % 2])
        new = _walls(brief, site, sets, p, start, f, grounds, seed, moves)
        now, hid = faults(new), behind(new)
        better = sum(wrong.values()) - sum(now.values())
        if not wrong and not now:       # only then do rooms without a door of their own count
            better = len(shut) - len(hid)
        tried[k] = 0 if better > 0 else tried.get(k, 0) + 1
        if better >= 0:
            if wrong and not now:
                tried = {}
            b, wrong, shut = new, now, hid
        else:
            for c in p.free:
                if p.own[c] != own[c]:
                    p.put(c, own[c])


def _few(start: _pt.Start) -> float:
    return min(1.0, ROOM * len(start.rooms) / max(1, sum(map(sum, start.lat.ground))))


def _searched(brief: Brief, sets: list, start: _pt.Start, seed: int, steps: int) -> tuple[_pt.Plan, _pt.Start, int]:
    """Large units first, which find the arrangement, then small ones, which fit: (the plan, what its search began with, moves). Where a void is too full to begin with large
    units, only the small ones."""
    units = lambda s: sum(sum(g) for g in s.lat.ground)  # noqa: E731
    try:
        p = _pt.search(brief, sets, start, seed, steps * units(start))
    except VolumeInvalid:
        if not start.fine:
            raise
        start = replace(start, lat=start.fine, fine=None)
        return _pt.search(brief, sets, start, seed, steps * units(start)), start, steps * units(start)
    second = start.fine and _pt.finer(p, start)
    if second:
        try:
            more = int(steps * FINE * units(second) * _few(second))
            return _pt.search(brief, sets, second, seed, more), second, steps * units(start) + more
        except VolumeInvalid:
            pass
    return p, start, steps * units(start)


def _walls(brief: Brief, site: Brief, sets: list, p: _pt.Plan, start: _pt.Start, f, grounds: dict, seed: int, moves: int) -> Building:
    """The units of a search as a building: the walls slide until the areas are right."""
    asked = start.shafts
    n = start.lat.n
    spec = door_spec(brief)
    spare = 20 if f else 10             # two walls rounded to a centimetre come at most one nearer; on a slanted site the board bends too
    door = 1000 * (spec["room"]["w"] + 2 * spec["jamb"]) + spare
    clear = 1000 * _clear(brief)
    width = [0.0] * p.N
    for r in p.rooms:
        width[p.ids[r.name]] = 1000 * r.width + spare
    need = [(p.ids[a], p.ids[b]) for a, b in brief.contacts if a in p.ids and b in p.ids]
    for t in p.terms:                   # what the plan has, the walls keep: doors, the way in, a wall for a window
        if t.owed == 0 and t.how in ("side", "dir"):
            pair = (t.a, max(t.bs, key=lambda b: p.side[t.a * p.N + b]))
            if pair not in need:
                need.append(pair)
    H = to_mm(brief.level_height or max(s.h for s in brief.spaces))
    w = slide(p, clear + 20 if f else clear, door, need, width, f, {p.ids[name]: (1000 * sw, 1000 * sl) for name, _, sw, sl in asked})

    def lay_of(polygon) -> Layout:
        return {p.names[a]: Prism(polygon(a), p.level[a] * H, (p.level[a] + p.tall[a]) * H) for a in range(1, p.N) if p.cells[a]}
    lay = lay_of(w.polygon)
    if f:
        lay, brief = {name: f.prism(q) for name, q in lay.items()}, site
    spaces = [s if s.name not in p.ids else replace(s, wishes={**s.wishes, "level": p.level[p.ids[s.name]]}) for s in brief.spaces if not s.is_circulation]
    for k in range(n):
        q = lay.get(f"circulation_{k}")
        if q is not None:
            spaces.append(Space(f"circulation_{k}", w=clear / 1000, l=round(q.area / 1000 / clear, 3), h=H / 1000, program="corridor", wishes={"level": k, "generated": True}))
    for name, prog, sw, sl in asked:
        spaces.append(Space(name, w=sw, l=sl, h=H * p.tall[p.ids[name]] / 1000, program=prog,
                            serves=(p.level[p.ids[name]], p.level[p.ids[name]] + p.tall[p.ids[name]] - 1), wishes={"generated": True}))
    H = float(site.level_height or max(s.h for s in site.spaces))
    return Building(_tidy(site, spaces, len(grounds), H), sets, _layout.conform(lay, stacked=f is not None), grounds, H, [], p.bill, seed, moves)


def _tidy(brief: Brief, spaces: list[Space], n: int, H: float) -> Brief:
    """The brief of a finished building: circulation is written out, a drawn path has become circulation, so nothing names it any more."""
    names = {s.name for s in spaces}
    keep = [c for c in brief.contacts if c[0] in names and c[1] in names]
    return Brief(name=brief.name, spaces=spaces, contacts=keep, door_pairs=[d for d in brief.door_pairs if d in keep], levels=n, level_height=H, site=brief.site, walls=brief.walls,
                 affinities=brief.affinities, void=brief.void, sets=brief.sets or [{"name": s.name, "any": [s.name]} for s in _sets.read(brief)[0]], expanded=True,
                 circulation={"found": True, **{k: v for k, v in (brief.circulation or {}).items() if k in ("doors", "form")}})     # `Table.walk` reads doors by it


def _try(args) -> tuple:
    brief, sets, seed, steps, i, start, form = args
    try:
        b = _one(brief, sets, seed, steps, i, start, form)[0]
    except VolumeInvalid as e:
        return None, e.problems
    ev = evaluate(b)
    hard = sum(not c["passed"] for c in ev["checks"].values())
    broken = sum(r["met"] is False for r in ev["sets"])
    return (hard, broken, _shape.coherence(b.brief, b.layout, 1000 * _clear(brief))["cost"] + len(behind(b)) / max(1, len(b.brief.spaces)), i), b


def build(brief: Brief, seed: int = 0, steps: int = STEPS, starts: int = STARTS, workers: int = 1, start: _pt.Start | None = None) -> Building:
    """The best of a batch of searches: fewest broken checks, then fewest broken sets, then the most coherent (`shape.coherence`). When even the best breaks a check or a whole set there is
    another batch, up to `starts` searches. `start`: a plan to begin from (`carry`). The answer does not depend on `workers`."""
    sets, problems = validate(brief)
    wrong = [p for p in problems if p.severity == "error"]
    if wrong:
        raise VolumeInvalid(wrong)
    good, bad = [], []
    pool = ProcessPoolExecutor(min(workers, BATCH)) if workers > 1 and starts > 1 else None
    try:
        for first in range(0, starts, BATCH):
            jobs = [(brief, sets, seed, steps, i, start, form_of(brief)) for i in range(first, min(starts, first + BATCH))]
            for g in pool.map(_try, jobs) if pool else map(_try, jobs):
                (bad if g[0] is None else good).append(g)
            if any(g[0][:2] == (0, 0) for g in good):
                break
    finally:
        if pool:
            pool.shutdown()
    if not good:
        raise VolumeInvalid(bad[0][1])
    b = min(good, key=lambda g: g[0])[1]
    b.warnings = [p for p in problems if p.severity != "error"]
    return b


def let_go(brief: Brief) -> Brief:
    """The brief without its drawn paths: their width stays, their course is for the search to find."""
    if not brief.paths:
        return brief
    names = {s.name for s in brief.spaces}
    circ = dict(brief.circulation or {})
    circ["corridor"] = {"w": _clear(brief), **(circ.get("corridor") or {})}
    known = lambda c: c[0] in names and c[1] in names  # noqa: E731
    return replace(brief, paths=[], circulation=circ, contacts=[c for c in brief.contacts if known(c)], door_pairs=[c for c in brief.door_pairs if known(c)])


def options(brief: Brief, seed: int = 0, k: int = 6, steps: int = STEPS, tries: int = TRIES, workers: int = 1) -> list[Building]:
    """Several buildings for one brief, the most coherent of every form of circulation first. Only plans that pass everything are offered; when there is
    none, the best that was found. A drawn path is let go. When the brief leaves the form open every form is looked for, and what comes out under another name counts under that name."""
    brief = let_go(brief)
    sets, problems = validate(brief)
    wrong = [p for p in problems if p.severity == "error"]
    if wrong:
        raise VolumeInvalid(wrong)
    forms = (form_of(brief),) * len(FAMILY) if form_of(brief) else FAMILY
    jobs = [(brief, sets, seed, steps, i, None, forms[i % len(forms)]) for i in range(tries * len(forms))]
    if workers > 1:
        with ProcessPoolExecutor(workers) as pool:
            found = list(pool.map(_try, jobs))
    else:
        found = [_try(j) for j in jobs]
    good = sorted((g for g in found if g[0] is not None), key=lambda g: g[0])
    if not good:
        raise VolumeInvalid(found[0][1])
    passed = [b for key, b in good if key[:2] == (0, 0)]
    if not passed:
        return [good[0][1]]
    out = _shape.pick(passed, lambda b: tuple(forms_of(b).values()), lambda b: _layout.Table(b.layout, conformed=True).pairs(), k)
    for b in out:
        b.warnings = [p for p in problems if p.severity != "error"]
    return out


def forms_of(b: Building) -> dict[int, str]:
    return _shape.of_layout(b.brief, b.layout)


# ----------------------------------------------------------------------------- reading it

def _lost(b: Building, t) -> list[tuple[str, str]]:
    """Contacts without a wall as wide as a door and its jambs."""
    spec = door_spec(b.brief)
    need = to_mm(spec["room"]["w"] + 2 * spec["jamb"])
    return [(x, y) for x, y in b.brief.contacts if x in t.layout and y in t.layout and t.touch(x, y)[0] < need]


def _out_of_band(b: Building) -> list[tuple[str, str]]:
    """Rooms more than a tenth off their area, or too narrow everywhere: the room, and what is wrong in words."""
    off = []
    for s in b.brief.spaces:
        if s.program != "room" or s.name not in b.layout:
            continue
        q, want = b.layout[s.name], _area(s)
        if abs(q.area / 1e6 - want) > AREA_BAND * want:
            off.append((s.name, f"{s.name} is {q.area / 1e6:.1f} m2, {want:g} asked"))
        if q.poly.buffer(-(to_mm(_width(s)) / 2 - 12)).is_empty:
            off.append((s.name, f"{s.name} is narrower than {_width(s):g} m everywhere"))
    return off


def _tight(b: Building) -> list[str]:
    join = "round" if _layout.slanted(b.layout) else "mitre"    # a disc as wide as asked passes; where walls meet at a slant the tip of a mitre lies much farther out
    return [s.name for s in b.brief.spaces if s.program == "corridor" and s.name in b.layout
            and b.layout[s.name].poly.buffer(-(500 * _narrow(b) - 12), join_style=join).geom_type != "Polygon"]


def behind(b: Building, t=None) -> list[str]:
    """Rooms entered only through a room the brief wants beside them, though it does not say so (`via`). Allowed, but circulation is then short at their expense: such plans come later."""
    walk = (t or _layout.Table(b.layout, conformed=True)).walk(b.brief)
    halls = {s.name for s in b.brief.spaces if s.is_circulation and s.name in b.layout}
    return [s.name for s in b.brief.spaces if halls and s.program == "room" and s.name in walk and not s.wishes.get("via") and halls.isdisjoint(walk[s.name])]


def faults(b: Building) -> dict[str, int]:
    """Space -> how much is wrong with it that another search of its storey could put right. Two that lack a wall count once, for the first."""
    t = _layout.Table(b.layout, conformed=True)
    out: dict[str, int] = {}
    for name in [x for x, _ in _lost(b, t)] + [x for x, _ in _out_of_band(b)] + _tight(b):
        out[name] = out.get(name, 0) + 1
    walk = t.walk(b.brief)
    halls = [s.name for s in b.brief.spaces if s.is_circulation and s.name in b.layout]
    if halls:
        way = nx.node_connected_component(walk, halls[0]) if halls[0] in walk else set()
        for name in b.layout:
            if name not in way:
                out[name] = out.get(name, 0) + 1
    return out


def checks(b: Building, t) -> dict[str, tuple[bool, str]]:
    from .cells import precheck
    L, brief = t.layout, b.brief
    out = precheck(brief, t)
    some = lambda xs: "; ".join(xs[:3]) + (f"; and {len(xs) - 3} more" if len(xs) > 3 else "")  # noqa: E731
    spec = door_spec(brief)
    need = to_mm(spec["room"]["w"] + 2 * spec["jamb"])
    walk = t.walk(brief)
    lost = [f"{x}–{y}" for x, y in _lost(b, t)]
    out["required_contacts"] = (not lost, f"no wall a door wide between {some(lost)}" if lost else "ok")
    off = [text for _, text in _out_of_band(b)]
    out["bands"] = (not off, some(off) or "areas within 10 %, no room narrower than it asks")
    framed = _layout.slanted(L)              # by its site, or because a corridor was bent by hand
    tight = _tight(b)
    out["clear_width"] = (not tight, f"narrower than {_narrow(b):g} m somewhere: {some(tight)}" if tight else "ok")
    circ = [s.name for s in brief.spaces if s.is_circulation and s.name in L]
    out["way_in"] = (any(t.outside(n) >= need for n in circ if L[n].z0 == 0), "circulation on the ground floor reaches the outside")
    if not out["way_in"][0]:
        out["way_in"] = (False, "circulation on the ground floor has no outside wall for an entrance")
    cut = [n for n in circ if circ[0] not in walk or not nx.has_path(walk, n, circ[0])]
    out["circulation"] = (not cut, f"cut off: {some(cut)}" if cut else "one connected way through the building")
    out["sets"] = _sets.check(_sets.report(brief, b.sets, t))
    if framed:                                  # what a square plan has by itself
        askew = [s.name for s in brief.spaces if s.is_vertical and not holds(L[s.name].poly, to_mm(s.w), to_mm(s.l))]
        out["shafts"] = (not askew, f"no rectangle of the size asked fits into {some(askew)}" if askew else "every stair and lift holds its rectangle")
        sharp = sorted((min(angles(_firm_corners(q.poly))), name) for name, q in L.items())
        out["corners"] = (sharp[0][0] >= 59.5, f"the sharpest corner has {sharp[0][0]:.0f} degrees ({sharp[0][1]})")
    if form_of(brief):
        other = {k: v for k, v in forms_of(b).items() if v != form_of(brief)}
        out["form"] = (not other, "; ".join(f"storey {k} is {v}, not {form_of(brief)}" for k, v in other.items()) or f"every storey is {form_of(brief)}")
    grounds = {k: shapely.affinity.scale(g, 1000, 1000, origin=(0, 0)) for k, g in b.grounds.items()}
    H = to_mm(b.H)
    out_of = [n for n, q in L.items() for k in range(q.z0 // H, (q.z1 - 1) // H + 1) if q.poly.difference(grounds[k].buffer(2)).area > 100]
    out["inside_void"] = (not out_of, some(sorted(set(out_of))) or "ok")
    return out


def _firm_corners(p: Polygon) -> list:
    """The corners of a plan, two that are less than 2 cm apart as one: the short edge between them would hide a sharp corner."""
    ring = straight(p)
    return [c for i, c in enumerate(ring) if shapely.Point(c).distance(shapely.Point(ring[i - 1])) >= 20]


def _narrow(b: Building) -> float:
    return min(s.w for s in b.brief.spaces if s.program == "corridor") if any(s.program == "corridor" for s in b.brief.spaces) else CLEAR


def overhang(b: Building) -> list[dict]:
    H = to_mm(b.H)
    stands = [shapely.union_all([q.poly for q in b.layout.values() if q.z0 <= k * H < q.z1]) for k in range(len(b.grounds))]
    out = []
    for k in range(1, len(stands)):
        up, down = stands[k], stands[k - 1]
        if up.is_empty or down.is_empty:
            continue
        over = up.difference(down)
        far = float(shapely.distance(shapely.points(shapely.get_coordinates(over)), down).max()) / 1000 if not over.is_empty else 0.0
        out.append({"level": k, "area": round(over.area / 1e6, 1), "reach": round(far, 2)})
    return out


def evaluate(b: Building, checked: dict | None = None) -> dict:
    t = _layout.Table(b.layout, conformed=True)
    ch = checked or checks(b, t)
    out = {"behind": behind(b, t), "scores": _layout.scores(b.brief, t), "checks": {k: {"passed": bool(p), "detail": d} for k, (p, d) in ch.items()},
           "ok": all(p for p, _ in ch.values()), "sets": _sets.report(b.brief, b.sets, t)}
    if _aff.written(b.brief):
        out["affinity"] = _layout.affinity(b.brief, t)
    return out


def solve(brief: Brief, seed: int = 0, steps: int = STEPS, starts: int = STARTS, workers: int = 1) -> dict:
    """One building with every reading of a volume; the keys are those of `volume.solve`."""
    t0 = time.perf_counter()
    b = build(brief, seed, steps, starts, workers)
    return describe(b, round(1000 * (time.perf_counter() - t0)))


def describe(b: Building, ms: int = 0, checked: dict | None = None) -> dict:
    """`checked`: verdicts reached elsewhere, in place of `checks`."""
    t1 = time.perf_counter()
    ev = evaluate(b, checked)
    ev["forms"] = forms_of(b)
    ev["coherence"] = _shape.coherence(b.brief, b.layout, 1000 * _narrow(b))
    H = to_mm(b.H)
    n = len(b.grounds)
    m = lambda ring: [[x / 1000.0, y / 1000.0] for x, y in ring]  # noqa: E731
    inside = {s.name: [q.name for q in b.sets if s.name in q.spaces or (q.circulation and s.is_circulation)] for s in b.brief.spaces}
    cells = []
    for name, q in b.layout.items():
        s, d = b.brief.space(name), q.to_dict()
        cells.append({"name": name, "program": s.program, "level": q.z0 // H, "levels": [q.z0 // H, (q.z1 - 1) // H], "sets": inside[name],
                      "area": round(q.area / 1e6, 2), "want": round(_area(s), 2) if s.program == "room" else None, "ring": m(d["ring"]), "holes": [m(h) for h in d["holes"]]})
    rooms = sum(q.volume for name, q in b.layout.items() if b.brief.space(name).program == "room")
    ev["scores"]["circulation_share"] = round(1 - rooms / max(1.0, sum(q.volume for name, q in b.layout.items() if b.brief.space(name).program in ("room", "corridor", "stair", "elevator"))), 6)
    storeys = [{"level": k, "ground": [list(c) for c in b.grounds[k].exterior.coords[:-1]], "has": round(b.grounds[k].area, 1),
                "asked": round(sum(q.area for q in b.layout.values() if q.z0 <= k * H < q.z1) / 1e6, 1)} for k in range(n)]
    from .edit import handles
    return {**handles(b), "kind": "sets", "seed": b.seed, "levels": n, "level_height": b.H, "fill": 1.0, "positions": {}, "bodies": [], "springs": [],
            "room_levels": {name: q.z0 // H for name, q in b.layout.items() if b.brief.space(name).program == "room"}, "storeys": storeys,
            "ground": storeys[0]["ground"], "cells": cells, "overhang": overhang(b), "warnings": [p.to_dict() for p in b.warnings],
            "atoms": [{"sets": list(k), "spaces": v} for k, v in _sets.atoms(b.sets, [s.name for s in b.brief.spaces if s.program == "room"]).items()],
            "unmet": round(b.bill, 3), "moves": b.moves, **ev,
            "ms": {"relax": ms, "tessellate": 0, "measure": round(1000 * (time.perf_counter() - t1))}}
