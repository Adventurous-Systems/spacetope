"""M49 J: sets of spaces (docs/M49.md).

    sets:
      - {name: quiet, any: [quiet]}                       # every space with the tag; a tag is a set already
      - {name: evening, spaces: [bar, stage], any: [music]}
      - {name: wet_quiet, all: [wet, quiet]}              # both
      - {name: day, not: [evening]}                       # every other space
      - {name: club, any: [evening], cohesion: whole}     # one maximal cell

A set is any collection of spaces that share something. A space may be in many sets or in none, and a set is not a department: it has no
corridor, no storey and no shape of its own. `any`, `all` and `not` name tags or sets written earlier.

A **loose** set only says what its spaces share; it may be any number of maximal cells. A **whole** set must be one. It is whole when it says
so (`cohesion: whole`), when it says `near: true`, or when its spaces already ask for each other: when contacts and the affinities `touch`,
`near` and `stack` join all of them. Everything else is loose. `circulation` may be listed as a space: then the corridors, stairs and lifts
are members too, and spaces on two sides of a corridor can be one body.

Pure Python, no kernel; `cells.check_sets` is the kernel's word on the same question.
"""
from __future__ import annotations

from dataclasses import dataclass

import networkx as nx

from . import affinity as _aff
from .brief import Brief
from .circulation import Problem

KEYS = {"name", "spaces", "any", "all", "not", "cohesion", "near", "strength"}
CIRCULATION = "circulation"
NEAR = ("touch", "near", "stack")       # the affinities that are about proximity


@dataclass(frozen=True)
class SpaceSet:
    name: str
    spaces: tuple[str, ...]
    whole: bool = False
    strength: str = "should"            # of being whole: must | should
    why: str = ""                       # why it is whole, in plain words
    circulation: bool = False           # corridors, stairs and lifts are members too
    written: bool = True                # False: read from a tag


def proximity(brief: Brief) -> list[tuple[frozenset, str]]:
    """The pairs of spaces that ask to be close: (pair, must | should). A wish that any one of several can meet asks for each of them."""
    out = [(frozenset(c), "must") for c in brief.contacts if len(set(c)) == 2]
    for a in _aff.expand(brief) if _aff.written(brief) else []:
        if a.kind in NEAR and a.strength not in _aff.NEGATIVE:
            out += [(frozenset((a.a, o)), a.strength) for o in a.others]
    return out


def apart(brief: Brief) -> set[frozenset]:
    """The pairs that may never share a face."""
    out = set()
    for a in _aff.expand(brief) if _aff.written(brief) else []:
        if (a.kind == "apart" and a.strength == "must") or (a.kind == "touch" and a.strength == "never"):
            out |= {frozenset((a.a, o)) for o in a.others}
    return out


def _joined(spaces, pairs) -> list[set[str]]:
    g = nx.Graph()
    g.add_nodes_from(spaces)
    g.add_edges_from(tuple(p) for p in pairs if p <= set(spaces))
    return [set(c) for c in nx.connected_components(g)]


def read(brief: Brief) -> tuple[list[SpaceSet], list[Problem]]:
    """(the written sets, then every tag that no written set is named after; what is wrong with the section)."""
    problems: list[Problem] = []
    bad = lambda code, message: problems.append(Problem(code, message))  # noqa: E731
    order = [s.name for s in brief.spaces if not s.is_circulation]
    known = set(order)
    members: dict[str, set[str]] = {}
    tags: dict[str, set[str]] = {}
    for s in brief.spaces:
        for t in s.tags:
            if s.name in known:
                tags.setdefault(t, set()).add(s.name)
    asks = proximity(brief)
    out: list[SpaceSet] = []

    def settle(name: str, ms: set[str], e: dict, written: bool) -> None:
        whole, strength, why = False, "should", ""
        near = [q for q in asks if q[0] <= ms]
        if e.get("cohesion") == "whole":
            whole, strength, why = True, "must", "the brief says so"
        elif e.get("near"):
            whole, strength, why = True, "should", "its spaces ask to be near each other"
        elif e.get("cohesion") != "loose" and len(ms) > 1 and len(_joined(ms, [p for p, _ in near])) == 1:
            hard = len(_joined(ms, [p for p, s in near if s == "must"])) == 1
            whole, strength, why = True, "must" if hard else "should", "contacts and affinities join all its spaces"
        strength = e.get("strength", strength)
        out.append(SpaceSet(name, tuple(n for n in order if n in ms), whole, strength, why, CIRCULATION in (e.get("spaces") or []), written))

    for e in brief.sets:
        if not isinstance(e, dict) or not isinstance(e.get("name"), str) or not e["name"]:
            bad("set_entry", f"set {e!r} needs a name")
            continue
        name = e["name"]
        where = f"set {name}"
        if name in members:
            bad("set_name", f"{where} is written twice")
            continue
        for k in e:
            if k not in KEYS:
                bad("set_entry", f"{where}: unknown key {k!r}; use {', '.join(sorted(KEYS))}")
        lists = {}
        for k in ("spaces", "any", "all", "not"):
            v = e.get(k) or []
            v = [v] if isinstance(v, str) else v
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                bad("set_entry", f"{where}: {k} must be a list of names")
                v = []
            lists[k] = v

        def named(ref: str, where: str = where) -> set[str]:
            if ref in members:
                return members[ref]
            if ref in tags:
                return tags[ref]
            bad("set_reference", f"{where}: {ref!r} is neither a tag nor a set written before it")
            return set()
        ms: set[str] = set()
        for n in lists["spaces"]:
            if n in known:
                ms.add(n)
            elif n != CIRCULATION:
                bad("set_space", f"{where}: {n!r} is not a space of this brief")
        for ref in lists["any"]:
            ms |= named(ref)
        if not lists["spaces"] and not lists["any"]:
            ms = set(known)
        for ref in lists["all"]:
            ms &= named(ref)
        for ref in lists["not"]:
            ms -= named(ref)
        if e.get("cohesion") not in (None, "whole", "loose"):
            bad("set_cohesion", f"{where}: cohesion must be whole or loose, got {e['cohesion']!r}")
        if e.get("near") not in (None, True, False):
            bad("set_entry", f"{where}: write near: true")
        if e.get("near") and e.get("cohesion") == "loose":
            bad("set_cohesion", f"{where}: near: true asks for one body, cohesion: loose does not; keep one of the two")
        if e.get("strength") not in (None, "must", "should"):
            bad("set_strength", f"{where}: strength must be must or should, got {e['strength']!r}")
        if not ms:
            problems.append(Problem("set_empty", f"{where} has no spaces", "warning"))
        members[name] = ms
        settle(name, ms, {**e, **lists}, True)
    for t, ms in tags.items():
        if t not in members:
            settle(t, ms, {}, False)
    return out, problems + conflicts(brief, out)


def conflicts(brief: Brief, sets: list[SpaceSet]) -> list[Problem]:
    """What can be proved before anything is drawn: a whole set whose spaces may not touch each other can never be one body."""
    never = apart(brief)
    out = []
    for s in sets:
        if not s.whole or s.circulation or len(s.spaces) < 2:
            continue
        free = {frozenset((a, b)) for i, a in enumerate(s.spaces) for b in s.spaces[i + 1:]} - never
        parts = _joined(s.spaces, free)
        if len(parts) > 1:
            alone = sorted(min(parts, key=lambda p: (len(p), sorted(p))))
            out.append(Problem("set_conflict", f"set {s.name} asks to be one body, but the affinities keep {', '.join(alone)} away from the rest of it",
                               "error" if s.strength == "must" else "warning"))
    return out


def atoms(sets: list[SpaceSet], spaces) -> dict[tuple[str, ...], list[str]]:
    """The spaces by what they are in: every combination of sets that occurs, and the spaces in exactly those."""
    out: dict[tuple[str, ...], list[str]] = {}
    for n in spaces:
        out.setdefault(tuple(s.name for s in sets if n in s.spaces), []).append(n)
    return out


def suggest(brief: Brief) -> list[dict]:
    """Sets the affinities hint at and nobody wrote: spaces that ask for each other in threes, as `sets` entries. Two suggestions may share
    spaces (clique percolation, Palla et al. 2005). Nothing is added to the brief."""
    g = nx.Graph()
    g.add_edges_from(tuple(p) for p, _ in proximity(brief) if p <= {s.name for s in brief.spaces if not s.is_circulation})
    have = {frozenset(s.spaces) for s in read(brief)[0]}
    found = sorted((sorted(c) for c in nx.community.k_clique_communities(g, 3)), key=lambda c: (-len(c), c)) if len(g) else []
    return [{"name": f"suggested_{i + 1}", "spaces": c, "near": True} for i, c in enumerate(c for c in found if frozenset(c) not in have)]


# ----------------------------------------------------------------------------- on a layout

def members_in(s: SpaceSet, brief: Brief, layout) -> list[str]:
    """The cells of a layout that belong to the set, circulation included when it is a member."""
    ns = [n for n in s.spaces if n in layout]
    return ns + [c.name for c in brief.spaces if c.is_circulation and c.name in layout] if s.circulation else ns


def pieces(s: SpaceSet, brief: Brief, t) -> list[list[str]]:
    """The bodies the set makes in a layout, largest first: spaces joined by a shared face, wall or floor."""
    ns = members_in(s, brief, t.layout)
    inside = set(ns)
    parts = _joined(ns, [p for p in t.pairs() if p <= inside and t.contact(*tuple(p)) >= 10_000.0])
    return sorted((sorted(p) for p in parts), key=lambda p: (-sum(t.layout[n].volume for n in p), p))


def report(brief: Brief, sets: list[SpaceSet], t) -> list[dict]:
    out = []
    for s in sets:
        ps = pieces(s, brief, t)
        out.append({"name": s.name, "spaces": list(s.spaces), "circulation": s.circulation, "written": s.written, "cohesion": "whole" if s.whole else "loose",
                    "strength": s.strength if s.whole else None, "why": s.why, "pieces": ps, "met": len(ps) <= 1 if s.whole else None,
                    "area": round(sum(t.layout[n].area for n in s.spaces if n in t.layout) / 1e6, 1)})
    return out


def check(rows: list[dict]) -> tuple[bool, str]:
    """`report` as one check: every set that must be whole is. A set that only should be is named, not failed."""
    broken = [r for r in rows if r["met"] is False]
    says = []
    for r in broken:
        shared = sorted(q["name"] for q in rows if q is not r and q["cohesion"] == "whole" and set(q["spaces"]) & set(r["spaces"]))
        says.append(f"{r['name']} {'must' if r['strength'] == 'must' else 'should'} be one body and is {len(r['pieces'])}"
                    + (f" (it shares spaces with {', '.join(shared)})" if shared else ""))
    whole = sum(1 for r in rows if r["cohesion"] == "whole")
    return not any(r["strength"] == "must" for r in broken), "; ".join(says) or f"{whole} whole, {len(rows) - whole} loose"
