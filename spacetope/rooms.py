"""Several cell complexes of boxes for one adjacency brief, the counterpart of `gather.options` (docs/M50.md C). No kernel.

    1. The pieces. A brief that names its corridors keeps them. One that only says it has a corridor, or says nothing, gets the corridor pieces of
       every form of circulation in turn (or of the one it asks for: `circulation: {form: T}`), as long as its rooms need them.
    2. The arrangements of the pieces that leave the rooms enough wall (`solve.ways`).
    3. The rooms on each: the beam, and where a plan of the beam lacks a few walls the exact solver mends it on the same arrangement.
    4. Of the plans that pass everything, the best of every form first (`shape.pick`): the most coherent, less what it misses of the soft wishes.

Two spaces with a named contact share a door's width of wall, and corridors meet over their full width; a touch of a millimetre is no adjacency.
"""
from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass, field, replace

from . import affinity, layout as _layout, orient, shape as _shape
from .brief import Brief, Space
from .circulation import BriefInvalid, Problem, door_spec, prepare
from .levels import assign_levels, envelope_mm, level_height_mm
from .placement import Placement
from .preverify import SIDES, missing_contacts, preverify
from .solve import ways as _ways
from .solve.beam import BeamParams, beam_search
from .solve.cpsat import CpsatParams, solve_cpsat
from .solve.grid import contact_area
from .solve.multilevel import beam_grown, beam_multilevel
from .units import to_mm

CLEAR = 1.5             # m, the width of a corridor when the brief gives none
FAMILY = ("straight", "L", "T", "tree", "ring", "U")        # looked for when the brief leaves the form open; `cross` only when asked
JOINS = {"straight": (), "L": ((0, 1),), "T": ((0, 1),), "U": ((0, 1), (0, 2)), "tree": ((0, 1), (0, 2)), "cross": ((0, 1), (0, 2)),
         "ring": ((0, 1), (1, 2), (2, 3), (0, 3))}
TRIES = 4               # arrangements of every form
NAMED = 9               # arrangements of corridors that the brief names
MEND = 6.0              # deterministic seconds for the exact solver to mend one plan
TIGHTEN = 1.5           # and to draw the mended plan together
MENDED = 3              # plans mended for every form the beam did not find
EACH = 3                # plans kept of one arrangement
WISHES = 0.25           # cost of missing every soft wish, in `coherence` cost: to meet a tenth more, a plan may give 2.5 % more of its floor to corridors
WHOLE = 40              # spaces: a building of several storeys with more is only searched storey by storey
ROOMY = 1.05            # an upper storey may be this much longer and deeper than the first
LONGER = 0.3            # a written piece is as long as its rooms need; it may grow by this share and shrink by half


@dataclass
class Plan:
    """One option: a brief may have different corridor pieces in each, so every plan carries its own."""
    brief: Brief
    placement: Placement
    forms: dict[int, str]
    coherence: dict[str, float]
    by: str                                         # beam | cpsat: which one placed the rooms at last
    seed: int = 0
    checks: dict[str, tuple[bool, str]] = field(default_factory=dict)
    wishes: float = 1.0                             # share of the soft affinities met, by weight

    @property
    def cost(self) -> float:
        return round(self.coherence["cost"] + WISHES * (1 - self.wishes), 4)

    @property
    def ok(self) -> bool:
        return all(c[0] for c in self.checks.values())


# ----------------------------------------------------------------------------- the question

def form_of(brief: Brief) -> str | None:
    return (brief.circulation or {}).get("form")


def clear_width(brief: Brief) -> float:
    c = (brief.circulation or {}).get("corridor") or {}
    return float(c.get("w") or min((min(s.w, s.l) for s in brief.spaces if s.program == "corridor"), default=CLEAR))


def asks(brief: Brief, seed: int = 0) -> list[tuple[str | None, Brief]]:
    """(form, brief with its corridor pieces) for everything to look for. Form None: the brief says itself which corridors there are."""
    asked = form_of(brief)
    if asked not in (None, *JOINS):
        raise BriefInvalid([Problem("form", f"circulation.form is one of {', '.join(JOINS)}, not {asked}")])
    wall = door_spec(brief)["room"]["w"] + 2 * door_spec(brief)["jamb"]
    brief = replace(brief, contact_wall=brief.contact_wall or round(wall, 3))
    if brief.access == "graph" or any(s.program == "corridor" for s in brief.spaces) or brief.expanded:
        return [(None, _on_levels(prepare(brief)[0], seed))]
    return [(f, written(brief, f, seed)) for f in ((asked,) if asked else FAMILY)]


def _on_levels(brief: Brief, seed: int) -> Brief:
    """Every space on its storey, so that all generators read the same brief; a corridor on a storey meets others by an opening (M15b)."""
    levels = assign_levels(brief, seed, together=True)
    return replace(brief, spaces=[s if s.serves is not None else replace(s, wishes={**s.wishes, "level": levels[s.name]}) for s in brief.spaces])


def written(brief: Brief, form: str, seed: int = 0) -> Brief:
    """The brief with the corridor pieces of `form` on every storey. A contact to `corridor_0` cannot say which piece, so with several pieces the
    door rule stands for it: every room has a door to one of them (as for the chained corridors of M15b)."""
    circ = {k: v for k, v in (brief.circulation or {}).items() if k != "form"}
    wide = clear_width(brief)
    given = circ.get("corridor") or {}
    n = brief.levels or 1
    if form == "straight":
        plain = replace(brief, circulation={**circ, "corridor": {k: v for k, v in given.items() if k != "segments"} | {"w": wide, "l": 1.0 if not given else given["l"]}})
        ready = _on_levels(prepare(plain)[0], seed)
        if given:
            return ready
        long = _lengths(form, *_need(ready, wide))[0]
        return replace(ready, spaces=[replace(s, w=wide, l=long, tol=_tol(given)) if s.program == "corridor" else s for s in ready.spaces])
    joins = JOINS[form]
    m = len(JOINS[form]) if form == "ring" else len(joins) + 1
    plain = replace(brief, circulation={**circ, "corridor": {"w": wide, "l": 10.0, "segments": m, "tol": _tol(given)}})
    ready = _on_levels(prepare(plain)[0], seed)
    long = _lengths(form, *_need(ready, wide))
    names = {f"corridor_{k}_{i + 1}": (k, i) for k in range(n) for i in range(m)}
    halls = [Space(name=x, w=wide, l=long[i], h=ready.level_height, program="corridor", tol=_tol(given), wishes={"level": k, "generated": True, "segment": i + 1}) for x, (k, i) in names.items()]
    contacts = [c for c in ready.contacts if not (c[0] in names and c[1] in names)]
    contacts += [(f"corridor_{k}_{a + 1}", f"corridor_{k}_{b + 1}") for k in range(n) for a, b in joins]
    return replace(ready, spaces=[s for s in ready.spaces if s.name not in names] + halls, contacts=contacts)


def _tol(given: dict):
    return given.get("tol") or {"w": (0.0, 0.0), "l": (-0.5, LONGER)}


def _need(brief: Brief, wide: float) -> tuple[float, float, float]:
    """(wall the rooms of the fullest storey need, a room's longer side, the corridor's width), in metres."""
    need: dict[int, float] = {}
    deep = []
    for s in brief.spaces:
        if s.program in ("corridor", "void"):
            continue
        deep.append(max(s.w, s.l))
        for k in range(s.serves[0], s.serves[1] + 1) if s.serves else (int(s.wishes["level"]),):
            need[k] = need.get(k, 0.0) + min(s.w, s.l)
    return 1.06 * max(need.values(), default=6.0), sorted(deep)[len(deep) // 2] if deep else 4.0, wide


def _lengths(form: str, wall: float, room: float, wide: float) -> list[float]:
    """Lengths of the pieces, in metres: the wall they offer on both sides is the wall the rooms need, and where two pieces meet the corner is
    one room's, so a room's depth of wall is lost."""
    least = max(2.5 * wide, room)
    if form == "straight":
        out = [wall / 2]
    elif form == "L":
        out = [(wall + room) / 4] * 2
    elif form == "T":
        t = (wall + wide + 2 * room) / 2
        out = [0.6 * t, 0.4 * t]
    elif form == "U":
        t = (wall + 2 * room) / 2
        base = max(0.4 * t, 2 * wide + room)
        out = [base, (t - base) / 2, (t - base) / 2]
    elif form in ("tree", "cross"):
        t = (wall + 2 * wide + 4 * room) / 2
        base = max(0.5 * t, 2 * wide + 2 * room) if form == "tree" else 0.5 * t
        out = [base, (t - base) / 2, (t - base) / 2]
    else:                                           # a ring round a row of rooms
        long = max((wall - 2 * room) / 3 + wide, 2 * wide + room)
        out = [long, room, long, room]
    return [round(max(x, room if form == "ring" else least), 1) for x in out]


# ----------------------------------------------------------------------------- the search

def _stacked(brief: Brief, ways: _ways.Ways) -> _ways.Ways:
    """The same arrangement on every storey."""
    n, H = brief.levels or 1, level_height_mm(brief)
    if n == 1:
        return ways
    first = _ways.pieces(brief, 0)
    out = {}
    for k in range(n):
        for a, b in zip(first, _ways.pieces(brief, k), strict=True):
            out[b] = replace(ways[a], z=k * H)
    return out


def trimmed(brief: Brief, pl: Placement) -> Placement:
    """Corridors cut back to the last space they serve: an arm that goes on past it leads nowhere. Inside their length bands."""
    out = dict(pl)
    for s in brief.spaces:
        if s.program != "corridor":
            continue
        b = out[s.name]
        flat = b.w >= b.l
        lo, hi = b.interval("x" if flat else "y")
        ends = [q.interval("x" if flat else "y") for n, q in out.items() if n != s.name and any(contact_area(b, q, side) > 0 for side in SIDES[:4])]
        if not ends:
            continue
        least = max(s.band("l" if s.l >= s.w else "w")[0], min(b.w, b.l))
        a, z = max(lo, min(e[0] for e in ends)), min(hi, max(e[1] for e in ends))
        if z - a < least:                           # as short as it may be, from the side that is joined
            a, z = (lo, lo + least) if a == lo else (hi - least, hi) if z == hi else (a, min(hi, a + least))
        out[s.name] = replace(b, x=a, w=z - a) if flat else replace(b, y=a, l=z - a)
    return out


def _faults(brief: Brief, pl: Placement) -> int:
    from .doors import access_problems, plan_doors
    n = len(missing_contacts(brief, pl))
    if brief.circulation:
        doors, problems = plan_doors(brief, pl)
        n += len(problems) + len(access_problems(brief, pl, doors))
    return n


def _plans(brief: Brief, placements: list[Placement], by: str, seed: int) -> list[Plan]:
    """Those that pass everything, trimmed, the best first."""
    wide = 1000 * clear_width(brief)
    out = []
    for q in placements:
        ok, checks = preverify(brief, q)
        if not ok:
            continue
        cut = trimmed(brief, q)
        if (again := preverify(brief, cut))[0]:
            q, checks = cut, again[1]
        lay = _layout.from_placement(q)
        plan = Plan(brief, q, _shape.of_layout(brief, lay), _shape.coherence(brief, lay, wide), by, seed, checks, _wishes(brief, q))
        if not _round_nothing(plan):
            out.append(plan)
    return sorted(out, key=lambda x: x.cost)[:EACH]


def _wishes(brief: Brief, pl: Placement) -> float:
    if not any(a.strength not in affinity.HARD for a in affinity.expand(brief)):
        return 1.0
    return affinity.measure(brief, orient.best(brief, pl)[0] if orient.wants_facade(brief) else pl)["score"]


def _beam(job) -> tuple[list[Plan], int, Placement | None]:
    """(plans that pass, and when there is none: what the best of the others lacks, and that one)."""
    _, brief, ways, seed = job
    if ways and (brief.levels or 1) > 1 and not any(s.is_tall for s in brief.spaces) and not brief.envelope:
        if good := _by_storey(job):
            return good, 0, None
        if len(brief.spaces) > WHOLE:
            return [], 99, None
    if ways is None:
        found = beam_grown(brief, None, seed)
    else:
        # one order: where the beam finds no way on it is slow to give up, and the exact solver mends what it has in less time
        found = beam_multilevel(brief, BeamParams(ways_meet=True, doors_ahead=True, ahead_tries=1), seed, ways=ways)
    if good := _plans(brief, found, "beam", seed):
        return good, 0, None
    near = min(((_faults(brief, q), i) for i, q in enumerate(found)), default=None)
    return [], near[0] if near else 99, found[near[1]] if near else None


def _storey(brief: Brief, k: int) -> Brief:
    """Storey k as a brief of its own. Stairs and lifts are in it with the storey they pass through; a wish that reaches to another storey is not."""
    H = brief.level_height
    within = lambda e: not ({e.get("rule"), e.get("kind"), *e} & {"stack", "same_level", "ground", "top"})  # noqa: E731
    here = [replace(s, serves=(0, 0), h=H) if s.serves is not None else replace(s, wishes={**s.wishes, "level": 0}) for s in brief.spaces
            if (s.serves[0] <= k <= s.serves[1] if s.serves is not None else int(s.wishes["level"]) == k)]
    names = {s.name for s in here}
    here = [replace(s, affinities=tuple(e for e in s.affinities if within(e))) if s.affinities else s for s in here]
    return affinity.prune(replace(brief, name=f"{brief.name}_{k}", spaces=here, levels=1, envelope=None, affinities=[e for e in brief.affinities if within(e)],
                                  contacts=[c for c in brief.contacts if set(c) <= names], door_pairs=[c for c in brief.door_pairs if set(c) <= names]), names)


def _by_storey(job) -> list[Plan]:
    """A building storey by storey: the first with its stairs, the others round the stairs of the first and inside its outline. Each is a brief of a dozen or two rooms, which the
    beam and the exact solver manage; the whole at once is too much for both (M50 E)."""
    form, brief, ways, seed = job
    H = level_height_mm(brief)
    shafts = [s.name for s in brief.spaces if s.is_shaft]
    done: dict = {}
    by = "beam"
    for k in range(brief.levels or 1):
        b = _storey(brief, k)
        # the corridors stand over those of the first storey, which has moved and trimmed them, and beside its stairs
        laid = {n: replace(done[m], z=0) if k else ways[n] for m, n in zip(_ways.pieces(brief, 0), _ways.pieces(brief, k), strict=True)}
        held, limit, below = {}, None, None
        if k:
            first = [q for q in done.values() if q.z < H]
            held = {n: replace(done[n], z=0, h=H) for n in shafts if n in {s.name for s in b.spaces}}
            limit = {"w": round(ROOMY * max(q.x1 for q in first)), "l": round(ROOMY * max(q.y1 for q in first)), "h": H}
            below = [replace(q, z=0, h=H) for q in first]
        params = BeamParams(ways_meet=True, doors_ahead=True, ahead_tries=1)
        found = beam_search(b, params, seed + 100 * k, spaces=[s for s in b.spaces if s.name not in laid and s.name not in held], fixed=laid | held, context=below, envelope=limit, height=H,
                            normalise_output=not k, redim=False)
        plans = _plans(b, found, "beam", seed)
        if not plans:
            near = min(found, key=lambda q: _faults(b, q), default=None)
            plans, by = _mend(((form, replace(b, envelope=limit and {a: v / 1000 for a, v in limit.items()}), laid, seed), near, MEND), held), "cpsat"
        if not plans:
            return []
        done |= {n: replace(q, z=q.z + k * H) for n, q in plans[0].placement.items() if n not in held}
        if not k:
            done |= {n: replace(done[n], h=(brief.space(n).serves[1] + 1) * H) for n in shafts}
    return _plans(brief, [done], by, seed)


def _mend(args, held: Placement | None = None) -> list[Plan]:
    """The exact solver on the same arrangement of corridors, begun from a plan of the beam that lacks a few walls. One worker and a deterministic
    budget: the same plan every time, and more of them than several workers find by the clock."""
    (_, brief, ways, seed), hint, budget = args
    p = CpsatParams(k=1, time_limit=budget, per_solve_max=budget, workers=1, deterministic=True, ways_meet=ways is not None, first_only=True)
    first = solve_cpsat(brief, p, seed, hint=hint, ways=ways, fixed=held).placements
    if not first:
        return []
    # the first plan is a loose one: a little longer draws it together
    p = replace(p, first_only=False, time_limit=TIGHTEN, per_solve_max=TIGHTEN)
    return _plans(brief, solve_cpsat(brief, p, seed, hint=first[0], ways=ways, fixed=held).placements + first, "cpsat", seed)


def _jobs(brief: Brief, seed: int, tries: int) -> list[tuple]:
    """(form, brief with its pieces, where they stand or None, seed) for every search."""
    n = brief.levels or 1
    out = []
    for form, b in asks(brief, seed):
        want = tries if form else NAMED
        same = len({len(_ways.pieces(b, k)) for k in range(n)}) == 1 and _ways.pieces(b, 0) and (form or n == 1)
        found = _ways.arrangements(b, seed, want, 0, level_height_mm(b), envelope_mm(b), form or form_of(b)) if same and b.access != "graph" else []
        if form and not found:                      # no arrangement of this form fits the envelope
            continue
        for i in range(want if len(found) > 1 else min(want, 4)):
            out.append((form, b, _stacked(b, found[i % len(found)]) if found else None, seed + 101 * i))
    return out


def options(brief: Brief, seed: int = 0, k: int = 6, tries: int = TRIES, workers: int = 1, mend: float = MEND) -> list[Plan]:
    """Up to `k` plans that pass everything and differ: in the form of their circulation first, then in what touches what. The same seed, the same
    plans, whatever the number of workers. Empty when nothing passes."""
    jobs = _jobs(brief, seed, tries)
    asked = form_of(brief)
    with ProcessPoolExecutor(min(workers, os.cpu_count() or 1)) if workers > 1 and len(jobs) > 1 else nullcontext() as pool:
        each = pool.map if pool else map
        runs = list(each(_beam, jobs))
        found = [p for plans, *_ in runs for p in plans]
        have = {tuple(p.forms.values()) for p in found}
        # the exact solver is slow: only for what the beam did not find, and there on the plans that lack least
        todo: dict = {}
        for (plans, lacks, near), job in zip(runs, jobs):
            if near is None:                        # nothing to begin from: it was searched storey by storey, and mended there
                continue
            n = brief.levels or 1
            what = (job[0],) * n if job[0] else (_ways.form(job[2]),) if job[2] else ()
            if not plans and what not in have and job[1].access != "graph" and mend > 0:
                todo.setdefault(what, []).append((lacks, len(todo.get(what, ())), (job, near, mend)))
        todo = {w: [j for *_, j in sorted(v, key=lambda t: t[:2])] for w, v in todo.items()}
        while any(todo.values()):                   # a second round only for a brief that has no plan at all yet
            found += [p for plans in each(_mend, [j for v in todo.values() for j in v[:MENDED]]) for p in plans]
            if found:
                break
            todo = {w: v[MENDED:] for w, v in todo.items()}
    found = [p for p in found if not asked or set(p.forms.values()) == {asked}]
    found.sort(key=lambda p: p.cost)
    return _shape.pick(found, lambda p: tuple(p.forms.values()), lambda p: _touching(p), k)


def _round_nothing(p: Plan) -> bool:
    """The corridors of a storey close, but what they go round is no room and no courtyard."""
    for k, name in p.forms.items():
        halls = _ways.pieces(p.brief, k)
        joints = sum(any(contact_area(p.placement[a], p.placement[b], s) > 0 for s in SIDES[:4]) for i, a in enumerate(halls) for b in halls[i + 1:])
        if joints >= len(halls) > 2 and name != "ring":
            return True
    return False


def _touching(p: Plan) -> frozenset:
    """Which rooms touch which, the corridor pieces read as one: two plans may be cut into different pieces."""
    name = lambda n: "corridor" if p.brief.space(n).program == "corridor" else n  # noqa: E731
    items = list(p.placement.items())
    return frozenset(frozenset((name(a), name(b))) for i, (a, q) in enumerate(items) for b, r in items[i + 1:]
                     if name(a) != name(b) and any(contact_area(q, r, s) > 0 for s in SIDES))
