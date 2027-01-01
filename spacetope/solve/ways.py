"""Corridors before rooms (docs/M50.md C): every arrangement of the corridor pieces of a storey, the ones that leave the rooms enough wall first.

A search that lays corridors one by one lays them close together, because that is compact, and then the rooms have nowhere to stand: a ring round a
slot of a metre and a half serves half the rooms of a ring round a row of rooms. There are few pieces, so all their arrangements can be listed: a
piece ends on the side of the one it joins, or runs across its end, flush with a corner, in the middle, or a room's depth from a corner.
Integer boxes only; no kernel, no solver.
"""
from __future__ import annotations

import random

from shapely.geometry import box as _rect

from ..brief import Brief
from ..doors import HSIDES, required_overlap_mm
from ..shape import shape
from .grid import Box, any_intersection, bounds, touches

Ways = dict[str, Box]
MOST = 1000             # arrangements carried on from one piece to the next: four pieces have at most 900, five 11,000
TURNS = [(fx, fy, t) for t in (False, True) for fx in (False, True) for fy in (False, True)]


def pieces(brief: Brief, level: int = 0) -> list[str]:
    """The corridors of a storey. A corridor that names no level stands on the first."""
    return [s.name for s in brief.spaces if s.program == "corridor" and int(s.wishes.get("level") or 0) == level]


def joined(brief: Brief, names: list[str]) -> dict[str, set[str]]:
    near: dict[str, set[str]] = {n: set() for n in names}
    for a, b in brief.contacts:
        if a in near and b in near:
            near[a].add(b)
            near[b].add(a)
    return near


def _order(brief: Brief, names: list[str]) -> list[str]:
    """Outward from the piece that joins most others, so that each joins one that is there and the last of a ring closes it."""
    near = joined(brief, names)
    long = lambda n: max(brief.space(n).w, brief.space(n).l)  # noqa: E731
    out: list[str] = []
    while len(out) < len(names):
        queue = [max((n for n in names if n not in out), key=lambda n: (len(near[n]), long(n)))]
        while queue:
            n = queue.pop(0)
            if n not in out:
                out.append(n)
                queue += sorted(m for m in near[n] if m not in out)
    return out


def _beside(host: Box, wide: int, long: int, room: int, z: int, h: int):
    """The places for a piece across `host`: it ends on a long side of the host, or the host ends on a long side of it."""
    flat = host.w >= host.l
    (a0, a1), (c0, c1) = (host.interval("x"), host.interval("y")) if flat else (host.interval("y"), host.interval("x"))
    across = c1 - c0
    at = lambda run, w: sorted({o for o in (0, room, (run - w) // 2, run - w - room, run - w) if 0 <= o <= run - w})  # noqa: E731
    for o in at(a1 - a0, wide):
        for c in (c1, c0 - long):
            yield Box(a0 + o, c, z, wide, long, h) if flat else Box(c, a0 + o, z, long, wide, h)
    for o in at(long, across):
        for a in (a1, a0 - wide):
            yield Box(a, c0 - o, z, wide, long, h) if flat else Box(c0 - o, a, z, long, wide, h)


def _seen(ways: Ways, order: list[str]) -> tuple:
    """The same for an arrangement and its turned and mirrored copies."""
    bb = bounds(ways.values())
    out = []
    for fx, fy, t in TURNS:
        k = []
        for n in order:
            b = ways[n]
            x, y = (bb.x1 - b.x1 if fx else b.x - bb.x), (bb.y1 - b.y1 if fy else b.y - bb.y)
            k.append((y, x, b.l, b.w) if t else (x, y, b.w, b.l))
        out.append(tuple(k))
    return min(out)


def walls(brief: Brief, ways: Ways, depth: int) -> dict[str, int]:
    """Millimetres of each piece's outline with at least `depth` free in front of them."""
    out = {}
    for n, b in ways.items():
        total = 0
        for side in HSIDES:
            ahead, along = ("x", "y") if side in ("+x", "-x") else ("y", "x")
            lo, hi = b.interval(ahead)
            c0, c1 = (hi, hi + depth) if side[0] == "+" else (lo - depth, lo)
            at, end = b.interval(along)
            taken = sorted(q.interval(along) for m, q in ways.items() if m != n and min(q.interval(ahead)[1], c1) > max(q.interval(ahead)[0], c0))
            for q0, q1 in [*taken, (end, end)]:
                free = min(q0, end) - at
                if free >= 900:
                    total += free
                at = max(at, q1)
        out[n] = total
    return out


def short_of_wall(brief: Brief, ways: Ways, rooms: list[str]) -> int:
    """Millimetres of wall the rooms will lack, each with its narrow side on the corridor: piece by piece for the rooms that name one, together
    for the rest. 0 when there is enough."""
    narrow = {r: min(brief.space(r).nominal_mm("w"), brief.space(r).nominal_mm("l")) for r in rooms}
    if not narrow:
        return 0
    have = walls(brief, ways, min(narrow.values()))
    need = dict.fromkeys(ways, 0)
    led = set()
    for a, b in brief.contacts:
        for w, r in ((a, b), (b, a)):
            if w in need and r in narrow:
                need[w] += narrow[r]
                led.add(r)
    lack = sum(max(0, need[n] - have[n]) for n in ways)
    spare = sum(max(0, have[n] - need[n]) for n in ways)
    others = sum(narrow[r] for r in narrow if r not in led) if brief.circulation else 0
    return lack + max(0, others - spare)


def form(ways: Ways) -> str:
    """The name of its shape. What a ring goes round is not there yet, so a hole counts when a room fits in it."""
    return shape([_rect(b.x, b.y, b.x1, b.y1) for b in ways.values()])


def arrangements(brief: Brief, seed: int = 0, keep: int = 12, level: int = 0, height: int = 3000, envelope: dict[str, int] | None = None,
                 asked: str | None = None) -> list[Ways]:
    """Up to `keep` arrangements of a storey's corridors, as different in form as they come: of each form the ones that leave most wall first, then the
    most compact. `asked`: only this form. Joined pieces meet over the full width of the narrower one; the others stay apart."""
    names = _order(brief, pieces(brief, level))
    if not names:
        return []
    rng = random.Random(seed)
    near = joined(brief, names)
    rooms = [s.name for s in brief.spaces if s.program != "corridor" and s.program != "void"
             and (s.wishes.get("level") is None or int(s.wishes["level"]) == level) and (s.serves is None or s.serves[0] <= level <= s.serves[1])]
    sides = sorted(max(brief.space(r).nominal_mm("w"), brief.space(r).nominal_mm("l")) for r in rooms)
    room = sides[len(sides) // 2] if sides else 4000
    size = {n: (min(w, l), max(w, l)) for n in names for w, l in [(brief.space(n).nominal_mm("w"), brief.space(n).nominal_mm("l"))]}
    z = level * height
    wide, long = size[names[0]]
    found: list[Ways] = [{names[0]: Box(0, 0, z, long, wide, height)}]
    for n in names[1:]:
        now: dict[tuple, Ways] = {}
        for ways in found:
            hosts = [m for m in names if m in near[n] and m in ways]
            if not hosts:
                return []                       # the brief does not join them: nothing says where the next one stands
            for b in _beside(ways[hosts[0]], *size[n], room, z, height):
                if any_intersection(b, list(ways.values())):
                    continue
                meets = {m: max(touches(b, q, s)[0] for s in HSIDES) for m, q in ways.items()}
                if any(meets[m] < max(required_overlap_mm(brief, n, m), min(size[n][0], size[m][0])) if m in near[n] else meets[m] for m in ways):
                    continue
                if any(m in near[n] and (b.w >= b.l) == (ways[m].w >= ways[m].l) for m in ways):
                    continue
                new = {**ways, n: b}
                bb = bounds(new.values())
                if envelope and not any(w <= envelope["w"] and l <= envelope["l"] for w, l in ((bb.w, bb.l), (bb.l, bb.w))):
                    continue
                now.setdefault(_seen(new, [m for m in names if m in new]), new)
        found = list(now.values()) if len(now) <= MOST else rng.sample(list(now.values()), MOST)
    by: dict[str, list] = {}
    closed = sum(len(v) for v in near.values()) // 2 >= len(names) > 2
    for ways in found:
        name = form(ways)
        if closed and name != "ring":           # the pieces close, but round nothing
            continue
        if asked in (None, name):
            bb = bounds(ways.values())
            rank = (short_of_wall(brief, ways, rooms) // 500, round((bb.w + bb.l) / 1000 * rng.uniform(1, 1.25), 1))
            by.setdefault(name, []).append((rank, len(by.get(name, ())), ways))
    for v in by.values():
        v.sort(key=lambda t: t[:2])
    out: list[Ways] = []
    while by and len(out) < keep:
        for name in sorted(by, key=lambda f: by[f][0][0]):
            out.append(_upright(by[name].pop(0)[2], envelope))
            if not by[name]:
                del by[name]
    return out[:keep]


def _upright(ways: Ways, envelope: dict[str, int] | None) -> Ways:
    """From the origin, and turned when it only fits the envelope so."""
    bb = bounds(ways.values())
    turn = bool(envelope) and not (bb.w <= envelope["w"] and bb.l <= envelope["l"])
    return {n: Box(b.y - bb.y, b.x - bb.x, b.z, b.l, b.w, b.h) if turn else Box(b.x - bb.x, b.y - bb.y, b.z, b.w, b.l, b.h) for n, b in ways.items()}
