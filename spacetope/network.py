"""Circulation as a network (M31 A, D1, D3; docs/M31.md). Pure Python, no topologicpy.

    circulation:
      access: graph
      network:
        kind: ring                        # tree | ring | hubs | enfilade | courtyard | open
        round: stair                      # ring: the space it goes round
        court: {name: court, w: 6, l: 8}  # courtyard: the open court it goes round, made with it
        nodes:                            # passages made with the network; rooms marked `through: true` may be in it too
          - {name: north, w: 1.5, l: from_rooms}
        links:                            # which passages meet, and how: open (no leaf, the default) or door
          - [north, east]
          - [north, living, {kind: door}]

A *passable* space is one people walk through (`Space.passable`). The *network* is the passable spaces and the links
between them. Rings and branches are counted in plan, one level at a time: a stair and a lift that join the same two
corridors are not a ring anyone can walk round.
"""
from __future__ import annotations

from .brief import Brief, Space
from .solve.grid import Box, touches

KINDS = ("tree", "ring", "hubs", "enfilade", "courtyard", "open")
LINKS = ("open", "door")
ROUND = ("ring", "courtyard")            # kinds that go round something
HSIDES = ("+x", "-x", "+y", "-y")
NODE_KEYS = {"name", "w", "l", "level", "tol"}


def declared(brief: Brief) -> dict | None:
    net = (brief.circulation or {}).get("network")
    return net if isinstance(net, dict) and brief.access == "graph" else None


def node_names(brief: Brief) -> list[str]:
    """Names the network makes when the brief is expanded: its passages and its court. Read as written, whatever the
    access rule, so that a network without `access: graph` is answered as that and not as unknown spaces."""
    net = (brief.circulation or {}).get("network")
    net = net if isinstance(net, dict) else {}
    out = [str(n["name"]) for n in net.get("nodes") or [] if isinstance(n, dict) and "name" in n]
    return out + ([str(net["court"].get("name", "court"))] if isinstance(net.get("court"), dict) else [])


def centre(brief: Brief) -> str | None:
    """The space a ring or a courtyard goes round."""
    net = declared(brief) or {}
    if net.get("kind") == "courtyard":
        court = net.get("court")
        return str(court.get("name", "court")) if isinstance(court, dict) else None
    return str(net["round"]) if net.get("kind") == "ring" and net.get("round") else None


def links(brief: Brief) -> list[tuple[str, str, str]]:
    """(a, b, kind) for every link the network declares."""
    out = []
    for ln in (declared(brief) or {}).get("links") or []:
        opts = ln[2] if len(ln) > 2 and isinstance(ln[2], dict) else {}
        out.append((str(ln[0]), str(ln[1]), str(opts.get("kind", "open"))))
    return out


def open_pairs(brief: Brief) -> frozenset[frozenset[str]]:
    """Pairs joined by an opening with no leaf. Read for every pair the search tries, so kept on the brief."""
    key = id(brief.circulation)
    got = brief.__dict__.get("_open_pairs")
    if got is None or got[0] != key:
        got = brief.__dict__["_open_pairs"] = (key, frozenset(frozenset((a, b)) for a, b, k in links(brief) if k == "open"))
    return got[1]


# ----------------------------------------------------------------------------- as written: problems and expansion

def problems(brief: Brief, known: set[str]) -> list[str]:
    """What is wrong with the network as written, in plain sentences. `known`: every other space name of the brief."""
    raw = (brief.circulation or {}).get("network")
    if raw is None:
        return []
    if brief.access != "graph":
        return ["circulation.network needs circulation.access: graph"]
    if not isinstance(raw, dict) or raw.get("kind") not in KINDS:
        return [f"circulation.network needs a kind: {', '.join(KINDS)}"]
    kind, out = raw["kind"], []
    for n in raw.get("nodes") or []:
        if not isinstance(n, dict) or not {"name", "w", "l"} <= set(n) or set(n) - NODE_KEYS:
            out.append("each network node is {name, w, l} with l in metres or from_rooms, and may add level and tol")
        elif not _positive(n["w"]) or not (n["l"] == "from_rooms" or _positive(n["l"])):
            out.append(f"{n['name']} needs a positive w, and a positive l or from_rooms")
    if out:
        return out
    made = node_names(brief)
    twice = sorted({n for n in made if made.count(n) > 1 or n in known})
    if twice:
        out.append(f"{', '.join(twice)} would be made by the network; rename the space")
    everyone = known | set(made)
    for ln in raw.get("links") or []:
        if not isinstance(ln, (list, tuple)) or len(ln) not in (2, 3) or (len(ln) == 3 and not isinstance(ln[2], dict)):
            return out + ["each network link is [a, b] or [a, b, {kind: open or door}]"]
    for a, b, k in links(brief):
        if k not in LINKS:
            out.append(f"the link {a} – {b} must be of kind {' or '.join(LINKS)}, got {k!r}")
        if missing := [x for x in (a, b) if x not in everyone]:
            out.append(f"the network link {a} – {b} names an unknown space {missing[0]}")
        elif a == b:
            out.append(f"the network links {a} to itself")
    if kind == "ring" and not raw.get("round"):
        out.append("a ring needs round: the space it goes round")
    if kind == "ring" and raw.get("round") and str(raw["round"]) not in everyone:
        out.append(f"the ring goes round an unknown space {raw['round']}")
    if kind == "courtyard":
        court = raw.get("court")
        if not isinstance(court, dict) or not _positive(court.get("w")) or not _positive(court.get("l")):
            out.append("a courtyard needs court: {w, l} in metres")
    return out


def _positive(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0


def expand(brief: Brief, spaces: list[Space], height: float) -> tuple[list[Space], list[tuple[str, str]], list[tuple[str, str]]]:
    """(spaces to add, contacts to add, contacts among them that hold no door). `spaces`: those already in the brief."""
    net = declared(brief)
    if net is None:
        return [], [], []
    mid = centre(brief)
    have = {frozenset(c) for c in brief.contacts}
    new, contacts, closed = [], [], []
    size = {s.name: (s.w, s.l) for s in spaces}
    if net["kind"] == "courtyard":
        court = net["court"]
        size[mid] = (float(court["w"]), float(court["l"]))
        level = court.get("level")
        new.append(Space(name=mid, w=size[mid][0], l=size[mid][1], h=height, program="void", tol=court.get("tol", 0.1), covered=False,
                         wishes={"generated": True, **({} if level is None else {"level": int(level)})}))
    members = [str(n["name"]) for n in net.get("nodes") or []]
    for n in net.get("nodes") or []:
        name, w = str(n["name"]), float(n["w"])
        length = _from_rooms(brief, name, w, size, mid, members) if n["l"] == "from_rooms" else float(n["l"])
        level = n.get("level")
        new.append(Space(name=name, w=w, l=length, h=height, program="corridor", tol=n.get("tol"), through=True,
                         wishes={"generated": True, **({} if level is None else {"level": int(level)})}))
        if mid and frozenset((name, mid)) not in have:      # it goes round: every passage of the ring lies against the middle
            contacts.append((name, mid))
            closed.append((name, mid))
    contacts += [(a, b) for a, b, _ in links(brief) if frozenset((a, b)) not in have]
    return new, contacts, closed


def _from_rooms(brief: Brief, name: str, w: float, size: dict, mid: str | None, members: list[str]) -> float:
    """Length from the rooms a passage serves, narrow side on, with 6 % for gaps: on both its sides, or on the outer
    side alone when it goes round something. It then has to pass the middle's longer side and reach round the corner.
    At least twice its width."""
    served = {b if a == name else a for a, b in brief.contacts if name in (a, b)} - set(members) - {mid}
    demand = sum(min(size[r]) for r in served if r in size) * 1.06
    if mid in size:
        return round(max(demand, max(size[mid]) + w), 1)
    return round(max(demand / 2, 2 * w), 1)


# ----------------------------------------------------------------------------- as designed and as built

def graph_problems(brief: Brief) -> list[str]:
    """Expanded brief: do its passable spaces and links have the shape the kind names? Asked before any search."""
    net = declared(brief)
    if net is None:
        return []
    shut = [x for a, b, _ in links(brief) for x in (a, b) if not brief.space(x).passable]
    if shut:
        return [f"{shut[0]} is in the network but people may not pass through it; mark it through: true"]
    from .doors import door_rule
    near = _near(brief, door_rule(brief).pairs)
    rings, kind = _rings(near), net["kind"]
    if kind == "tree" and rings:
        return [f"a tree has no loop, and this network has {rings}"]
    if kind in ROUND and not rings:
        return [f"a {kind} needs links that close a loop"]
    if kind == "enfilade" and (len(near) < 3 or any(len(v) > 2 for v in near.values()) or not _connected(near)):
        return ["an enfilade is one line of at least three passable spaces, each linked to the next"]
    if kind == "hubs" and sum(len({b for p in door_rule(brief).pairs if n in p for b in p} - {n}) >= 3 for n in near) < 2:
        return ["hubs needs at least two passable spaces with three links each"]
    if kind == "open" and not any(brief.space(a).program == brief.space(b).program == "room" for a, b, k in links(brief) if k == "open"):
        return ["open needs at least one open link between two rooms marked through: true"]
    return []


def _near(brief: Brief, pairs) -> dict[str, set[str]]:
    """The network: passable spaces, stairs and lifts left out (they join levels), and who is next to whom."""
    nodes = {s.name for s in brief.spaces if s.passable and not s.is_vertical}
    near: dict[str, set[str]] = {n: set() for n in nodes}
    for p in pairs:
        a, b = tuple(p)
        if a in nodes and b in nodes:
            near[a].add(b)
            near[b].add(a)
    return near


def _parts(near: dict[str, set[str]]) -> int:
    seen, parts = set(), 0
    for n in near:
        if n in seen:
            continue
        parts += 1
        todo = [n]
        while todo:
            x = todo.pop()
            if x not in seen:
                seen.add(x)
                todo += near[x] - seen
    return parts


def _connected(near) -> bool:
    return _parts(near) == 1


def _rings(near) -> int:
    return sum(len(v) for v in near.values()) // 2 - len(near) + _parts(near)


def round_names(brief: Brief) -> list[str]:
    """The middle a ring or a courtyard goes round, then the passages that go round it; empty for the other kinds."""
    mid = centre(brief)
    if mid is None:
        return []
    ring = [str(n["name"]) for n in declared(brief).get("nodes") or []] + [x for a, b, _ in links(brief) for x in (a, b)]
    return [mid, *(n for n in dict.fromkeys(ring) if n != mid)]


def walled_round(brief: Brief, placement: dict[str, Box]) -> list[str]:
    """The sides of the middle that the network does not run along in full."""
    mid, *ring = round_names(brief) or [None]
    if mid is None or mid not in placement:
        return []
    box, bare = placement[mid], []
    for side in HSIDES:
        length = box.l if side in ("+x", "-x") else box.w
        if sum(touches(box, placement[n], side)[0] for n in ring if n in placement) < length:
            bare.append(side)
    return bare


def check(brief: Brief, placement: dict[str, Box], doors: list) -> tuple[bool, str]:
    """M31 D1: every declared link is there, as declared, and a ring or a courtyard really goes round its middle."""
    built = {d.pair: d.kind for d in doors}
    issues = []
    for a, b, k in links(brief):
        got = built.get(frozenset((a, b)))
        if got is None:
            issues.append(f"the link {a} – {b} is missing")
        elif (got == "open") != (k == "open"):
            issues.append(f"the link {a} – {b} should be of kind {k}")
    kind = declared(brief)["kind"]
    if kind in ROUND:
        if bare := walled_round(brief, placement):
            issues.append(f"the {kind} does not run along the {', '.join(bare)} side{'s' if len(bare) > 1 else ''} of {centre(brief)}")
        if not _rings(_near(brief, built)):
            issues.append(f"the {kind} is not closed")
    return not issues, "; ".join(issues) or f"{kind}, {len(links(brief))} links"


def measures(brief: Brief, placement: dict[str, Box], doors: list) -> dict:
    """M31 D3: how the circulation is shaped. Recorded, never ranked."""
    pairs = {d.pair for d in doors}
    near = _near(brief, pairs)
    joined: dict[str, set[str]] = {s.name: set() for s in brief.spaces}
    for p in pairs:
        a, b = tuple(p)
        joined[a].add(b)
        joined[b].add(a)
    rooms = [s.name for s in brief.spaces if s.program == "room" and not s.passable]
    ways = {n: {brief.space(x).program for x in joined[n] if brief.space(x).passable} for n in rooms}
    area = lambda names: sum(placement[n].w * placement[n].l for n in names)
    every = [n for n in placement if brief.space(n).program != "void"]
    return {
        "rings": _rings(near), "branching": sum(len(v) >= 3 for v in near.values()),
        "corridor_share": round(sum(v == {"corridor"} for v in ways.values()) / len(rooms), 4) if rooms else 0.0,
        "through_rooms": round(sum("room" in v and "corridor" not in v for v in ways.values()) / len(rooms), 4) if rooms else 0.0,
        "linearity": round(max((max(placement[n].w, placement[n].l) / min(placement[n].w, placement[n].l) for n in near), default=0.0), 3),
        "circulation_share": round(area(n for n in every if brief.space(n).passable) / area(every), 4) if every else 0.0,
    }
