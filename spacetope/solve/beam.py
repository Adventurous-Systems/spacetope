"""Generator v1: beam search over incremental wall-to-wall attachment (single level, boxes only).

State = placement of a prefix of the spaces. Move = attach the next space to a free wall segment of a
placed space (opposite faces coincident), at one of a small set of alignment offsets, in either
orientation. Corridors may stretch within their length band to receive a room. Validity is an
integer interval test; topologicpy is never called here.
"""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field, replace

from .. import affinity as _aff
from .. import network
from ..brief import Brief, CIRCULATION, Space
from ..doors import closed_entries, corridor_opening_mm, door_rule, entry_need_mm, exterior_entries, required_overlap_mm, touch_ok
from ..levels import level_height_mm
from ..units import to_mm
from .ahead import Ahead, is_passage, spans
from .grid import Box, any_intersection, bounds, contact_area, overlap_len, touches

HSIDES = ("+x", "-x", "+y", "-y")


@dataclass
class BeamParams:
    beam_width: int = 16
    k: int = 8
    door_mm: int = 900
    rotate: bool = True
    jitter: float = 0.05           # seed-driven score noise for diversity
    w_required: float = 30.0
    w_access: float = 4.0
    w_contact_area: float = 0.3    # per m2
    w_perimeter: float = 2.0       # per m of bbox half-perimeter
    w_dev: float = 40.0            # per unit of summed fractional deviation (corridor stretch)
    w_dead: float = 0.25           # per m2 of bbox area not covered (sweep 2026-09-13: 0.25/100 -> dev 0.007, adj 1.0)
    w_stack: float = 3.0           # bonus for wall planes aligned with the level below
    attach_required_first: bool = True  # a space with placed required partners attaches only to them
    redim: bool = True
    pair_order: bool = True        # a room with a room partner is placed right after it, while the slot beside it is free (PLAN M15)
    w_frontage: float = 0.0        # per metre of projected frontage shortfall; measured 2026-09-20: shaping the score this way
                                   # makes the beam leave rooms off the corridor, so it is off; tight_corridors does the job
    tight_ratio: float = 0.75      # a corridor is tight when its partners' narrow sides need more than this share of its two sides (PLAN M15)
    w_affinity: float = 8.0        # per unit of soft weight for a touch/apart/stack/same_level affinity met (PLAN M20); 0 turns it off
    doors_ahead: bool | None = None  # drop moves after which a door the brief needs can no longer be made (M31 C1). None = always
                                   # under `access: graph`, elsewhere only when a plan made without it fails (`multilevel.doors_if_needed`)
    ahead_tries: int = 3           # orders tried when look-ahead finds no way on (M31), each with twice the beam of the one before
    ways_meet: bool = False        # circulation of several corridors that meet by openings (M50 C): they are laid first, in the order they meet and
                                   # never side by side, then the rooms wall by wall (`ways_order`). `rooms.options` sets it; off, nothing changes
    affinity_order: bool = True    # spaces joined by stack/touch group affinities are placed as one run after the corridors (M20)


@dataclass(frozen=True)
class Move:
    """One move of the beam, named (M18): attach `space` to `host` on `side`, turned or not, at alignment `align`
    (with the co-planar space `ref` for the flush kinds), produced by pass `pass_` of `moves`: `partner`
    (required partners first), `any` (any placed space), `graze` (door pairs allowed to graze; also the last
    resort that drops hard affinity rules). The first space of a level with nothing fixed is a `seed` move: no
    host, only its turn. A read-out of what the beam already does; it changes no placement."""
    space: str
    host: str | None
    side: str | None
    rot: bool
    align: str | None
    ref: str | None
    pass_: str
    offset: int | None = None  # align == "offset" only (M30 part E): steps of OFFSET_STEP_MM from the host's low end
    span: tuple[int, int] | None = None  # align == "span" only (M31 B): a passage's two ends, in mm from the host's low end

    def to_dict(self) -> dict:
        d = {"space": self.space, "host": self.host, "side": self.side, "rot": self.rot, "align": self.align,
             "ref": self.ref, "pass": self.pass_}
        if self.offset is not None:  # beam moves never carry it, so their records are unchanged
            d["offset"] = self.offset
        if self.span is not None:
            d["span"] = list(self.span)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Move":
        return cls(d["space"], d["host"], d["side"], bool(d["rot"]), d["align"], d["ref"], d["pass"], offset=d.get("offset"),
                   span=tuple(d["span"]) if d.get("span") else None)


# Alignment kinds in priority order (M18): when two give the same offset, the first names it. The `_out` kinds
# put the space end to end beyond a co-planar neighbour; the `stretch` kinds stretch a corridor to reach it.
ALIGN_KINDS = ("start", "end", "centre", "door_hi", "door_lo", "flush_lo", "flush_hi", "flush_lo_out", "flush_hi_out",
               "stretch_hi", "stretch_lo")
# M30 part E: a position that no kind above names (a `cpsat` layout, a drawing) is an `offset` move, at a whole number
# of these steps from the host's low end along the shared face. The beam never makes one; `derive` and `StepEnv` ask for
# them by name (`moves_named(..., at=)`).
OFFSET_STEP_MM = 100


@dataclass
class State:
    placed: dict[str, Box]
    score: float = 0.0
    key: tuple = field(default_factory=tuple)
    # aggregates for incremental scoring
    req_hit: int = 0
    area_mm2: int = 0
    access: frozenset = frozenset()
    dev_sum: float = 0.0
    aff: float = 0.0               # affinity term of the score (M20); 0 on briefs without searchable affinities
    hits: frozenset = frozenset()  # indices of the affinity items met so far (M20)
    moves: tuple = ()              # the named moves that built this state (M18); never read by the search


class AffinityTerms:
    """The affinities a beam search can score on a partial placement (PLAN M20), read from `affinity.search_items`
    and never from tags. `below` holds the finished level underneath by name, so `stack` can be judged when the
    upper room is placed. Values are in score units: a met item adds `w_affinity` x weight (a broken `avoid` or
    `never` subtracts it), a met `must touch` pair adds `w_required`."""

    def __init__(self, brief: Brief, items, p: "BeamParams", below: dict[str, Box] | None = None):
        self.H = level_height_mm(brief)
        self.below = below or {}
        self.items: list[tuple] = []
        self.by_name: dict[str, list[int]] = {}
        self.hard: dict[str, list[tuple]] = {}      # name -> (partner, kind, params): pairs that must not touch / must stay apart
        self.must_touch: dict[str, dict[str, int]] = {}
        self.stack_with: dict[str, set[str]] = {}
        self.grouped: set[str] = set()
        corridor = lambda n: brief.space(n).program == "corridor"
        for af in items:
            neg = af.strength in _aff.NEGATIVE
            must_pair = af.kind == "touch" and af.strength == "must" and len(af.others) == 1
            scale = p.w_required if must_pair else p.w_affinity * af.weight
            idx = len(self.items)
            self.items.append((af.kind, af.a, af.others, af.params, -scale if neg else scale))
            for n in (af.a, *af.others):
                self.by_name.setdefault(n, []).append(idx)
            if must_pair:
                o = af.others[0]
                need = to_mm(af.params["min"])
                self.must_touch.setdefault(af.a, {})[o] = need
                self.must_touch.setdefault(o, {})[af.a] = need
            if af.kind == "stack":
                self.grouped.add(af.a)
                self.grouped.update(af.others)
                for o in af.others:
                    self.stack_with.setdefault(af.a, set()).add(o)
                    self.stack_with.setdefault(o, set()).add(af.a)
            elif af.kind == "touch" and len(af.others) > 1:
                self.grouped.add(af.a)
                self.grouped.update(af.others)
            if af.strength in _aff.HARD and ((af.kind == "apart" and af.strength == "must") or (af.kind == "touch" and af.strength == "never")):
                for o in af.others:
                    if not corridor(af.a) and not corridor(o):
                        self.hard.setdefault(af.a, []).append((o, af.kind, af.params, af.kind == "apart"))
                        self.hard.setdefault(o, []).append((af.a, af.kind, af.params, af.kind == "apart"))

    @classmethod
    def of(cls, brief: Brief, p: "BeamParams", below: dict[str, Box] | None = None):
        """None when the brief has nothing to score (the search then runs exactly as before M20)."""
        if not p.w_affinity:
            return None
        items = _aff.search_items(brief)
        return cls(brief, items, p, below) if items else None

    def _hit(self, i: int, get) -> bool:
        kind, a, others, params, _ = self.items[i]
        A = get(a)
        if A is None:
            return False
        for o in others:
            B = get(o)
            if B is not None and _aff.holds(kind, params, A, B, self.H):
                return True
        return False

    def total(self, placed: dict[str, Box]) -> tuple[float, frozenset]:
        """Value and the set of items hit, judged on `placed` plus the level below."""
        below = self.below
        get = lambda n: placed[n] if n in placed else below.get(n)
        hits = frozenset(i for i, (kind, a, others, params, scale) in enumerate(self.items)
                         if (a in placed or any(o in placed for o in others)) and self._hit(i, get))
        return sum(self.items[i][4] for i in sorted(hits)), hits

    def delta(self, parent: State, name: str, box: Box) -> tuple[float, frozenset]:
        """Value and hit set after box `name` joins `parent` (only the items that mention `name` are looked at)."""
        placed, below, H = parent.placed, self.below, self.H
        get = lambda n: box if n == name else (placed[n] if n in placed else below.get(n))
        add = []
        for i in self.by_name.get(name, ()):
            if i in parent.hits:
                continue            # already hit: another partner cannot change an any-of item
            kind, a, others, params, scale = self.items[i]
            if a == name:
                if self._hit(i, get):
                    add.append(i)
            else:
                A = placed[a] if a in placed else below.get(a)
                if A is not None and _aff.holds(kind, params, A, box, H):
                    add.append(i)
        if not add:
            return 0.0, parent.hits
        return sum(self.items[i][4] for i in add), parent.hits | frozenset(add)

    def breaks_hard(self, placed: dict[str, Box], name: str, box: Box) -> bool:
        for other, kind, params, want_apart in self.hard.get(name, ()):
            B = placed[other] if other in placed else self.below.get(other)
            if B is not None and _aff.holds(kind, params, box, B, self.H) != want_apart:
                return True
        return False

    def partners(self, name: str) -> set[str]:
        return set(self.must_touch.get(name, ()))

    def min_overlap(self, name: str, other: str) -> int:
        return self.must_touch.get(name, {}).get(other, 0)

    def stack_boxes(self, name: str) -> list[Box]:
        return [self.below[o] for o in self.stack_names(name)]

    def stack_names(self, name: str) -> list[str]:
        """The spaces below whose boxes `stack_boxes` returns, in the same order (M18)."""
        return [o for o in sorted(self.stack_with.get(name, ())) if o in self.below]

    def group_run(self, order: list[Space]) -> list[Space]:
        """Rooms joined by stack / touch-group affinities, as one consecutive run right after the corridors and
        shafts (they keep their relative order)."""
        run = [s for s in order if s.name in self.grouped and s.program == "room"]
        if len(run) < 2:
            return order
        names = {s.name for s in run}
        rest = [s for s in order if s.name not in names]
        at = sum(1 for s in rest if s.program != "room")
        return rest[:at] + run + rest[at:]

    def has_hard_rules(self) -> bool:
        return bool(self.hard or self.must_touch)


def space_dev(brief: Brief, name: str, b: Box) -> float:
    if is_passage(brief, name):
        return 0.0             # its length follows from what it joins, within its band (M31 B)
    s = brief.space(name)
    nw, nl = s.nominal_mm("w"), s.nominal_mm("l")
    return min(abs(b.w - nw) / nw + abs(b.l - nl) / nl, abs(b.w - nl) / nl + abs(b.l - nw) / nw)


def _door_ok(a: Box, b: Box, door: int) -> bool:
    for s in HSIDES:
        u, v = touches(a, b, s)
        if u >= door and v > 0:
            return True
    return False


def _finish(brief: Brief, placed: dict[str, Box], p: BeamParams, req_hit: int, area: int, access: frozenset,
            dev_sum: float, ref_planes, aff: float | None = None) -> float:
    bb = bounds(placed.values())
    half_perim = (bb.w + bb.l) / 1000
    covered = sum(b.w * b.l for b in placed.values()) / 1e6
    dead = bb.w * bb.l / 1e6 - covered
    stack = 0.0
    if ref_planes:
        px, py = planes(placed.values())
        tot = len(px) + len(py)
        stack = (len(px & ref_planes[0]) + len(py & ref_planes[1])) / tot if tot else 0.0
    score = (p.w_required * req_hit + p.w_access * len(access) + p.w_contact_area * area / 1e6
             - p.w_perimeter * half_perim - p.w_dead * dead - p.w_dev * dev_sum + p.w_stack * stack)
    if closed := closed_entries(brief, placed):
        score -= p.w_required * len(closed)   # a closed outside entry weighs what a missing contact does (M30)
    return score if aff is None else score + aff


def state_from_placed(brief: Brief, placed: dict[str, Box], p: BeamParams, ref_planes=None, aff: "AffinityTerms | None" = None) -> State:
    """Full (non-incremental) evaluation; used for initial states and after a corridor stretch."""
    names = list(placed)
    req = brief.required_pairs()
    area, hit = 0, 0
    pairs = set()
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            for s in HSIDES:
                ar = contact_area(placed[a], placed[b], s)
                if ar:
                    area += ar; pairs.add(frozenset((a, b)))
    hit = sum(1 for pr in req if pr in pairs)
    circ = [n for n in names if brief.space(n).program in CIRCULATION]
    access = frozenset(n for n in names if brief.space(n).program == "room" and any(_door_ok(placed[n], placed[c], p.door_mm) for c in circ))
    dev_sum = sum(space_dev(brief, n, b) for n, b in placed.items())
    if aff is None:
        return State(placed, _finish(brief, placed, p, hit, area, access, dev_sum, ref_planes), contacts_key(placed), hit, area, access, dev_sum)
    av, hits = aff.total(placed)
    return State(placed, _finish(brief, placed, p, hit, area, access, dev_sum, ref_planes, av), contacts_key(placed), hit, area, access, dev_sum, av, hits)


def extend_state(brief: Brief, parent: State, new: dict[str, Box], name: str, p: BeamParams, ref_planes=None,
                 aff: "AffinityTerms | None" = None, move: Move | None = None) -> State:
    """Score `new` = parent.placed + box `name` incrementally. Falls back to a full evaluation when
    an existing box changed (corridor stretch). `move`, when given, is appended to the state's history (M18)."""
    st = _extend_state(brief, parent, new, name, p, ref_planes, aff)
    st.moves = parent.moves + (move,) if move is not None else parent.moves
    return st


def _extend_state(brief: Brief, parent: State, new: dict[str, Box], name: str, p: BeamParams, ref_planes=None,
                  aff: "AffinityTerms | None" = None) -> State:
    for n, b in parent.placed.items():
        if new[n] != b:
            return state_from_placed(brief, new, p, ref_planes, aff)   # full recompute, affinity term included
    box = new[name]
    req = brief.required_pairs()
    area, hit = parent.area_mm2, parent.req_hit
    access = set(parent.access)
    sp = brief.space(name)
    touched = set()
    for n, b in parent.placed.items():
        for s in HSIDES:
            ar = contact_area(box, b, s)
            if ar:
                area += ar; touched.add(n)
    hit += sum(1 for n in touched if frozenset((name, n)) in req)
    if sp.program == "room":
        if any(_door_ok(box, parent.placed[c], p.door_mm) for c in touched if brief.space(c).program in CIRCULATION):
            access.add(name)
    elif sp.is_circulation:
        for n in touched:
            if brief.space(n).program == "room" and n not in access and _door_ok(box, parent.placed[n], p.door_mm):
                access.add(n)
    dev_sum = parent.dev_sum + space_dev(brief, name, box)
    access = frozenset(access)
    key = set(parent.key)
    for n in touched:
        for s in HSIDES:
            if contact_area(box, parent.placed[n], s) > 0:
                key.add((name, s, n) if name <= n else (n, OPPOSITE_H[s], name))
    if aff is None:
        return State(new, _finish(brief, new, p, hit, area, access, dev_sum, ref_planes), frozenset(key), hit, area, access, dev_sum)
    d, hits = aff.delta(parent, name, box)
    av = parent.aff + d
    return State(new, _finish(brief, new, p, hit, area, access, dev_sum, ref_planes, av), frozenset(key), hit, area, access, dev_sum, av, hits)


def dims(space: Space, rotated: bool, height: int | None = None, length: int | None = None) -> tuple[int, int, int]:
    # the level-height override applies to floor-bound spaces; a shaft keeps its span height (M7)
    h = space.nominal_mm("h") if (space.is_shaft or not height) else height
    w, l = space.nominal_mm("w"), (length or space.nominal_mm("l"))   # `length`: a tight corridor starts longer (M15)
    return (l, w, h) if rotated else (w, l, h)


def planes(boxes) -> tuple[set[int], set[int]]:
    xs, ys = set(), set()
    for b in boxes:
        xs.update((b.x, b.x1)); ys.update((b.y, b.y1))
    return xs, ys


def order_spaces(brief: Brief, rng: random.Random, spaces: list[Space] | None = None) -> list[Space]:
    req = {}
    for a, b in brief.contacts:
        req[a] = req.get(a, 0) + 1
        req[b] = req.get(b, 0) + 1
    tiers: dict[tuple, list[Space]] = {}
    for s in (spaces if spaces is not None else brief.spaces):
        tier = (0 if s.program == "corridor" else 1 if s.is_circulation else 2, -req.get(s.name, 0))
        tiers.setdefault(tier, []).append(s)
    out = []
    for t in sorted(tiers):
        group = tiers[t]
        group.sort(key=lambda s: -(s.w * s.l))
        # small seed-driven perturbation: swap neighbours within a tier
        for i in range(len(group) - 1):
            if rng.random() < 0.3:
                group[i], group[i + 1] = group[i + 1], group[i]
        out.extend(group)
    return out


def pair_adjacent(brief: Brief, order: list[Space], extra=()) -> list[Space]:
    """PLAN M15: rooms that must touch each other are placed as one contiguous run, walked from an end of their
    chain (lab, prep room, lab; imaging, x-ray, control room). Each usually also needs the corridor, and the only
    position touching both is the slot beside the partner on the corridor's side. Placed apart, other rooms take
    that slot; placed hub-first, the hub can land at the corridor's end with one free side (both measured)."""
    import networkx as nx
    names = [s.name for s in order]
    g = nx.Graph()
    g.add_edges_from((a, b) for a, b in (*brief.contacts, *extra) if a in names and b in names
                     and brief.space(a).program == "room" and brief.space(b).program == "room")
    if g.number_of_edges() == 0:
        return list(order)
    by_name = {s.name: s for s in order}
    out = list(names)
    for comp in sorted(nx.connected_components(g), key=lambda c: min(names.index(n) for n in c)):
        sub = g.subgraph(comp)
        ends = sorted((n for n in comp if sub.degree(n) == 1), key=names.index) or sorted(comp, key=names.index)
        run = list(nx.dfs_preorder_nodes(sub, ends[0]))
        at = min(out.index(n) for n in comp)
        out = [n for n in out if n not in comp]
        out[at:at] = run
    return [by_name[n] for n in out]


def links(brief: Brief) -> list[tuple[str, str]]:
    """The graph a plan grows along (M30 B): the door pairs under `access: graph`, else the named contacts."""
    if brief.access == "graph":
        return [(f.space, t) for f in door_rule(brief).fronts for t in f.targets]
    return list(brief.contacts)


def growth_order(brief: Brief, rng: random.Random, spaces: list[Space], grow: str, fixed=()) -> list[Space]:
    """Hub, core and coalesce (M30 B): a seed, then outward along `links`, breadth first, the best connected and then
    the largest neighbour first, with the same seed-driven swaps as `order_spaces`. The seed is the passable space
    with the most links (`hub`), the stairs and lifts (`core`), or the largest room (`coalesce`). `fixed` names the
    boxes already on this level (shafts from below), which `core` starts from. `network` (M31) starts from the middle a
    ring goes round, or the best connected passable space, and places every passable space before the first room. Spaces no link reaches start again
    from the same rule."""
    names = {s.name: s for s in spaces}
    near: dict[str, set[str]] = {}
    for a, b in links(brief):
        near.setdefault(a, set()).add(b)
        near.setdefault(b, set()).add(a)
    area = lambda n: brief.space(n).w * brief.space(n).l
    degree = lambda n: len(near.get(n, ()))

    def seeds(left: list[str]) -> list[str]:
        if grow == "core":
            cores = [n for n in left if brief.space(n).is_vertical]
            if cores:
                return sorted(cores, key=lambda n: (brief.space(n).program != "stair", -degree(n)))
        if grow == "coalesce":
            rooms = [n for n in left if brief.space(n).program == "room"]
            return [max(rooms or left, key=area)]
        return [max(left, key=lambda n: (brief.space(n).passable, degree(n), -area(n)))]

    if grow == "network":
        return [names[n] for n in _network_order(brief, rng, names, near, area, degree, fixed)]
    out: list[str] = []
    seen: set[str] = set()
    queue = [n for n in fixed if grow == "core" and brief.space(n).is_vertical]
    while len(out) < len(names):
        if not queue:
            queue = seeds([n for n in names if n not in seen])
        seen.update(queue)
        while queue:
            n = queue.pop(0)
            if n in names:
                out.append(n)
            nxt = sorted((m for m in near.get(n, ()) if m in names and m not in seen), key=lambda m: (-degree(m), -area(m), m))
            for i in range(len(nxt) - 1):
                if rng.random() < 0.3:
                    nxt[i], nxt[i + 1] = nxt[i + 1], nxt[i]
            seen.update(nxt)
            queue += nxt
    return [names[n] for n in out]


def _network_order(brief: Brief, rng: random.Random, names, near, area, degree, fixed) -> list[str]:
    """Passages first, or rooms take the wall a passage needs to go on. Then the rooms of one passage after another, each
    with the seed-driven swaps of the other ways of growing. A room between two passages waits for the later one."""
    mid = network.centre(brief)
    on = [n for n in names if brief.space(n).passable or n == mid]
    whole = {n: {m for p in brief.contacts if n in p for m in p} - {n} for n in on}      # the middle has contacts, not doors
    first = ([mid] if mid in names else []) or sorted((n for n in on if whole[n] & set(fixed)), key=lambda n: (-degree(n), n))[:1]
    out: list[str] = []
    while len(out) < len(on):
        queue = first or [max((n for n in on if n not in out), key=lambda n: (degree(n), -area(n)))]
        first = []
        while queue:
            n = queue.pop(0)
            if n in out:
                continue
            out.append(n)
            nxt = sorted((m for m in whole[n] if m in whole and m not in out), key=lambda m: (-degree(m), -area(m), m))
            for i in range(len(nxt) - 1):
                if rng.random() < 0.3:
                    nxt[i], nxt[i + 1] = nxt[i + 1], nxt[i]
            queue = nxt[:1] + queue + nxt[1:] if mid in names or mid in fixed else queue + nxt    # round a ring; outward in a tree
    rank = {n: i for i, n in enumerate(out)}
    rooms = [n for n in names if n not in rank]
    rooms.sort(key=lambda n: (max((rank[m] for m in near.get(n, ()) if m in rank), default=len(rank)), -degree(n), -area(n), n))
    for i in range(len(rooms) - 1):
        if rng.random() < 0.3:
            rooms[i], rooms[i + 1] = rooms[i + 1], rooms[i]
    return out + rooms


def ways_order(brief: Brief, rng: random.Random, order: list[Space]) -> list[Space]:
    """Corridors that meet, then rooms (M50 C). The corridors outward from the one that meets most others, so that each has a placed one to join and the
    last of a ring closes it. Then the room with the most walls to rooms already placed, then the most contacts, then as `order` has it: a
    room that waits for its neighbours loses the one place where it touches all of them."""
    by = {s.name: s for s in order}
    near: dict[str, set[str]] = {n: set() for n in by}
    for a, b in brief.contacts:
        if a in by and b in by:
            near[a].add(b)
            near[b].add(a)
    halls = [s.name for s in order if s.program == "corridor"]
    out: list[str] = []
    while len(out) < len(halls):
        queue = [max((n for n in halls if n not in out), key=lambda n: (len(near[n] & set(halls)), max(by[n].w, by[n].l)))]
        while queue:
            n = queue.pop(0)
            if n not in out:
                out.append(n)
                nxt = sorted(m for m in near[n] & set(halls) if m not in out)
                rng.shuffle(nxt)
                queue += nxt
    left = [s.name for s in order if s.program != "corridor"]
    laid: set[str] = set(out)
    rooms = lambda n: {m for m in near[n] if by[m].program == "room"}
    while left:
        n = max(left, key=lambda m: (by[m].is_circulation, len(rooms(m) & laid), len(near[m]), -left.index(m)))
        left.remove(n)
        laid.add(n)
        out.append(n)
    return [by[n] for n in out]


def placing_order(brief: Brief, rng: random.Random, spaces: list[Space] | None, p: "BeamParams", grow: str,
                  aff: "AffinityTerms | None", fixed=()) -> list[Space]:
    """The order `beam_search` places a level's spaces in (shared with `StepEnv`). `grow: corridor` is the order from
    before M30, with its room pairs and affinity runs; the other ways of growing follow the door graph instead."""
    if grow != "corridor":
        return growth_order(brief, rng, list(brief.spaces if spaces is None else spaces), grow, fixed)
    order = order_spaces(brief, rng, spaces)
    if p.pair_order:
        order = pair_adjacent(brief, order, _must_pairs(aff))
    if aff is not None and p.affinity_order:
        order = aff.group_run(order)
    return ways_order(brief, rng, order) if p.ways_meet else order


def start_lengths(brief: Brief, order: list[Space], envelope: dict[str, int] | None, p: "BeamParams", grow: str) -> dict[str, int]:
    """Lengths corridors and hubs start at, in mm: `tight_corridors`, and when the plan does not grow from a corridor,
    each passable room whose neighbours' narrow sides need more than `tight_ratio` of its four walls, less the
    stretch an outside entry keeps (M30 B: the M15 sum with four sides). Never outside the space's own band."""
    # under `access: graph` a passage takes rooms on any side and any way round, so no corridor is "tight" (M31)
    out = tight_corridors(brief, order, envelope, p) if brief.access != "graph" else {}
    if grow == "corridor":
        return out
    keep = set(exterior_entries(brief))
    for s in order:
        if s.program != "room" or not s.passable:
            continue
        near = {b if a == s.name else a for a, b in links(brief) if s.name in (a, b)}
        demand = sum(min(brief.space(n).nominal_mm("w"), brief.space(n).nominal_mm("l")) for n in near)
        demand += entry_need_mm(brief) if s.name in keep else 0
        w, l, limit = s.nominal_mm("w"), s.nominal_mm("l"), s.band("l")[1]
        if envelope is not None:
            limit = min(limit, max(envelope["w"], envelope["l"]))
        if demand > p.tight_ratio * 2 * (w + l):
            out[s.name] = max(l, min(limit, int(demand * 1.06 / 2) - w))
    return out


def tight_corridors(brief: Brief, spaces: list[Space], envelope: dict[str, int] | None, p: "BeamParams") -> dict[str, int]:
    """PLAN M15: corridors whose required partners, narrow side on, need more than `tight_ratio` of the two long sides
    the corridor can ever offer. Returns {corridor: length to start at in mm}. On these corridors spaces attach narrow
    side on only, and the corridor starts long enough for them instead of stretching room by room."""
    out: dict[str, int] = {}
    names = {s.name for s in spaces}
    corridors = [c for c in spaces if c.program == "corridor"]
    # spaces that need a corridor but name no particular one: every room when the brief has circulation (rule D8),
    # and shafts on a chained spine. They fall to whichever segment takes them, so share them out (M15b).
    explicit = {a for a, b in brief.contacts for a in (a, b) if brief.space(a).program == "corridor"}
    # under `access: graph` nothing is shared out: every door is a contact (M30)
    shared = [s for s in spaces if (s.program == "room" and brief.circulation) or s.is_vertical] if brief.access != "graph" else []
    shared = [s for s in shared if not any(frozenset((s.name, c.name)) in {frozenset(q) for q in brief.contacts} for c in corridors)]
    share = sum(min(s.nominal_mm("w"), s.nominal_mm("l")) for s in shared) // max(1, len(corridors))
    for c in corridors:
        partners = [brief.space(b if a == c.name else a) for a, b in brief.contacts if c.name in (a, b)]
        demand = sum(min(s.nominal_mm("w"), s.nominal_mm("l")) for s in partners
                     if (s.name in names or s.is_shaft) and s.program != "corridor")
        demand += share
        limit = c.band("l")[1]
        if envelope is not None:
            limit = min(limit, max(envelope["w"], envelope["l"]))
        if c.wishes.get("segment"):
            # a chained spine exists because one straight corridor could not carry the level: frontage is scarce by
            # construction, so its segments take spaces narrow side on. They keep their nominal length and stretch
            # as rooms arrive, because an L only fits the envelope if each arm stops where the other begins (M15b).
            out[c.name] = c.nominal_mm("l")
            continue
        if limit <= 0 or demand / (2 * limit) <= p.tight_ratio:
            continue
        out[c.name] = max(c.nominal_mm("l"), min(limit, int(demand / 2 * 1.06) // 100 * 100 + 100))
    return out


def frontage_shortfall(brief: Brief, placed: dict[str, Box], remaining: list[Space], envelope: dict[str, int] | None,
                       reserve: float = 0.08) -> float:
    """Metres of corridor wall the unplaced spaces will lack. For each placed corridor: the wall still free on its two
    long sides if it stretched to its limit, less a reserve for alignment gaps, against the narrow nominal side of every
    unplaced space that must touch it. On a loose brief this is zero throughout; on a tight one it charges every metre
    a space spends beyond its narrow side, from the first step, which is what turns rooms and stairs narrow side on."""
    if not remaining:
        return 0.0
    short = 0
    rem = {s.name: s for s in remaining}
    for cname, cbox in placed.items():
        cs = brief.space(cname)
        if cs.program != "corridor":
            continue
        demand = 0
        for a, b in brief.contacts:
            other = b if a == cname else a if b == cname else None
            if other is None:
                continue
            if other in rem:
                o = rem[other]
                demand += min(o.nominal_mm("w"), o.nominal_mm("l"))   # the beam places at nominal size
            elif other in placed and not any(touches(cbox, placed[other], sd)[0] for sd in HSIDES):
                o = brief.space(other)                                 # placed off its corridor: the need has not gone away
                demand += min(o.nominal_mm("w"), o.nominal_mm("l"))
        if demand == 0:
            continue
        along_y = cbox.l >= cbox.w
        limit = cs.band("l")[1]
        if envelope is not None:
            limit = min(limit, envelope["l"] if along_y else envelope["w"])
        used = 0
        for n, b in placed.items():
            if n == cname:
                continue
            for side in (("+x", "-x") if along_y else ("+y", "-y")):
                used += touches(cbox, b, side)[0]
        short += max(0, demand - (int(2 * limit * (1.0 - reserve)) - used))
    return short / 1000.0


OPPOSITE_H = {"+x": "-x", "-x": "+x", "+y": "-y", "-y": "+y"}


def contacts_key(placed: dict[str, Box]) -> frozenset:
    """Relation key: (a, side_of_a, b) for every touching pair with a <= b (name order)."""
    names = sorted(placed)
    key = set()
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            for s in HSIDES:
                if contact_area(placed[a], placed[b], s) > 0:
                    key.add((a, s, b))
    return frozenset(key)


def evaluate(brief: Brief, placed: dict[str, Box], p: BeamParams, ref_planes: tuple[set[int], set[int]] | None = None) -> float:
    """Full evaluation of a placement (see state_from_placed)."""
    return state_from_placed(brief, placed, p, ref_planes).score


def offsets_for(target: Box, other_boxes: list[Box], axis: str, length: int, min_overlap: int,
                plane: tuple[str, int] | None = None) -> list[int]:
    """Alignment offsets along `axis`: target ends, centre, door-minimum overlaps, and the ends of
    boxes that already sit on the same plane (corner alignment with co-planar neighbours only)."""
    return [off for off, _, _ in named_offsets_for(target, other_boxes, axis, length, min_overlap, plane)]


def _offset_names(target: Box, other_boxes: list[Box], axis: str, length: int, min_overlap: int,
                  plane: tuple[str, int] | None = None, names: list | None = None) -> dict[int, tuple[str, object]]:
    """Every candidate offset with the first (kind, ref) in priority order that gives it (M18). Unfiltered."""
    lo, hi = target.interval(axis)
    found: dict[int, tuple[str, object]] = {}
    for off, kind in ((lo, "start"), (hi - length, "end"), (lo + (hi - lo - length) // 2, "centre"),
                      (hi - min_overlap, "door_hi"), (lo + min_overlap - length, "door_lo")):
        found.setdefault(off, (kind, None))
    coplanar = []
    for i, b in enumerate(other_boxes):
        if plane is not None:
            pax, pc = plane
            if b.interval(pax)[0] != pc and b.interval(pax)[1] != pc:
                continue
        coplanar.append((names[i] if names is not None else i, *b.interval(axis)))
    for kind, f in (("flush_lo", lambda blo, bhi: blo), ("flush_hi", lambda blo, bhi: bhi - length),
                    ("flush_lo_out", lambda blo, bhi: blo - length), ("flush_hi_out", lambda blo, bhi: bhi)):
        for ref, blo, bhi in coplanar:
            found.setdefault(f(blo, bhi), (kind, ref))
    return found


def named_offsets_for(target: Box, other_boxes: list[Box], axis: str, length: int, min_overlap: int,
                      plane: tuple[str, int] | None = None, names: list | None = None) -> list[tuple[int, str, object]]:
    """`offsets_for` with a name per offset (M18): `(offset, kind, ref)`, sorted by offset. `kind` is the first of
    ALIGN_KINDS that gives the offset; `ref` is the co-planar box a flush kind lines up with (its name from
    `names`, else its index in `other_boxes`), None otherwise. Same offsets as `offsets_for`, in the same order."""
    lo, hi = target.interval(axis)
    found = _offset_names(target, other_boxes, axis, length, min_overlap, plane, names)
    return [(c, *found[c]) for c in sorted(found) if overlap_len((c, c + length), (lo, hi)) >= min_overlap]


def stretch_corridor(cor: Box, axis: str, need: tuple[int, int], band: tuple[int, int]) -> Box | None:
    """Extend a corridor along its long axis to cover interval `need`, within its length band."""
    lo, hi = cor.interval(axis)
    nlo, nhi = min(lo, need[0]), max(hi, need[1])
    if (nlo, nhi) == (lo, hi):
        return cor
    if nhi - nlo > band[1]:
        return None
    if axis == "x":
        return Box(nlo, cor.y, cor.z, nhi - nlo, cor.l, cor.h)
    return Box(cor.x, nlo, cor.z, cor.w, nhi - nlo, cor.h)


def moves(brief: Brief, state: State, space: Space, p: BeamParams, height: int | None = None,
          envelope: dict[str, int] | None = None, context: list[Box] | None = None,
          level_z: int | None = None, tight: dict[str, int] | None = None,
          aff: AffinityTerms | None = None, grow: str = "corridor") -> list[dict[str, Box]]:
    return [new for _, new in moves_named(brief, state, space, p, height, envelope, context, level_z, tight, aff, grow=grow)]


def moves_named(brief: Brief, state: State, space: Space, p: BeamParams, height: int | None = None,
                envelope: dict[str, int] | None = None, context: list[Box] | None = None,
                level_z: int | None = None, tight: dict[str, int] | None = None,
                aff: AffinityTerms | None = None, at: dict | None = None,
                grow: str = "corridor") -> list[tuple[Move, dict[str, Box]]]:
    """The placements `moves` returns, in the same order, each with its `Move` (M18). A move that leaves an outside
    entry without a door's width of outside wall is dropped, unless every move does (M30 A). Only `grow: corridor`
    keeps rooms off a corridor's ends (M30 B).

    `at` (M30 part E; None for the beam) asks for `offset` moves instead of the named ones: {(host, side): steps}, each
    step a whole number of OFFSET_STEP_MM from the host's low end along the face. A step where a named move is
    offered is skipped (that move is named). Such a move describes a layout that already exists, so the beam's habits do
    not bind it: a room may stand at a corridor's end, lie wide side on along a tight corridor, or touch a wall by less
    than a door where no door is asked for. The passes and every other check are the beam's."""
    out = _all_moves_named(brief, state, space, p, height, envelope, context, level_z, tight, aff, at, grow)
    if exterior_entries(brief):
        return [mv for mv in out if not closed_entries(brief, mv[1])] or out
    return out


def _all_moves_named(brief, state, space, p, height, envelope, context, level_z, tight, aff, at, grow) -> list[tuple[Move, dict[str, Box]]]:
    placed = state.placed
    orientations = [False, True] if (p.rotate and space.w != space.l) else [False]
    others = list(placed.values())
    partners = {b if a == space.name else a for a, b in brief.contacts if space.name in (a, b)}
    if aff is not None:
        partners |= aff.partners(space.name)       # a `must touch` pair attaches like a required pair (M20)
    restrict = p.attach_required_first and bool(partners & set(placed))
    targets = [n for n in placed if n in partners] if restrict else list(placed)
    out = _moves_to_named(brief, state, space, p, targets, others, orientations, height, envelope, context, level_z,
                          tight=tight, aff=aff, pass_="partner" if restrict else "any", at=at, grow=grow)
    if at is None and brief.access == "graph" and space.program == "corridor":
        out += _span_moves(brief, placed, space, p, targets, height, envelope, context, level_z)
        out = [mv for mv in out if not _alongside(brief, space.name, mv[1])] or out
    elif at is None and p.ways_meet and space.program == "corridor":
        out = [mv for mv in out if not _alongside(brief, space.name, mv[1])]
    if not out and restrict:  # required partner has no free face: fall back to any placed space
        out = _moves_to_named(brief, state, space, p, [n for n in placed if n not in partners], others, orientations,
                              height, envelope, context, level_z, tight=tight, aff=aff, pass_="any", at=at, grow=grow)
    if not out:  # last resort: allow a door pair to graze, which door planning will then report
        out = _moves_to_named(brief, state, space, p, list(placed), others, orientations, height, envelope, context,
                              level_z, enforce_doors=False, tight=tight, aff=aff, pass_="graze", at=at, grow=grow)
    if not out and aff is not None and aff.has_hard_rules():
        # every move broke a hard rule: keep the beam alive and let the `affinities` check (the backstop) decide
        out = _moves_to_named(brief, state, space, p, list(placed), others, orientations, height, envelope, context,
                              level_z, enforce_doors=False, tight=tight, aff=aff, hard=False, pass_="graze", at=at, grow=grow)
    elif at is not None:  # the beam grazes only as a last resort; a given layout may graze anywhere
        out = out + [mv for mv in _moves_to_named(brief, state, space, p, list(placed), others, orientations, height,
                                                  envelope, context, level_z, enforce_doors=False, tight=tight, aff=aff,
                                                  pass_="graze", at=at, only_graze=True, grow=grow) if mv not in out]
    return out


def _alongside(brief: Brief, name: str, placed: dict[str, Box]) -> bool:
    """The passage runs side by side with another: one wide passage, where the brief asks for two that meet (M31 B, M50 C)."""
    box = placed[name]
    for n, o in placed.items():
        if n != name and brief.space(n).program == "corridor" and (box.w >= box.l) == (o.w >= o.l):
            if any(touches(box, o, s)[0] for s in (("+y", "-y") if box.w >= box.l else ("+x", "-x"))):
                return True
    return False


def _span_moves(brief, placed, space, p, targets, height, envelope, context, level_z) -> list[tuple[Move, dict[str, Box]]]:
    """M31 B: a passage laid along one of `targets` at a length that fits what is already there (`ahead.spans`)."""
    out: list[tuple[Move, dict[str, Box]]] = []
    links = {n: required_overlap_mm(brief, space.name, n, p.door_mm) for n in placed}
    for host, side, span, box in spans(brief, space.name, targets, placed, dims(space, False, height)[2], level_z):
        if (any_intersection(box, list(placed.values())) or touches(placed[host], box, side)[0] < links[host]
                or any(not touch_ok(brief, space.name, box, n, o, p.door_mm) for n, o in placed.items())):
            continue
        new = {**placed, space.name: box}
        if envelope is not None:
            bb = bounds(list(new.values()) + (context or []))
            if bb.w > envelope["w"] or bb.l > envelope["l"]:
                continue
        out.append((Move(space.name, host, side, side in ("+y", "-y"), "span", None, "partner", span=span), new))
    return out


def _moves_to(brief, state, space, p, targets, others, orientations, height, envelope, context, level_z=None,
              enforce_doors=True, tight=None, aff=None, hard=True) -> list[dict[str, Box]]:
    return [new for _, new in _moves_to_named(brief, state, space, p, targets, others, orientations, height, envelope,
                                              context, level_z, enforce_doors, tight, aff, hard)]


def _moves_to_named(brief, state, space, p, targets, others, orientations, height, envelope, context, level_z=None,
                    enforce_doors=True, tight=None, aff=None, hard=True, pass_="any", at=None,
                    only_graze=False, grow="corridor") -> list[tuple[Move, dict[str, Box]]]:
    out: list[tuple[Move, dict[str, Box]]] = []
    placed = state.placed
    # names of `others` for the flush kinds' reference space: `moves` passes list(placed.values())
    other_names = list(placed) if len(others) == len(placed) else [None] * len(others)
    stack_boxes = aff.stack_boxes(space.name) if aff is not None else ()
    if stack_boxes:
        others = list(others) + stack_boxes       # a stack partner on the level below offers its edges as alignment positions
        other_names = other_names + aff.stack_names(space.name)
    for pname in targets:
        pbox = placed[pname]
        pspace = brief.space(pname)
        for side in HSIDES:
            if at is not None and (pname, side) not in at:
                continue
            for rot in orientations:
                sw, sl, sh = dims(space, rot, height, (tight or {}).get(space.name))
                blocked = False                                           # tight corridor: narrow side on only (M15)
                if tight and pname in tight and pspace.program == "corridor" and space.program != "corridor" and sw != sl:
                    along = sl if side in ("+x", "-x") else sw          # the side this space would lay along the corridor
                    blocked = along != min(sw, sl)
                if blocked and at is None:
                    continue  # an offset move (M30 part E) describes a given layout, so this beam heuristic does not bind it
                # place on the level being assembled; a tall shaft target starts below it (M7)
                z = level_z if level_z is not None else pbox.z
                if side in ("+x", "-x"):
                    axis, length = "y", sl
                    x = pbox.x1 if side == "+x" else pbox.x - sw
                else:
                    axis, length = "x", sw
                    y = pbox.y1 if side == "+y" else pbox.y - sl
                if grow == "corridor" and not p.ways_meet and pspace.program == "corridor" and space.program == "room":
                    long_axis = "y" if pbox.l >= pbox.w else "x"
                    if (side in ("+y", "-y") and long_axis == "y") or (side in ("+x", "-x") and long_axis == "x"):
                        if at is None:
                            continue  # rooms do not cap a corridor's ends; the corridor must stay stretchable
                        blocked = True  # a given layout may: cpsat puts rooms there since M42, and no named move is offered
                min_ov = required_overlap_mm(brief, space.name, pname, p.door_mm)
                if aff is not None:
                    min_ov = max(min_ov, aff.min_overlap(space.name, pname))
                # corridor may stretch to receive the room: widen the candidate set beyond its ends
                stretchable = pspace.program == "corridor" and (axis == ("y" if pbox.l >= pbox.w else "x"))
                target = pbox
                plane_axis = "x" if side in ("+x", "-x") else "y"
                plane_coord = x if side in ("+x", "-x") else y
                plane = (plane_axis, plane_coord + (sw if side == "-x" else sl if side == "-y" else 0))
                named = _offset_names(target, others, axis, length, min_ov, plane, other_names)
                lo_t, hi_t = target.interval(axis)
                cand_offsets = sorted(c for c in named if overlap_len((c, c + length), (lo_t, hi_t)) >= min_ov)
                if stretchable:
                    lo, hi = pbox.interval(axis)
                    cand_offsets = sorted(set(cand_offsets) | {hi, lo - length})
                    named.setdefault(hi, ("stretch_hi", None))
                    named.setdefault(lo - length, ("stretch_lo", None))
                steps = {}
                if at is not None:  # offset moves only, at the steps asked for, where no kind names the position
                    steps = {lo_t + n * OFFSET_STEP_MM: n for n in at[(pname, side)]}
                    steps = {c: n for c, n in steps.items() if (blocked or only_graze or c not in cand_offsets) and (
                        stretchable or overlap_len((c, c + length), (lo_t, hi_t)) >= min_ov)}
                    cand_offsets = sorted(steps)
                for off in cand_offsets:
                    if side in ("+x", "-x"):
                        box = Box(x, off, z, sw, sl, sh)
                    else:
                        box = Box(off, y, z, sw, sl, sh)
                    new = dict(placed)
                    if stretchable and overlap_len(box.interval(axis), pbox.interval(axis)) < min_ov:
                        band = pspace.band("l")
                        need = box.interval(axis)
                        if at is not None:
                            # an offset move stretches the corridor only as far as the door overlap needs, as a solver
                            # sizing it does; the beam's stretch reaches the room's far end
                            lo_c, _ = pbox.interval(axis)
                            need = (need[1] - min_ov, need[1]) if need[0] < lo_c else (need[0], need[0] + min_ov)
                        st = stretch_corridor(pbox, axis, (need[0], need[1]), band)
                        if st is None:
                            continue
                        new[pname] = st
                        if any_intersection(st, [b for n, b in new.items() if n != pname]):
                            continue
                    if any_intersection(box, [b for n, b in new.items() if n != space.name]):
                        continue
                    back = {"+x": "-x", "-x": "+x", "+y": "-y", "-y": "+y"}[side]
                    if touches(box, new[pname], back)[0] < min_ov:
                        continue
                    if corridor_opening_mm(brief, space.name, pname):
                        # segments of one spine turn a corner: they meet end on (exactly the corridor width) and run
                        # on different axes. Laid side by side or in line they are walkable but add no frontage,
                        # which is the only reason to chain a corridor at all (M15b).
                        if touches(box, new[pname], back)[0] != min_ov:
                            continue
                        if (box.w >= box.l) == (new[pname].w >= new[pname].l):
                            continue
                    if enforce_doors or only_graze:
                        grazes = any(not touch_ok(brief, space.name, box, n, b, p.door_mm)
                                     for n, b in new.items() if n != space.name)
                        if grazes != only_graze:
                            continue  # a pair that needs a door would only graze this box
                    new[space.name] = box
                    if hard and aff is not None and aff.breaks_hard(new, space.name, box):
                        continue
                    if envelope is not None:
                        bb = bounds(list(new.values()) + (context or []))
                        if bb.w > envelope["w"] or bb.l > envelope["l"]:
                            continue
                    if at is not None:
                        out.append((Move(space.name, pname, side, rot, "offset", None, pass_, offset=steps[off]), new))
                        continue
                    kind, ref = named[off]
                    out.append((Move(space.name, pname, side, rot, kind, ref, pass_), new))
    return out


class _DeadEnd(Exception):
    pass


def beam_search(brief: Brief, params: BeamParams | None = None, seed: int = 0, **kw) -> list[dict[str, Box]]:
    """One level, or a brief of one level: `_beam_search`. With look-ahead (M31), a search in which no state keeps every
    door possible starts again in another seed-driven order; when every order ends so, the first one is carried on
    without look-ahead, and the checks say what failed."""
    trace = kw.get("trace")
    kept = len(trace) if trace is not None else 0
    for attempt in range((params or BeamParams()).ahead_tries):
        try:
            return _beam_search(brief, params, seed, attempt=attempt, **kw)
        except _DeadEnd:
            if trace is not None:
                del trace[kept:]
    return _beam_search(brief, params, seed, attempt=None, **kw)


def _beam_search(brief: Brief, params: BeamParams | None = None, seed: int = 0, *,
                spaces: list[Space] | None = None, fixed: dict[str, Box] | None = None,
                context: list[Box] | None = None, ref_planes: tuple[set[int], set[int]] | None = None,
                envelope: dict[str, int] | None = None, height: int | None = None, z0: int = 0,
                normalise_output: bool = True, redim: bool | None = None,
                scorer=None, trace: list | None = None, batch_scorer=None,
                below: dict[str, Box] | None = None, derivations: list | None = None,
                grow: str | None = None, attempt: int | None = 0) -> list[dict[str, Box]]:
    """Place `spaces` (default: all) one by one. `fixed` boxes are pre-placed (cores on this level);
    `context` boxes (other levels) only count towards the envelope bounding box.
    `scorer(brief, state, progress, ref_planes) -> float` replaces the hand-weighted score (M6).
    `trace`, when a list, receives one entry per step: the full candidate pool before truncation.
    `batch_scorer(brief, states, progress, ref_planes) -> list[float]` scores a whole pool in one call (GNN).
    `below`: the finished level underneath, by name, so affinities that reach across levels can be judged (M20).
    `derivations`, when a list, receives one entry per returned option, in order (M18): see `derivation_entry`.
    `grow`: the way of growing (M30); None takes the brief's own. `attempt`: which order (`beam_search`); None = the
    first, and go on when look-ahead finds no way on."""
    p = effective_params(brief, params or BeamParams())
    grow = grow or brief.grow or "corridor"
    rng = random.Random(seed + 7919 * attempt if attempt else seed)
    width = p.beam_width * 2 ** (attempt or 0)
    aff = AffinityTerms.of(brief, p, below)
    order = placing_order(brief, rng, spaces, p, grow, aff, fixed or ())
    if not order and not fixed:
        return []  # nothing to place on this level (a stale `expanded: true` file can get here)
    n_steps = max(1, len(order))
    tight = start_lengths(brief, order, envelope, p, grow)
    ahead = look_ahead(brief, p, order, fixed, envelope, context, tight)
    beam: list[State] = []
    if fixed:
        beam.append(state_from_placed(brief, dict(fixed), p, ref_planes, aff))
        rest = order
    else:
        first = order[0]
        for mv, pl in seed_moves(first, p, height, tight, z0):
            st = state_from_placed(brief, pl, p, ref_planes, aff)
            st.moves = (mv,)
            beam.append(st)
        rest = order[1:]
    for step, space in enumerate(rest, start=1):
        pool: dict[frozenset, State] = {}
        every: list[State] = []        # with look-ahead: a dropped state must not hide another with the same relations
        progress = step / n_steps
        if scorer is not None and batch_scorer is None:
            # learned per-state scorer: apply it after merging duplicates, like the batch path (3,437 -> ~600 calls)
            def batch_scorer(brief_, states_, progress_, ref_planes_, _f=scorer):
                return [_f(brief_, st_, progress_, ref_planes_) for st_ in states_]
        if batch_scorer is not None:
            cands: dict[frozenset, State] = {}
            for st in beam:
                for mv, new in moves_named(brief, st, space, p, height, envelope, context, level_z=z0, tight=tight, aff=aff, grow=grow):
                    ns = extend_state(brief, st, new, space.name, p, ref_planes, aff, move=mv)
                    if ns.key not in cands or cands[ns.key].score < ns.score:
                        cands[ns.key] = ns   # dedupe on the hand score first; the batch scorer then ranks the survivors
            if cands:
                states = list(cands.values())
                for ns, sc in zip(states, batch_scorer(brief, states, progress, ref_planes)):
                    ns.score = float(sc) + rng.uniform(-p.jitter, p.jitter)
                    if p.w_frontage:
                        ns.score -= p.w_frontage * frontage_shortfall(brief, ns.placed, rest[step:], envelope)
                    pool[ns.key] = ns
        else:
            for st in beam:
                for mv, new in moves_named(brief, st, space, p, height, envelope, context, level_z=z0, tight=tight, aff=aff, grow=grow):
                    ns = extend_state(brief, st, new, space.name, p, ref_planes, aff, move=mv)
                    ns.score += rng.uniform(-p.jitter, p.jitter)
                    if p.w_frontage:
                        ns.score -= p.w_frontage * frontage_shortfall(brief, ns.placed, rest[step:], envelope)
                    if ahead is not None:
                        every.append(ns)
                    if ns.key not in pool or pool[ns.key].score < ns.score:
                        pool[ns.key] = ns
        if not pool:
            if ahead is not None and attempt is not None:
                raise _DeadEnd
            return []
        if trace is not None:
            trace.append({"step": step, "progress": progress, "ref_planes": ref_planes, "pool": list(pool.values())})
        open_states = _best_open(ahead, every or list(pool.values()), width) if ahead is not None else []
        if ahead is not None and not open_states and attempt is not None:
            raise _DeadEnd
        beam = open_states or sorted(pool.values(), key=lambda s: -s.score)[:width]
    beam.sort(key=lambda s: -s.score)
    before = [normalise(st.placed) if normalise_output else dict(st.placed) for st in beam[:p.k]]
    results = redim_all(brief, before) if (p.redim if redim is None else redim) else before
    if derivations is not None:
        for st, pre, res in zip(beam[:p.k], before, results):
            derivations.append(derivation_entry(brief, seed, p, order, fixed or {}, st, pre, res, grow))
    return results


def _best_open(ahead: Ahead, states: list[State], width: int) -> list[State]:
    """The best `width` states, one per relation key, that keep every door possible. Best first, so few are tested. An
    empty list when none does: the search then goes on as it would without look-ahead, and the checks say what failed."""
    out: list[State] = []
    seen: set = set()
    for st in sorted(states, key=lambda s: -s.score):
        if st.key not in seen and ahead.broken(st.placed) is None:
            seen.add(st.key)
            out.append(st)
            if len(out) == width:
                break
    return out


def redim_all(brief: Brief, placements: list[dict[str, Box]]) -> list[dict[str, Box]]:
    """Re-dimension finished placements the way `beam_search` does (factored out for `StepEnv`, M18)."""
    from .redim import redimension
    if _aff.has_hard(brief) or exterior_entries(brief):
        # redimensioning keeps contacts and separations but not the 0.9 m a `touch` needs: keep the placement
        # before it when the resized one misses a hard wish (M20) or closes an outside entry (M30)
        return [_redim_keeping_hard(brief, pl, redimension) for pl in placements]
    return [redimension(brief, pl) or pl for pl in placements]


def effective_params(brief: Brief, p: BeamParams) -> BeamParams:
    """The parameters `beam_search` actually runs with on this brief (factored out for `StepEnv`, M18)."""
    if any(s.program == "corridor" and s.wishes.get("segment") for s in brief.spaces) and p.w_access < p.w_required:
        # On a chained spine a room names no corridor, so reaching one by a door *is* the requirement and carries
        # the weight a required contact would. Without this the search prefers a room anywhere (0) over stretching a
        # segment to take it (a corridor's length deviation costs more than access was worth) — measured (M15b).
        p = replace(p, w_access=p.w_required)
    if brief.access == "graph":
        # the doors are the contacts, scored as required; a bonus for lying on a stair or corridor would pull rooms
        # towards one they have no door to (M30)
        p = replace(p, w_access=0.0)
    return replace(p, doors_ahead=brief.access == "graph") if p.doors_ahead is None else p


def look_ahead(brief: Brief, p: BeamParams, order: list[Space], fixed, envelope, context, tight) -> Ahead | None:
    """The door look-ahead of one level, or None when `p` leaves it out (shared with `StepEnv`, M31)."""
    if not p.doors_ahead:
        return None
    return Ahead(brief, [*(fixed or {}), *(s.name for s in order)], p.door_mm, envelope, context, tight, p.rotate)


def seed_moves(first: Space, p: BeamParams, height: int | None, tight: dict[str, int], z0: int
               ) -> list[tuple[Move, dict[str, Box]]]:
    """The first space of a level with nothing fixed, at the origin, in each turn the beam tries (M18)."""
    out = []
    for rot in ([False, True] if (p.rotate and first.w != first.l) else [False]):
        w, l, h = dims(first, rot, height, tight.get(first.name))
        out.append((Move(first.name, None, None, rot, None, None, "seed"), {first.name: Box(0, 0, z0, w, l, h)}))
    return out


def box_list(b: Box) -> list[int]:
    return [b.x, b.y, b.z, b.w, b.l, b.h]


def derivation_entry(brief: Brief, seed: int, p: BeamParams, order: list[Space], fixed: dict[str, Box], st: State,
                     before: dict[str, Box], after: dict[str, Box], grow: str = "corridor") -> dict:
    """One option's derivation (M18). `levels` holds one entry here; `beam_multilevel` joins one per level.
    Per level: its seed, the space order, the boxes fixed before it starts (cores; never moves), the boxes its
    moves placed (raw, before normalising) and the moves. `placement` is the option before re-dimensioning;
    `signature` is the option's after it. Boxes are [x, y, z, w, l, h] in integer millimetres."""
    from ..placement import assembly_from_placement
    level = {"level": 0, "seed": seed, "order": [s.name for s in order], "fixed": {n: box_list(b) for n, b in fixed.items()},
             "placed": {n: box_list(b) for n, b in st.placed.items() if n not in fixed}, "moves": list(st.moves)}
    return {"brief": brief.name, "seed": seed, "params": asdict(p), "grow": grow, "levels": [level],
            "placement": {n: box_list(b) for n, b in before.items()},
            # one level of a multi-level brief is not a whole placement: beam_multilevel signs the joined option
            "signature": [list(c) for c in assembly_from_placement(brief, after).signature()]
            if len(after) == len(brief.spaces) else None}


def _must_pairs(aff: AffinityTerms | None) -> list[tuple[str, str]]:
    return [] if aff is None else [(a, b) for a, d in aff.must_touch.items() for b in d if a < b]


def _redim_keeping_hard(brief: Brief, pl: dict[str, Box], redimension) -> dict[str, Box]:
    out = redimension(brief, pl)
    return pl if out is None or _aff.hard_misses(brief, out) or (closed_entries(brief, out) and not closed_entries(brief, pl)) else out


def normalise(placed: dict[str, Box]) -> dict[str, Box]:
    """Translate so the bounding box starts at the origin (keeps every contact exact)."""
    bb = bounds(placed.values())
    return {n: Box(b.x - bb.x, b.y - bb.y, b.z - bb.z, b.w, b.l, b.h) for n, b in placed.items()}
