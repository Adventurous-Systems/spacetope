"""Door look-ahead (M31 C1, C2): may every link the brief asks for still be made after a move?

A link is a pair that must share wall: a door the brief needs (`doors.door_rule`), or a named contact. Once both ends
are placed the wall must be there. While one end is unplaced, that space must still have somewhere to go: a free
position, at its nominal size, where it shares enough wall with everything placed that it needs, all at once.

Each unplaced space is tested on its own, and then the wall of each placed space is counted against everything that
waits for it (`room_for`), with the front door an entry keeps. Two spaces that want the same corner can still both
pass: it is a test of what is certainly lost, not a search. Integer boxes only; no topologicpy.

Reachability (C2) follows from the links: a plan that keeps every one of them is as connected as the brief is.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from .. import network
from ..brief import Brief
from ..doors import HSIDES, closed_entries, door_rule, entry_need_mm, exterior_entries, required_overlap_mm
from .grid import Box, any_intersection, bounds, touches


@dataclass(frozen=True)
class Link:
    """`space` shares `need[t]` mm of wall with one of `targets`."""
    space: str
    targets: tuple[str, ...]


def is_passage(brief: Brief, name: str) -> bool:
    """A passage of a network: its length follows from what it joins (M31 B)."""
    return brief.access == "graph" and brief.space(name).program == "corridor"


def spans(brief: Brief, name: str, hosts, placed: dict[str, Box], height: int, z: int | None):
    """(host, side, (low end, high end) from the host's low end, box): `name` laid along each side of each host. Its ends
    stop where something starts or ends: the host's corners, the same a passage's width further on, so that the next one
    can turn the corner, and the faces of the placed spaces it has to meet. Only lengths inside its band."""
    s = brief.space(name)
    w, (lo_l, hi_l) = s.nominal_mm("w"), s.band("l")
    meets = {m for p in brief.contacts if name in p for m in p} - {name}
    wide = max([w, *(brief.space(m).nominal_mm("w") for m in meets if brief.space(m).program == "corridor")])
    for host in hosts:
        h = placed[host]
        for side in HSIDES:
            across, along = ("x", "y") if side in ("+x", "-x") else ("y", "x")
            a, b = h.interval(along)
            edge = h.interval(across)[1] if side[0] == "+" else h.interval(across)[0] - w
            ends = {a - wide, a, b, b + wide} | {e for m in meets if m in placed for e in placed[m].interval(along)}
            for lo in sorted(ends):
                for hi in sorted(ends):
                    if lo_l <= hi - lo <= hi_l and lo < b and hi > a:
                        at = h.z if z is None else z
                        yield host, side, (lo - a, hi - a), (Box(edge, lo, at, w, hi - lo, height) if across == "x"
                                                             else Box(lo, edge, at, hi - lo, w, height))


def _within(box: Box, envelope: dict[str, int]) -> bool:
    return box.w <= envelope["w"] and box.l <= envelope["l"]


class Ahead:
    """The links of one level. `names`: every space of the level, shafts that pass through it included."""

    def __init__(self, brief: Brief, names, door_mm: int, envelope: dict[str, int] | None = None,
                 context: list[Box] | None = None, lengths: dict[str, int] | None = None, rotate: bool = True):
        self.brief, self.envelope, self.context = brief, envelope, list(context or [])
        self.lengths, self.rotate = lengths or {}, rotate
        self.names = set(names)
        self.need = lru_cache(maxsize=None)(lambda a, b: required_overlap_mm(brief, a, b, door_mm))
        wanted = [(f.space, f.targets) for f in door_rule(brief).fronts] if brief.circulation else []
        wanted += [(a, (b,)) for a, b in brief.contacts]
        links: dict[Link, None] = {}
        for a, targets in wanted:
            here = tuple(t for t in targets if t in self.names)
            if a in self.names and here:                 # a link to another level is that level's business
                links[Link(a, here)] = None
        self.links = list(links)
        self.ring = [n for n in network.round_names(brief) if n in self.names]
        self.entries = set(exterior_entries(brief)) & self.names

    # --- the question -------------------------------------------------------------------------------------------
    def broken(self, placed: dict[str, Box]) -> str | None:
        """The first space whose links can no longer all be made, or an entry walled in, or None."""
        if closed := closed_entries(self.brief, placed):
            return closed[0]
        if self.ring and all(n in placed for n in self.ring) and network.walled_round(self.brief, placed):
            return self.ring[0]
        # a corridor still grows as spaces join it; the passages of a network have to meet when they are laid (M31 B)
        going_on = len(placed) < len(self.names) and self.brief.access != "graph"
        groups: dict[str, list[tuple[str, ...]]] = {}    # unplaced space -> placed spaces it must reach, one of each group
        for ln in self.links:
            waiting = [t for t in ln.targets if t not in placed]
            if ln.space not in placed:
                if not waiting:
                    groups.setdefault(ln.space, []).append(ln.targets)
            elif not any(t in placed and (self._joined(ln.space, t, placed) or going_on and self._may_meet(ln.space, t, placed))
                         for t in ln.targets):
                if not waiting:
                    return ln.space
                if len(waiting) == 1:                    # only one space is left that can make this link
                    groups.setdefault(waiting[0], []).append((ln.space,))
        for name, g in groups.items():
            if not self.fits(name, g, placed):
                return name
        waiting_for: dict[str, list[str]] = {}
        for name, g in groups.items():
            for hosts in g:
                if len(hosts) == 1:
                    waiting_for.setdefault(hosts[0], []).append(name)
        for host, names in waiting_for.items():
            if len(names) + (host in self.entries) > 1 and not self.room_for(host, names, placed):
                return host
        return None

    def room_for(self, host: str, names: list[str], placed: dict[str, Box]) -> bool:
        """Has `host` enough free wall for all of `names`, and for its front door? Counted in their favour: each takes
        its narrow side, and the two at the ends of a stretch take only the wall their door needs."""
        box = placed[host]
        narrow = sorted(min(self.brief.space(n).nominal_mm("w"), self.brief.space(n).nominal_mm("l")) for n in names)
        need = min(self.need(host, n) for n in names)
        wanted = len(names)
        if host in self.entries:
            wanted += 1
            narrow = sorted([*narrow, entry_need_mm(self.brief)])
            need = min(need, entry_need_mm(self.brief))
        found = 0
        for side in HSIDES:
            across, along = ("x", "y") if side in ("+x", "-x") else ("y", "x")
            lo, hi = box.interval(across)
            c0, c1 = (hi, hi + narrow[0]) if side[0] == "+" else (lo - narrow[0], lo)
            at, end = self._face(host, box, along)
            taken = sorted(q.interval(along) for n, q in placed.items() if n != host
                           and min(q.interval(across)[1], c1) > max(q.interval(across)[0], c0))
            for q0, q1 in [*taken, (end, end)]:
                free, m = min(q0, end) - at, 0
                while m < wanted and free >= need * min(m + 1, 2) + sum(narrow[:max(0, m - 1)]):
                    m += 1
                found += m
                at = max(at, q1)
        return found >= wanted

    def _joined(self, a: str, b: str, placed: dict[str, Box]) -> bool:
        need = self.need(a, b)
        return any(touches(placed[a], placed[b], s)[0] >= need for s in HSIDES)

    def _may_meet(self, a: str, b: str, placed: dict[str, Box]) -> bool:
        """Could one of the two, a corridor, still grow until they share the wall? What stands in the way is not asked."""
        need = self.need(a, b)
        for c, o in ((a, b), (b, a)):
            if self.brief.space(c).program != "corridor":
                continue
            box, other = placed[c], placed[o]
            along, across = ("y", "x") if box.l >= box.w else ("x", "y")
            lo, hi = self._face(c, box, along)
            o0, o1 = other.interval(along)
            c0, c1 = box.interval(across)
            q0, q1 = other.interval(across)
            if (q0 == c1 or q1 == c0) and min(hi, o1) - max(lo, o0) >= need:       # beside it
                return True
            if (lo <= o1 and hi >= o0) and min(c1, q1) - max(c0, q0) >= need:      # ahead of its end
                return True
        return False

    # --- a place for one space ------------------------------------------------------------------------------------
    def fits(self, name: str, groups: list[tuple[str, ...]], placed: dict[str, Box]) -> bool:
        """Is there a free position for `name` that shares enough wall with one space of every group?"""
        s = self.brief.space(name)
        w, l = s.nominal_mm("w"), self.lengths.get(name) or s.nominal_mm("l")
        turns = [(w, l), (l, w)] if self.rotate and w != l else [(w, l)]
        first = min(groups, key=len)
        rest = [g for g in groups if g is not first]
        frame = bounds(list(placed.values()) + self.context) if self.envelope else None
        for host in first:
            for side in HSIDES:
                for size in turns:
                    if self._slot(name, host, side, size, rest, placed, frame):
                        return True
        return is_passage(self.brief, name) and self._spans_fit(name, first, rest, placed, frame)

    def _spans_fit(self, name, first, rest, placed, frame) -> bool:
        """The same for a passage at the lengths the beam's `span` move may give it (M31 B)."""
        for host, side, _, box in spans(self.brief, name, first, placed, placed[first[0]].h, None):
            now = {**placed, name: box}
            if (self._joined(name, host, now) and all(any(self._joined(name, t, now) for t in g) for g in rest)
                    and not any_intersection(box, list(placed.values()))
                    and (frame is None or _within(bounds([*placed.values(), *self.context, box]), self.envelope))):
                return True
        return False

    def _face(self, host: str, box: Box, axis: str) -> tuple[int, int]:
        """The stretch of `host` one can stand against; a corridor counts at the length it may still grow to."""
        lo, hi = box.interval(axis)
        s = self.brief.space(host)
        if s.program == "corridor" and axis == ("y" if box.l >= box.w else "x"):
            slack = max(0, s.band("l")[1] - (hi - lo))
            return lo - slack, hi + slack
        return lo, hi

    def _slot(self, name, host, side, size, rest, placed, frame) -> bool:
        """`name` against `side` of `host`: one coordinate is fixed, the other slides. Every condition is a set of
        stretches of that sliding coordinate, so if any position works, the low end of some stretch does."""
        w, l = size
        h = placed[host]
        x_fixed = side in ("+x", "-x")
        across, along = ("x", "y") if x_fixed else ("y", "x")
        depth, length = (w, l) if x_fixed else (l, w)
        lo_h, hi_h = h.interval(across)
        c0 = hi_h if side[0] == "+" else lo_h - depth
        c1 = c0 + depth
        need = self.need(name, host)
        a, b = self._face(host, h, along)
        allowed = [[(a + need - length, b - need)]]
        if frame is not None:
            limit = {"x": self.envelope["w"], "y": self.envelope["l"]}
            f0, f1 = frame.interval(across)
            if max(f1, c1) - min(f0, c0) > limit[across]:
                return False
            f0, f1 = frame.interval(along)
            allowed.append([(f1 - limit[along], f0 + limit[along] - length)])
        for group in rest:
            ways = []
            for t in group:
                q, nt = placed[t], self.need(name, t)
                p0, p1 = q.interval(across)
                q0, q1 = self._face(t, q, along)
                if p1 == c0 or p0 == c1:                                     # faces it across the fixed direction
                    ways.append((q0 + nt - length, q1 - nt))
                if min(p1, c1) - max(p0, c0) >= nt:                          # stands end to end with it
                    ways += [(q1, q1), (q0 - length, q0 - length)]
            allowed.append(ways)
        blocked = []
        for n, q in placed.items():
            p0, p1 = q.interval(across)
            if min(p1, c1) > max(p0, c0):
                q0, q1 = q.interval(along)
                blocked.append((q0 - length, q1))                            # open: standing against it is free
        starts = {lo for ways in allowed for lo, _ in ways} | {b for _, b in blocked}
        return any(all(any(lo <= at <= hi for lo, hi in ways) for ways in allowed)
                   and not any(lo < at < hi for lo, hi in blocked) for at in starts)
