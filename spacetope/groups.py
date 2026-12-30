"""M49 C: groups of rooms that belong together, such as a department (docs/M49.md).

    groups:
      - {name: surgery, unit: surgery, level: 1, affinities: [{stack: imaging}]}
      - {name: recovery, unit: recovery_unit, repeat: 2}
      - {name: pharmacy, circulation: shared, spaces: [{name: counter, area: 16}, ...]}

A group is one connected solid: its rooms, the groups inside it and, when it has one, its own corridor. In topologic it is one maximal cell
(`Topology.MaximalCells(complex, key="group")`). `expand` turns the section into spaces, `doors` says which room opens onto what,
and `check` judges the promises a group makes on any layout. A unit type (`units/*.yaml`) is a group written once and used in many briefs.

Every space keeps its place in the tree as `wishes.group`, a path such as `surgery/suite_1`. Pure Python, no kernel.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path

import networkx as nx
import yaml

from .brief import Brief, Space
from .circulation import Problem, door_kind, door_spec
from .units import to_mm

UNITS = Path(__file__).resolve().parents[1] / "units"
OWN_FROM = 250.0        # m2 of rooms: a group this large gets its own corridor unless the brief says otherwise
AREA_BAND = 0.10
KEYS = {"name", "unit", "spaces", "tags", "groups", "contacts", "circulation", "corridor", "front", "hub", "hub_distance", "level",
        "affinities", "entrances", "repeat", "count", "source"}
SPACE_KEYS = {"name", "area", "w", "l", "h", "count", "per", "via", "min_width", "affinities", "tags"}
KINDS = ("near", "apart", "stack", "same_level", "ground", "top")
PUBLIC = "public"       # the value of the key `group` on street, stairs and lifts


@dataclass
class Group:
    path: str
    parent: str | None
    circulation: str = "shared"            # own | shared; a nested group uses the corridor of the group it is in
    corridor: float = 2.4
    entrances: int = 1
    level: int | None = None
    front: tuple[str, ...] = ()            # rooms that want to be near the entrance
    hub: str | None = None
    hub_distance: float | None = None      # metres along the corridor from the hub to the farthest room with `exterior`
    affinities: tuple[dict, ...] = ()
    rooms: list[str] = field(default_factory=list)      # its own and those of the groups inside it

    @property
    def top(self) -> str:
        return self.path.split("/")[0]


def group_of(s: Space) -> str | None:
    return s.wishes.get("group")


def top_of(s: Space) -> str | None:
    g = group_of(s)
    return g.split("/")[0] if g else None


def default_min_width(area: float) -> float:
    return 1.5 if area < 5 else 1.8 if area < 7 else 2.0 if area < 10 else 2.4 if area < 20 else 3.0 if area < 40 else 4.0


def unit_names() -> list[str]:
    return sorted(p.stem for p in UNITS.glob("*.yaml"))


# ----------------------------------------------------------------------------- from the section to spaces

class _Reader:
    def __init__(self, brief: Brief):
        self.brief = brief
        self.known = {s.name: s for s in brief.spaces}
        self.spaces: dict[str, Space] = dict(self.known)
        self.groups: dict[str, Group] = {}
        self.contacts: list = [list(c) for c in brief.contacts]
        self.doors: list = [list(c) for c in brief.door_pairs]
        self.problems: list[Problem] = []

    def bad(self, code: str, message: str) -> None:
        self.problems.append(Problem(code, message))

    def unit(self, e: dict, where: str, seen: tuple[str, ...]) -> dict:
        """The entry with its unit type under it: what the brief writes wins, lists of the unit are kept."""
        name = e.get("unit")
        if name is None:
            return e
        p = UNITS / f"{name}.yaml"
        if name in seen:
            self.bad("group_unit", f"{where}: unit type {name!r} contains itself")
            return {k: v for k, v in e.items() if k != "unit"}
        if not isinstance(name, str) or p.parent != UNITS or "/" in name or not p.exists():
            self.bad("group_unit", f"{where}: there is no unit type {name!r}; there are {', '.join(unit_names())}")
            return {k: v for k, v in e.items() if k != "unit"}
        base = yaml.safe_load(p.read_text())
        out = {**base, **{k: v for k, v in e.items() if k not in ("unit", "spaces", "groups", "contacts")}}
        for k in ("spaces", "groups", "contacts"):
            out[k] = list(base.get(k) or []) + list(e.get(k) or [])
        return out

    def read(self, entries: list, parent: Group | None = None, seen: tuple[str, ...] = ()) -> None:
        for e in entries:
            if not isinstance(e, dict) or not isinstance(e.get("name"), str) or "/" in e["name"]:
                self.bad("group_entry", f"group {e!r} needs a name")
                continue
            repeat = e.get("repeat", 1)
            if isinstance(repeat, bool) or not isinstance(repeat, int) or repeat < 1:
                self.bad("group_entry", f"group {e['name']}: repeat must be a whole number, 1 or more")
                repeat = 1
            full = self.unit(e, f"group {e['name']}", seen)
            for i in range(repeat):
                name = e["name"] if repeat == 1 else f"{e['name']}_{i + 1}"
                self.one({**full, "name": name}, parent, seen + ((e["unit"],) if e.get("unit") else ()))

    def one(self, e: dict, parent: Group | None, seen: tuple[str, ...]) -> None:
        path = e["name"] if parent is None else f"{parent.path}/{e['name']}"
        where = f"group {path}"
        if path in self.groups:
            self.bad("group_name", f"{where} is written twice")
            return
        for k in e:
            if k not in KEYS:
                self.bad("group_entry", f"{where}: unknown key {k!r}")
        g = self.groups[path] = Group(path, parent.path if parent else None)
        prefix = path.replace("/", "_")
        counts = e.get("count") if isinstance(e.get("count"), dict) else {}
        made: dict[str, list[str]] = {}
        rows = list(e.get("spaces") or [])
        tags = e.get("tags") or []
        rows += [s.name for s in self.brief.spaces if set(s.tags) & set([tags] if isinstance(tags, str) else tags) and s.name not in rows]
        for row in rows:
            if isinstance(row, str):
                self.member(row, g, made, where)
            elif isinstance(row, dict) and isinstance(row.get("name"), str) and ("area" in row or ("w" in row and "l" in row)):
                self.make(row, g, prefix, counts, made, where)
            else:
                self.bad("group_space", f"{where}: {row!r} is neither the name of a space nor a space with a name and an area")
        for k in counts:
            if k not in made:
                self.bad("group_count", f"{where}: count names {k!r}, which is not a room of this group")
        for a, b, *more in e.get("contacts") or []:
            A, B = self.find(a, made), self.find(b, made)
            if not A or not B:
                self.bad("group_contact", f"{where}: contact {a}–{b} names a room this group does not have")
                continue
            self.contacts.append([A[0], B[0]])
            if more and isinstance(more[0], dict) and more[0].get("door"):
                self.doors.append([A[0], B[0]])
        for row in rows:                          # `via` last: the room it names may stand further down the list
            if isinstance(row, dict) and row.get("via") and row.get("name") in made:
                hosts = self.find(str(row["via"]), made)
                if not hosts:
                    self.bad("group_via", f"{where}: {row['name']} is entered from {row['via']!r}, which is not a room of this group")
                    continue
                for i, n in enumerate(made[row["name"]]):
                    s = self.spaces[n]
                    self.spaces[n] = dataclasses.replace(s, wishes={**s.wishes, "via": hosts[min(i, len(hosts) - 1)]})
        self.read(e.get("groups") or [], g, seen)
        for n in g.rooms:                         # a parent holds the rooms of the groups inside it
            if parent is not None and n not in parent.rooms:
                parent.rooms.append(n)
        if not g.rooms:
            self.bad("group_empty", f"{where} has no rooms")
        self.settings(e, g, made, where)

    def member(self, name: str, g: Group, made: dict, where: str) -> None:
        s = self.known.get(name)
        if s is None:
            self.bad("group_space", f"{where}: {name!r} is not a space of this brief")
        elif group_of(self.spaces[name]):
            self.bad("group_twice", f"{where}: {name} is already in group {group_of(self.spaces[name])}")
        else:
            self.spaces[name] = dataclasses.replace(self.spaces[name], wishes={**s.wishes, "group": g.path})
            g.rooms.append(name)
            made[name] = [name]

    def make(self, row: dict, g: Group, prefix: str, counts: dict, made: dict, where: str) -> None:
        for k in row:
            if k not in SPACE_KEYS:
                self.bad("group_space", f"{where}: {row['name']}: unknown key {k!r}")
        n = counts.get(row["name"], row.get("count", 1))
        if "per" in row:
            if row["per"] not in made:
                self.bad("group_space", f"{where}: {row['name']} is per {row['per']!r}, which is not written before it")
                return
            n = len(made[row["per"]])
        if isinstance(n, bool) or not isinstance(n, int) or n < 0:
            self.bad("group_count", f"{where}: count of {row['name']} must be a whole number")
            return
        area = float(row["area"]) if "area" in row else float(row["w"]) * float(row["l"])
        if not area > 0:
            self.bad("group_space", f"{where}: {row['name']}: area must be above 0")
            return
        side = round(area ** 0.5, 3)
        wishes = {"group": g.path, "area": area, "min_width": float(row.get("min_width", default_min_width(area)))}
        tags = row.get("tags") or ()
        for i in range(n):
            name = f"{prefix}_{row['name']}" + ("" if n == 1 and "per" not in row else f"_{i + 1}")
            if name in self.spaces:
                self.bad("group_name", f"{where}: a space called {name} is already there")
                return
            self.spaces[name] = Space(name=name, w=float(row.get("w", side)), l=float(row.get("l", side)),
                                      h=float(row.get("h", self.brief.level_height or 3.0)), wishes=dict(wishes),
                                      tags=(tags,) if isinstance(tags, str) else tuple(tags),
                                      affinities=tuple(dict(a) for a in row.get("affinities") or ()))
            g.rooms.append(name)
            made.setdefault(row["name"], []).append(name)

    @staticmethod
    def find(name: str, made: dict) -> list[str]:
        """The rooms a short name stands for: `bed` for every bed, `studio_1` for the first studio."""
        if name in made:
            return made[name]
        base, _, i = name.rpartition("_")
        if base in made and i.isdigit() and 1 <= int(i) <= len(made[base]):
            return [made[base][int(i) - 1]]
        return []

    def settings(self, e: dict, g: Group, made: dict, where: str) -> None:
        area = sum(area_of(self.spaces[n]) for n in g.rooms)
        c = e.get("circulation") or ("own" if area >= OWN_FROM and g.parent is None else "shared")
        if c not in ("own", "shared"):
            self.bad("group_circulation", f"{where}: circulation must be own or shared, got {c!r}")
        elif c == "own" and g.parent is not None:
            self.bad("group_circulation", f"{where}: a group inside another uses that group's corridor; it cannot have its own")
        else:
            g.circulation = c
        for key, least in (("corridor", 1.2), ("hub_distance", 1.0)):
            v = e.get(key)
            if v is not None:
                if isinstance(v, bool) or not isinstance(v, (int, float)) or v < least:
                    self.bad("group_entry", f"{where}: {key} must be a length of at least {least} m, got {v!r}")
                else:
                    setattr(g, key, float(v))
        n = e.get("entrances", 1)
        if isinstance(n, bool) or not isinstance(n, int) or n < 1:
            self.bad("group_entry", f"{where}: entrances must be a whole number, 1 or more")
        else:
            g.entrances = n
        g.front = tuple(r for f in e.get("front") or () for r in self.find(f, made))
        for f in e.get("front") or ():
            if not self.find(f, made):
                self.bad("group_front", f"{where}: front names {f!r}, which is not a room of this group")
        if e.get("hub") is not None:
            hub = self.find(str(e["hub"]), made)
            if hub:
                g.hub = hub[0]
            else:
                self.bad("group_hub", f"{where}: the hub {e['hub']!r} is not a room of this group")
        lv = e.get("level")
        if lv is not None:
            if isinstance(lv, bool) or not isinstance(lv, int) or lv < 0:
                self.bad("group_level", f"{where}: level must be one storey, 0 or more; a department on two storeys is two groups")
            elif g.parent is not None:
                self.bad("group_level", f"{where}: a group inside another stands on that group's storey")
            else:
                g.level = lv
        g.affinities = tuple(e.get("affinities") or ())


def area_of(s: Space) -> float:
    return float(s.wishes.get("area", s.w * s.l))


def expand(brief: Brief) -> tuple[Brief, dict[str, Group], list[Problem]]:
    """(the brief with every group's rooms as spaces, the groups by path, what is wrong with the section)."""
    r = _Reader(brief)
    r.read(brief.groups)
    tops = {p for p, g in r.groups.items() if g.parent is None}
    base = {n["name"]: [t for t in tops if t == n["name"] or t.rpartition("_")[0] == n["name"]] for n in brief.groups
            if isinstance(n, dict) and isinstance(n.get("name"), str)}
    for g in r.groups.values():
        kept = []
        for a in g.affinities:
            kinds = [k for k in a if k in KINDS] if isinstance(a, dict) else []
            if g.parent is not None or len(kinds) != 1:
                r.bad("group_affinity", f"group {g.path}: {a!r} needs one of {', '.join(KINDS)}, on a group that is not inside another")
                continue
            kind, v = kinds[0], a[kinds[0]]
            strength = a.get("strength", "should")
            if strength not in ("must", "should"):
                r.bad("group_affinity", f"group {g.path}: strength must be must or should, got {strength!r}")
            if kind in ("ground", "top"):
                kept.append({"kind": kind, "others": [], "strength": strength})
            elif v in tops or v in base:
                kept.append({"kind": kind, "others": sorted(set(([v] if v in tops else []) + base.get(v, [])) - {g.path}), "strength": strength})
            else:
                r.bad("group_affinity", f"group {g.path}: {kind} names {v!r}, which is not a group of this brief")
        g.affinities = tuple(kept)
    for s in r.spaces.values():
        chain, n = set(), s.name
        while n and n not in chain:
            chain.add(n)
            n = r.spaces[n].wishes.get("via") if n in r.spaces else None
        if n:
            r.bad("group_via", f"{s.name} is entered from a room that is itself entered from {s.name}")
    spaces = list(r.spaces.values())
    if r.problems:
        return brief, r.groups, r.problems
    out = dataclasses.replace(brief, spaces=spaces, contacts=[tuple(c) for c in r.contacts], door_pairs=[tuple(c) for c in r.doors])
    return out, r.groups, []


# ----------------------------------------------------------------------------- doors

def doors(brief: Brief, t) -> list[dict]:
    """Every door the plan needs, and whether its wall is long enough: a room with `via` opens onto that room, any other onto the
    corridor of its group or, without one, onto the public corridor it touches; corridors, stairs and lifts open onto the street."""
    spec = door_spec(brief)
    jamb = 2 * to_mm(spec["jamb"])
    L = t.layout
    out: list[dict] = []

    def add(a: str, b: str | None, kind: str) -> None:
        need = to_mm(spec[kind]["w"]) + jamb
        have = t.touch(a, b)[0] if b else 0.0
        out.append({"a": a, "b": b or "nothing", "kind": kind, "wall": round(have / 1000, 3), "fits": bool(b) and have >= need})

    corridors = [s for s in brief.spaces if s.program == "corridor" and s.name in L]
    streets = [s.name for s in corridors if s.wishes.get("street")]
    halls = {top_of(s): s.name for s in corridors if top_of(s)}
    public = [s.name for s in corridors if not top_of(s)]
    longest = lambda a, names: max(((t.touch(a, n)[0], n) for n in names if n != a and t.touch(a, n)[0] > 0), default=(0, None))[1]  # noqa: E731
    seen = set()
    for s in brief.spaces:
        if s.name not in L:
            continue
        if s.program == "room":
            b = s.wishes.get("via") or halls.get(top_of(s)) or longest(s.name, public)
            add(s.name, b, "room")
            seen.add(frozenset((s.name, b)))
        elif s.program == "corridor" and s.name not in streets:
            add(s.name, longest(s.name, streets), "room")
        elif s.is_vertical:
            for k in streets:
                if t.zlap(s.name, k) > 0:
                    add(s.name, k, door_kind(s.program))
    for a, b in brief.door_pairs:
        if frozenset((a, b)) not in seen:
            add(a, b, "room")
    return out


# ----------------------------------------------------------------------------- what a group promises

def _pieces(t, names: list[str]) -> int:
    g = nx.Graph()
    g.add_nodes_from(names)
    inside = set(names)
    g.add_edges_from(tuple(p) for p in t.pairs() if p <= inside)
    return nx.number_connected_components(g)


def _list(items: list[str], n: int = 3) -> str:
    return "; ".join(items[:n]) + (f"; and {len(items) - n} more" if len(items) > n else "")


def rooms_of(brief: Brief, path: str, corridor: bool = True) -> list[str]:
    return [s.name for s in brief.spaces if (group_of(s) or "") == path or (group_of(s) or "").startswith(path + "/")
            if corridor or s.program == "room"]


def wishes_between(brief: Brief, groups: dict[str, Group], t, H: int) -> list[dict]:
    """Every affinity of a group, measured on the group's own body."""
    L = t.layout
    body = {p: [n for n in rooms_of(brief, p) if n in L] for p, g in groups.items() if g.parent is None}
    level = {p: min((L[n].z0 // H for n in ns), default=0) for p, ns in body.items()}
    walk = t.walk(brief)
    top = max(level.values(), default=0)
    out = []
    for p, g in groups.items():
        for a in g.affinities:
            if a["kind"] in ("ground", "top"):
                met = level[p] == (0 if a["kind"] == "ground" else top)
                out.append({"group": p, **a, "met": met, "got": f"storey {level[p]}"})
                continue
            for o in a["others"]:
                contact = sum(t.contact(x, y) for x in body[p] for y in body[o]) / 1e6
                if a["kind"] == "same_level":
                    met, got = level[p] == level[o], f"storeys {level[p]} and {level[o]}"
                elif a["kind"] == "apart":
                    met, got = contact < 0.01, f"{contact:.1f} m2 shared"
                elif a["kind"] == "stack":
                    over = sum(t.vertical(x, y) for x in body[p] for y in body[o])
                    share = over / max(1.0, min(sum(L[x].area for x in body[p]), sum(L[y].area for y in body[o])))
                    met, got = share >= 0.5, f"{share:.0%} of the smaller one over the other"
                else:                       # near: on one storey, and one public corridor away at most
                    d = min((nx.shortest_path_length(walk, x, y) for x in body[p] for y in body[o] if nx.has_path(walk, x, y)), default=None)
                    met, got = d is not None and level[p] == level[o] and d <= 4, f"{d} doors" if d is not None else "no way"
                out.append({"group": p, "kind": a["kind"], "others": [o], "strength": a["strength"], "met": bool(met), "got": got})
    return out


def check(brief: Brief, groups: dict[str, Group], t) -> dict[str, tuple[bool, str]]:
    """The promises of every group, each with a plain sentence when it fails. `brief` is the expanded one, with its corridors."""
    L = t.layout
    out: dict[str, tuple[bool, str]] = {}
    broken = []
    for p in groups:
        n = _pieces(t, [m for m in rooms_of(brief, p) if m in L])
        if n != 1:
            broken.append(f"{p} is in {n} pieces")
    out["group_whole"] = (not broken, _list(broken) or f"{len(groups)} groups, each in one piece")

    ds = doors(brief, t)
    tight = [f"{d['a']} has {d['wall']:g} m of wall to {d['b']}" for d in ds if not d["fits"]]
    out["doors"] = (not tight, _list(tight) or f"{len(ds)} doors have the wall they need")

    walk = t.walk(brief)
    public = {s.name for s in brief.spaces if s.is_circulation and not top_of(s)} & set(walk)
    bad = []
    for p, g in groups.items():
        if g.parent is not None:
            continue
        inside = {n for n in rooms_of(brief, p) if n in L}
        out_of = [e for e in walk.edges(inside) if len(inside & set(e)) == 1]
        private = [e for e in out_of if not public & set(e)]
        if private:
            bad.append(f"{p} has a door to a room of another group: {'–'.join(sorted(private[0]))}")
        if g.circulation == "own":
            halls = {n for n in inside if brief.space(n).program == "corridor"}
            loose = [n for n in sorted(inside - halls) if not halls or not nx.has_path(walk.subgraph(inside), n, next(iter(halls)))]
            if loose:
                bad.append(f"{p}: {loose[0]} cannot be reached inside the group")
            ways = [e for e in out_of if public & set(e)]
            room = sum(int(t.touch(*e)[0] // (to_mm(door_spec(brief)["room"]["w"]) + 2 * to_mm(door_spec(brief)["jamb"]))) for e in ways)
            if any(not halls & set(e) for e in ways):
                bad.append(f"{p}: a room opens straight onto the public corridor")
            if room < g.entrances:
                bad.append(f"{p} has wall for {room} of its {g.entrances} entrances")
        else:
            alone = walk.subgraph(inside | public)
            cut = [n for n in sorted(inside) if not any(nx.has_path(alone, n, q) for q in list(public)[:1])]
            if cut:
                bad.append(f"{p}: {cut[0]} cannot be reached without passing another group")
    out["group_access"] = (not bad, _list(bad) or "no department is a way through to another")

    far = []
    for p, g in groups.items():
        if g.hub and g.hub_distance and g.hub in L:
            c = L[g.hub].poly.centroid
            for n in g.rooms:
                if any(a.get("exterior") and a.get("strength") == "must" for a in brief.space(n).affinities):
                    q = L[n].poly.centroid
                    d = (abs(q.x - c.x) + abs(q.y - c.y)) / 1000
                    if d > g.hub_distance:
                        far.append(f"{n} is {d:.0f} m from {g.hub}, at most {g.hub_distance:g} m was asked")
    out["group_hub"] = (not far, _list(far) or "ok")

    off = []
    for s in brief.spaces:
        if s.program == "room" and s.name in L and "min_width" in s.wishes:
            a = L[s.name].area / 1e6
            if abs(a - area_of(s)) > AREA_BAND * area_of(s):
                off.append(f"{s.name} is {a:.1f} m2, {area_of(s):g} asked")
            if L[s.name].poly.buffer(-(to_mm(s.wishes["min_width"]) / 2 - 2)).is_empty:
                off.append(f"{s.name} is narrower than {s.wishes['min_width']:g} m everywhere")
    out["bands"] = (not off, _list(off) or "areas within 10 %, no room narrower than it asks")

    H = min(p.h for p in L.values())
    hard = [f"{w['group']} {w['kind']} {', '.join(w['others'])}: {w['got']}" for w in wishes_between(brief, groups, t, H)
            if w["strength"] == "must" and not w["met"]]
    out["group_affinities"] = (not hard, _list(hard) or "ok")
    return out
