"""M7 doors. This first part decides which pairs need a door and how much shared wall that takes, so the
generators can leave room for doors. Door planning, realisation and verification follow in step M7.4.
Plan: docs/2026-09-13_M7_vertical_circulation_plan.md §3.5 (rules D8, sizes D9)."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .brief import Brief
from .circulation import door_kind, door_spec, entries
from .network import open_pairs
from .units import to_mm

from .solve.grid import touches  # noqa: E402  (pure integer geometry, no topologicpy)

LEGACY_DOOR_MM = 900  # briefs without a circulation section keep the pre-M7 rule
HSIDES = ("+x", "-x", "+y", "-y")


@dataclass(frozen=True)
class Front:
    """What one space opens onto. `any_of`: one door, onto whichever target suits it best (on every level served, for
    a shaft). Otherwise one door onto the single target named."""
    space: str
    targets: tuple[str, ...]
    any_of: bool


@dataclass(frozen=True)
class DoorRule:
    fronts: tuple[Front, ...]           # the doors to plan, in planning order
    pairs: frozenset[frozenset[str]]    # every pair that needs a door's width of wall when it touches


def door_rule(brief: Brief) -> DoorRule:
    """Which spaces each space's door may open onto. The only place that decides it (M30 A): the search, the door
    plan and the checks all read this.

    `access: corridor` (the default): every shaft and every room onto any corridor, then the room-to-room doors the
    brief marks. `access: graph`: one door per contact not marked `{door: false}`."""
    key = (id(brief.spaces), len(brief.spaces), id(brief.contacts), len(brief.contacts), id(brief.door_pairs),
           len(brief.door_pairs), id(brief.no_doors), len(brief.no_doors), brief.access)
    cached = brief.__dict__.get("_door_rule")   # read a million times in a search, like `Brief.by_name`
    if cached is None or cached[0] != key:
        fronts = _contact_fronts(brief) if brief.access == "graph" else _corridor_fronts(brief)
        pairs = {frozenset((f.space, t)) for f in fronts for t in f.targets}
        if brief.access != "graph":
            pairs |= brief.marked_door_pairs()
        cached = brief.__dict__["_door_rule"] = (key, DoorRule(tuple(fronts), frozenset(pairs)))
    return cached[1]


def _corridor_fronts(brief: Brief) -> list[Front]:
    corridors = tuple(s.name for s in brief.spaces if s.program == "corridor")
    return ([Front(s.name, corridors, True) for s in brief.spaces if s.is_shaft]
            + [Front(s.name, corridors, True) for s in brief.spaces if s.program == "room"]
            + [Front(a, (b,), False) for a, b in brief.door_pairs       # shaft doors are the first rule
               if brief.space(a).program == "room" and brief.space(b).program == "room"])


def _contact_fronts(brief: Brief) -> list[Front]:
    closed = {frozenset(p) for p in brief.no_doors}
    out: list[Front] = []
    seen: set[frozenset[str]] = set()
    for a, b in brief.contacts:
        pair = frozenset((a, b))
        if pair in closed or pair in seen or a not in brief.by_name or b not in brief.by_name:
            continue
        seen.add(pair)
        if brief.space(b).is_shaft and not brief.space(a).is_shaft:
            a, b = b, a                 # a stair or lift door is named from the shaft, as in the corridor rule
        out.append(Front(a, (b,), False))
    return out


def door_kind_for(brief: Brief, a: str, b: str) -> str | None:
    """'room' | 'stair' | 'lift' | 'open' when the pair needs a door, else None (circulation briefs only)."""
    if frozenset((a, b)) not in door_rule(brief).pairs:
        return None
    sa, sb = brief.space(a), brief.space(b)
    if frozenset((a, b)) in open_pairs(brief):
        return "open"
    shaft = sa if sa.is_shaft else sb if sb.is_shaft else None
    return "room" if shaft is None else door_kind(shaft.program)


def touch_ok(brief: Brief, a: str, box_a, b: str, box_b, legacy_door_mm: int = LEGACY_DOOR_MM) -> bool:
    """A pair that needs a door must share enough wall for one wherever it touches (M7).
    A pair that needs no door may touch by any amount, including a graze."""
    need = required_overlap_mm(brief, a, b, legacy_door_mm)
    if need <= 1:
        return True
    best = 0
    for side in HSIDES:
        u, _v = touches(box_a, box_b, side)
        best = max(best, u)
    return best == 0 or best >= need


def corridor_opening_mm(brief: Brief, a: str, b: str) -> int:
    """Two corridor segments of one level's spine meet over the full corridor width: an opening, not a door (M15b).
    0 when the pair is not two corridors on the same level."""
    sa, sb = brief.space(a), brief.space(b)
    if sa.program != "corridor" or sb.program != "corridor" or brief.access == "graph":
        return 0                     # under `access: graph` two passages meet as their link says (M31)
    la, lb = sa.wishes.get("level"), sb.wishes.get("level")
    if la is None or lb is None or int(la) != int(lb):
        return 0
    return min(to_mm(sa.w), to_mm(sb.w))


def required_overlap_mm(brief: Brief, a: str, b: str, legacy_door_mm: int = LEGACY_DOOR_MM) -> int:
    """Shared wall a pair must have when it touches: the corridor width for two segments of one spine, door width
    + 2 jambs for door pairs, what the brief asks of a named contact (`contact_wall`), 1 mm otherwise."""
    opening = corridor_opening_mm(brief, a, b)
    if opening:
        return opening
    if asked := brief.wall_need_mm(a, b):
        return max(asked, _door_overlap_mm(brief, a, b, legacy_door_mm))
    return _door_overlap_mm(brief, a, b, legacy_door_mm)


def _door_overlap_mm(brief: Brief, a: str, b: str, legacy_door_mm: int) -> int:
    if not brief.circulation:
        sa, sb = brief.space(a), brief.space(b)
        legacy = (sa.program == "room" and sb.is_circulation) or (sb.program == "room" and sa.is_circulation)
        return legacy_door_mm if legacy else 1
    kind = door_kind_for(brief, a, b)
    if kind is None:
        return 1
    spec = door_spec(brief)
    return to_mm(spec[kind]["w"] + 2 * spec["jamb"])


def exterior_entries(brief: Brief) -> list[str]:
    """Spaces people enter from outside (`access: graph`), so they keep a door's width of outside wall (M30)."""
    return list(dict.fromkeys(a for a, origin in entries(brief) if origin == "exterior"))


def entry_need_mm(brief: Brief) -> int:
    spec = door_spec(brief)
    return to_mm(spec["room"]["w"] + 2 * spec["jamb"])


def outside_wall_mm(name: str, placement: dict) -> int:
    """The longest stretch of `name`'s walls with nothing in front of it on its level, however far away: outside wall
    one can walk straight out of. A slot between two rooms, or a court closed on all sides, does not count."""
    box = placement[name]
    best = 0
    for side in HSIDES:
        along = "y" if side in ("+x", "-x") else "x"
        lo, hi = box.interval(along)
        ahead = []
        for n, o in placement.items():
            if n == name or o.z >= box.z1 or o.z1 <= box.z:
                continue
            if {"+x": o.x1 > box.x1, "-x": o.x < box.x, "+y": o.y1 > box.y1, "-y": o.y < box.y}[side]:
                ahead.append(o.interval(along))
        at = lo
        for a, b in sorted(ahead):
            best = max(best, min(a, hi) - at)
            at = max(at, b)
        best = max(best, hi - at)
    return best


def closed_entries(brief: Brief, placement: dict) -> list[str]:
    """Outside entries already placed that lack a door's width of outside wall. Adding a box never opens one again,
    so the search drops a move that closes an entry."""
    names = [n for n in exterior_entries(brief) if n in placement]
    if not names:
        return []
    need = entry_need_mm(brief)
    return [n for n in names if outside_wall_mm(n, placement) < need]


# ----------------------------------------------------------------------------- door planning (M7.4, pure)

import networkx as nx  # noqa: E402

from .circulation import Problem, _fmt  # noqa: E402
from .levels import level_height_mm  # noqa: E402
from .solve.grid import Box, OPPOSITE, overlap_len  # noqa: E402


@dataclass(frozen=True)
class Door:
    a: str            # the space on whose wall `side` the door sits
    b: str            # the space it opens into
    kind: str         # room | stair | lift | open (no leaf, M31)
    level: int
    side: str         # side of `a` facing `b`
    plane_mm: int     # x (for ±x) or y (for ±y) coordinate of the shared wall
    lo_mm: int        # door extent along the wall
    hi_mm: int
    z_mm: int         # bottom of the door = floor of the level
    height_mm: int

    @property
    def width_mm(self) -> int:
        return self.hi_mm - self.lo_mm

    @property
    def pair(self) -> frozenset[str]:
        return frozenset((self.a, self.b))

    @property
    def name(self) -> str:
        return f"door_{self.a}_{self.b}_L{self.level}"

    def to_dict(self) -> dict:
        return {**asdict(self), "name": self.name}

    @classmethod
    def from_dict(cls, d: dict) -> "Door":
        return cls(**{k: d[k] for k in ("a", "b", "kind", "level", "side", "plane_mm", "lo_mm", "hi_mm", "z_mm", "height_mm")})


def _best_wall(A: Box, B: Box, z0: int, z1: int) -> tuple[str, int, int, int] | None:
    """Longest shared wall segment between A and B within the vertical band [z0, z1): (side of A, plane, lo, hi)."""
    best = None
    for side in HSIDES:
        u, v = touches(A, B, side)
        if u == 0:
            continue
        if overlap_len(A.interval("z"), (z0, z1)) == 0 or overlap_len(B.interval("z"), (z0, z1)) == 0:
            continue
        axis, plane = A.face_plane(side)
        along = "y" if axis == "x" else "x"
        lo = max(A.interval(along)[0], B.interval(along)[0])
        hi = min(A.interval(along)[1], B.interval(along)[1])
        if best is None or hi - lo > best[3] - best[2]:
            best = (side, plane, lo, hi)
    return best


def _level_of(box: Box, H: int) -> int:
    return box.z // H


def plan_doors(brief: Brief, placement: dict[str, Box]) -> tuple[list[Door], list[Problem]]:
    """The doors `door_rule` asks for, centred on their shared wall. Briefs without circulation get no doors."""
    if not brief.circulation:
        return [], []
    H = level_height_mm(brief)
    spec = door_spec(brief)
    jamb = to_mm(spec["jamb"])
    doors: list[Door] = []
    problems: list[Problem] = []

    def make(a: str, b: str, kind: str, level: int) -> Door | None:
        A, B = placement[a], placement[b]
        width = to_mm(spec[kind]["w"]); height = to_mm(spec[kind]["h"])
        z0 = level * H
        wall = _best_wall(A, B, z0, z0 + H)
        need = width + 2 * jamb
        have = 0 if wall is None else wall[3] - wall[2]
        if wall is None or have < need:
            problems.append(Problem("door_room",
                                    f"{a} needs {_fmt(need / 1000)} m of shared wall with {b} on level {level} for its door; "
                                    f"it has {_fmt(have / 1000)} m"))
            return None
        side, plane, lo, hi = wall
        centre = (lo + hi) // 2
        return Door(a, b, kind, level, side, plane, centre - width // 2, centre - width // 2 + width, z0, height)

    def shaft_doors(s, targets: tuple[str, ...]) -> None:
        """A door to a corridor on every served level (the one sharing the longest wall)."""
        kind = door_kind(s.program)
        for k in range(s.serves[0], s.serves[1] + 1):
            # by the level the corridor's box sits on, whatever it is called (review 2026-09-13, #4)
            candidates = [c for c in targets if c in placement and _level_of(placement[c], H) == k]
            if not candidates:
                problems.append(Problem("door_corridor", f"{s.name} serves level {k} but there is no corridor on level {k}"))
                continue
            def wall_len(c: str) -> int:
                w = _best_wall(placement[s.name], placement[c], k * H, (k + 1) * H)
                return w[3] - w[2] if w else 0
            corridor = max(candidates, key=wall_len)
            d = make(s.name, corridor, kind, k)
            if d:
                doors.append(d)

    required = brief.required_pairs()

    def room_door(s, targets: tuple[str, ...]) -> None:
        """Exactly one door to a corridor on its level (required contact first, then the longest wall)."""
        box = placement[s.name]
        k = _level_of(box, H)
        need_room = to_mm(spec["room"]["w"]) + 2 * jamb
        candidates = []
        for c in targets:
            if _level_of(placement[c], H) != k:
                continue
            wall = _best_wall(box, placement[c], k * H, (k + 1) * H)
            if wall is None:
                continue
            have = wall[3] - wall[2]
            # a wall wide enough for the door beats a required contact that is too short
            candidates.append((have >= need_room, frozenset((s.name, c)) in required, have, c))
        if not candidates:
            problems.append(Problem("door_room", f"{s.name} touches no corridor on level {k}, so it has no door"))
            return
        *_, corridor = max(candidates)
        d = make(s.name, corridor, "room", k)
        if d:
            doors.append(d)

    for f in door_rule(brief).fronts:
        s = brief.space(f.space)
        if f.any_of:
            (shaft_doors if s.is_shaft else room_door)(s, f.targets)
            continue
        b = f.targets[0]
        # a shaft's door is on the level of the space it opens into, not on the level the shaft starts from
        k = _level_of(placement[b], H) if s.is_shaft else _level_of(placement[f.space], H)
        d = make(f.space, b, door_kind_for(brief, f.space, b), k)
        if d:
            doors.append(d)
    return doors, problems


def door_graph(brief: Brief, doors: list[Door], placement: dict[str, Box] | None = None) -> nx.Graph:
    """Walkable graph: every space is a node; each door is an edge carrying its kind and level. With `placement`,
    two corridor segments that share the full corridor width are walkable too, through an opening (M15b)."""
    g = nx.Graph()
    g.add_nodes_from(s.name for s in brief.spaces)
    for d in doors:
        g.add_edge(d.a, d.b, kind=d.kind, level=d.level)
    if placement is not None:
        corridors = [s for s in brief.spaces if s.program == "corridor" and s.name in placement]
        for i, ca in enumerate(corridors):
            for cb in corridors[i + 1:]:
                need = corridor_opening_mm(brief, ca.name, cb.name)
                if need and max(touches(placement[ca.name], placement[cb.name], sd)[0] for sd in HSIDES) >= need:
                    g.add_edge(ca.name, cb.name, kind="opening", level=int(ca.wishes.get("level", 0)))
    return g


def access_graph(brief: Brief, placement: dict[str, Box]) -> nx.Graph:
    """Walkable adjacency: horizontal contacts with door-width overlap, plus vertical contacts
    between two cores of the same program (a stair stack, a lift stack). Floors are not doors."""
    g = nx.Graph()
    g.add_nodes_from(placement)
    names = list(placement)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            sa, sb = brief.space(a), brief.space(b)
            for side in HSIDES:
                u, v = touches(placement[a], placement[b], side)
                if u >= LEGACY_DOOR_MM and v >= 2000:
                    g.add_edge(a, b)
            if sa.is_vertical and sa.program == sb.program:
                for side in ("ceiling", "floor"):
                    if touches(placement[a], placement[b], side)[0] > 0:
                        g.add_edge(a, b)
    return g


def access_starts(brief: Brief) -> list[str]:
    """Where people come in under `access: graph`: the entry spaces, or the stairs when the brief names no entry."""
    return list(dict.fromkeys(a for a, _ in entries(brief))) or [s.name for s in brief.spaces if s.program == "stair"]


def reachable(brief: Brief, edges, starts: list[str]) -> set[str]:
    """Spaces reached from `starts` along `edges` (pairs of names), passing only through passable spaces."""
    near: dict[str, list[str]] = {}
    for a, b in edges:
        near.setdefault(a, []).append(b)
        near.setdefault(b, []).append(a)
    seen, todo = set(starts), list(starts)
    while todo:
        for x in near.get(todo.pop(), ()):
            if x not in seen:
                seen.add(x)
                if brief.space(x).passable:
                    todo.append(x)
    return seen


def _graph_access_problems(brief: Brief, placement: dict[str, Box], doors: list[Door]) -> list[Problem]:
    """`access: graph` (M30): every space reaches an entry through doors, passing only through passable spaces; every
    level has an entry or a stair door; an entry from outside has a door's width of outside wall."""
    H = level_height_mm(brief)
    reached = reachable(brief, door_graph(brief, doors, placement).edges, access_starts(brief))
    problems = [Problem("access", f"{s.name} cannot reach an entry through doors and passable spaces")
                for s in brief.spaces if s.program != "void" and s.name not in reached]
    on = {_level_of(placement[a], H) for a, _ in entries(brief)} | {d.level for d in doors if d.kind == "stair"}
    problems += [Problem("access", f"level {k} has no entry and no stair door") for k in range(brief.levels or 1) if k not in on]
    need = entry_need_mm(brief)
    problems += [Problem("entry", f"{n} needs {_fmt(need / 1000)} m of outside wall for the entry; "
                                  f"it has {_fmt(outside_wall_mm(n, placement) / 1000)} m") for n in closed_entries(brief, placement)]
    return problems


def access_problems(brief: Brief, placement: dict[str, Box], doors: list[Door]) -> list[Problem]:
    """Every room reaches a stair through doors (or a corridor, when the brief has no stairs);
    with more than one level, every level has a stair door. Under `access: graph`, `_graph_access_problems`."""
    if not brief.circulation:
        return []
    if brief.access == "graph":
        return _graph_access_problems(brief, placement, doors)
    H = level_height_mm(brief)
    g = door_graph(brief, doors, placement)
    stairs = [s.name for s in brief.spaces if s.program == "stair"]
    targets = set(stairs) if stairs else {s.name for s in brief.spaces if s.program == "corridor"}
    problems = []
    for s in brief.spaces:
        if s.program != "room":
            continue
        reach = nx.node_connected_component(g, s.name)
        if not reach & targets:
            what = "a stair" if stairs else "a corridor"
            problems.append(Problem("access", f"{s.name} cannot reach {what} through doors"))
    if (brief.levels or 1) > 1:
        for k in range(brief.levels):
            if not any(d.kind == "stair" and d.level == k for d in doors):
                problems.append(Problem("access", f"level {k} has no stair door"))
    return problems
