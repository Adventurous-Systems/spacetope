"""The architect's brief: spaces with nominal dimensions, tolerance bands, programs and wishes."""
from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable

import yaml

from .units import to_mm

AXES = ("w", "l", "h")
PROGRAMS = ("room", "corridor", "stair", "elevator", "void")
CIRCULATION = ("corridor", "stair", "elevator")

# Default tolerance bands per program as (lo_frac, hi_frac) per axis.
# Corridors: fixed width, free length up to 3x nominal. Cores: fixed footprint.
DEFAULT_BANDS: dict[str, dict[str, tuple[float, float]]] = {
    "room": {"w": (-0.10, 0.10), "l": (-0.10, 0.10), "h": (0.0, 0.0)},
    "corridor": {"w": (0.0, 0.0), "l": (-0.5, 2.0), "h": (0.0, 0.0)},
    "stair": {"w": (0.0, 0.0), "l": (0.0, 0.0), "h": (0.0, 0.0)},
    "elevator": {"w": (0.0, 0.0), "l": (0.0, 0.0), "h": (0.0, 0.0)},
    "void": {"w": (-0.9, 3.0), "l": (-0.9, 3.0), "h": (0.0, 0.0)},
}


class BriefError(ValueError):
    pass


HEIGHT_MODES = ("request", "minimum")
MIN_HEIGHT_MM = 2200        # no space is lower than this, as written in a brief or as built (`preverify.check_bands`)


@dataclass(frozen=True)
class Space:
    name: str
    w: float
    l: float
    h: float
    program: str = "room"
    tol: float | dict[str, tuple[float, float]] | None = None
    wishes: dict[str, Any] = field(default_factory=dict)
    serves: tuple[int, int] | None = None   # inclusive range of levels: a stair's or lift's shaft (M7), a tall room (M43)
    tags: tuple[str, ...] = ()               # free labels that affinity rules select by (M19)
    affinities: tuple[dict, ...] = ()        # wishes about this space, as written (M19); read by `affinity.expand`
    covered: bool = True                     # counts towards `site.coverage_max`; False for an open court or terrace (M43)
    height_mode: str = "request"             # "request": the level height may override h; "minimum": the space must clear h
    through: bool | None = None              # may people pass through it (`access: graph`, M30)? None = the program's default

    def __post_init__(self) -> None:
        if self.program not in PROGRAMS:
            raise BriefError(f"{self.name}: unknown program {self.program!r}")
        for a in AXES:
            if getattr(self, a) <= 0:
                raise BriefError(f"{self.name}: {a} must be positive")
        if self.height_mode not in HEIGHT_MODES:
            raise BriefError(f"{self.name}: height_mode must be one of {', '.join(HEIGHT_MODES)}, got {self.height_mode!r}")
        if self.nominal_mm("h") < MIN_HEIGHT_MM:
            raise BriefError(f"{self.name}: height {self.h} m is below the minimum of {MIN_HEIGHT_MM / 1000} m")

    def nominal(self, axis: str) -> float:
        return float(getattr(self, axis))

    def nominal_mm(self, axis: str) -> int:
        return to_mm(self.nominal(axis))

    def fractions(self, axis: str) -> tuple[float, float]:
        """(lo_frac, hi_frac) for an axis: explicit dict > symmetric float > program default."""
        if isinstance(self.tol, dict) and axis in self.tol:
            lo, hi = self.tol[axis]
            return float(lo), float(hi)
        if isinstance(self.tol, (int, float)):
            t = float(self.tol)
            if axis == "h":
                return (0.0, 0.0)
            return (-t, t)
        return DEFAULT_BANDS[self.program][axis]

    def band(self, axis: str) -> tuple[int, int]:
        """Integer-mm (lo, hi) inclusive band for an axis; lo <= nominal <= hi, lo >= 1."""
        n = self.nominal_mm(axis)
        lo_f, hi_f = self.fractions(axis)
        lo = max(1, int(round(n * (1 + lo_f))))
        hi = max(lo, int(round(n * (1 + hi_f))))
        if not (lo <= n <= hi):
            raise BriefError(f"{self.name}: band for {axis} does not contain the nominal")
        return lo, hi

    @property
    def height_is_minimum(self) -> bool:
        """The height is something to clear (an auditorium), not a request that the level height may override."""
        return self.height_mode == "minimum"

    def levels_spanned(self, level_height_mm: int) -> int:
        """How many levels the space needs to reach its height: one for a request, as many as it takes for a minimum."""
        if not self.height_is_minimum:
            return 1
        return max(1, -(-self.nominal_mm("h") // max(1, level_height_mm)))

    @property
    def is_circulation(self) -> bool:
        return self.program in CIRCULATION

    @property
    def is_vertical(self) -> bool:
        return self.program in ("stair", "elevator")

    @property
    def passable(self) -> bool:
        """People may walk through it to reach another space (M30): as marked, else corridors and stairs only."""
        return self.program in ("corridor", "stair") if self.through is None else self.through

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"name": self.name, "w": self.w, "l": self.l, "h": self.h, "program": self.program}
        if self.tol is not None:
            d["tol"] = self.tol
        if self.wishes:
            d["wishes"] = dict(self.wishes)
        if self.serves is not None:
            d["serves"] = [int(self.serves[0]), int(self.serves[1])]
        if self.tags:
            d["tags"] = list(self.tags)
        if self.affinities:
            d["affinities"] = [dict(a) if isinstance(a, dict) else a for a in self.affinities]
        if not self.covered:
            d["covered"] = False
        if self.height_is_minimum:
            d["height_mode"] = self.height_mode
        if self.through is not None:
            d["through"] = self.through
        return d

    @property
    def is_shaft(self) -> bool:
        return self.is_vertical and self.serves is not None

    @property
    def is_tall(self) -> bool:
        """A space other than a stair or lift that names the levels it stands on (M43)."""
        return self.serves is not None and not self.is_vertical


@dataclass
class Brief:
    name: str
    spaces: list[Space]
    contacts: list[tuple[str, str]] = field(default_factory=list)  # required contacts (a, b)
    envelope: dict[str, float] | None = None  # {"w","l","h"} metres, AABB from origin (M3)
    levels: int | None = None  # number of distinct z-bands (M3)
    level_height: float | None = None
    circulation: dict[str, Any] | None = None  # compact corridor/stairs/lifts/doors section (M7)
    door_pairs: list[tuple[str, str]] = field(default_factory=list)  # contacts explicitly marked {door: true}
    affinities: list[dict] = field(default_factory=list)  # brief-level affinities as written (M19)
    site: dict | None = None  # {north: degrees clockwise from plan +y, hemisphere: N|S}, as written (M21);
    #                           `boundary` and `setback` are accepted but nothing reads them since M49 A
    paths: list[dict] = field(default_factory=list)  # routes through the site, as written; read by `storeys`
    void: dict | None = None  # {blocks: [{boundary: [[x, y], ...], levels: [from, to]}]}: the volume to fill (M29)
    groups: list[dict] = field(default_factory=list)  # departments, as written; read by `groups.expand` (M49 C)
    walls: str = "square"  # or `follow`: the walls of a volume take the directions of its site (M49 E)
    sets: list[dict] = field(default_factory=list)  # sets of spaces, as written; read by `sets.read` (M49 J)
    expanded: bool = False  # True once circulation has been expanded into concrete spaces
    no_doors: list[tuple[str, str]] = field(default_factory=list)  # contacts marked {door: false} (M30)
    grow: str | None = None  # how the beam grows the plan: corridor (default) | hub | core | coalesce (M30) | network (M31)
    order_variants: int = 1  # how many growing orders the beam tries, its own first (M30)
    contact_wall: float | None = None  # metres of wall two spaces with a named contact share at least; None: any wall counts (M50 C)

    def __post_init__(self) -> None:
        names = [s.name for s in self.spaces]
        if len(set(names)) != len(names):
            raise BriefError("duplicate space names")
        if self.envelope is not None:  # consumers index all three (review 2026-09-13, #2)
            missing = [k for k in ("w", "l", "h") if self.envelope.get(k) is None]
            if missing:
                raise BriefError(f"envelope needs w, l and h in metres; missing {', '.join(missing)}")
            self.envelope = {k: float(self.envelope[k]) for k in ("w", "l", "h")}
            if any(v <= 0 for v in self.envelope.values()):
                raise BriefError("envelope dimensions must be positive")
        if self.level_height is not None:  # whole millimetres, so metres and mm never disagree (review #3)
            self.level_height = round(float(self.level_height), 3)
            if self.level_height <= 0:
                raise BriefError("level_height must be positive")
        if self.contact_wall is not None:
            self.contact_wall = round(float(self.contact_wall), 3)
            if self.contact_wall <= 0:
                raise BriefError("contact_wall must be positive")
        if any(s.is_tall for s in self.spaces):
            self.spaces = [self._tall(s) if s.is_tall else s for s in self.spaces]
        known = set(names) | (set() if self.expanded else set(generated_names(self)))
        known |= {str(p["name"]) for p in self.paths if isinstance(p, dict) and "name" in p}  # a contact may name a path
        norm: list[tuple[str, str]] = []
        for a, b in self.contacts:
            if a not in known or b not in known:
                raise BriefError(f"contact {a}-{b} references an unknown space")
            if a == b:
                raise BriefError(f"contact {a}-{a} is self-referential")
            norm.append((a, b))
        self.contacts = norm
        pairs = {frozenset(c) for c in norm}
        doors: list[tuple[str, str]] = []
        for a, b in self.door_pairs:
            if frozenset((a, b)) not in pairs:
                raise BriefError(f"door {a}-{b} has no matching contact")
            doors.append((a, b))
        self.door_pairs = doors

    def _tall(self, s: Space) -> Space:
        """A tall space with the height its levels give it, or a plain error (M43)."""
        (lo, hi), n = s.serves, int(self.levels or 1)
        if s.program == "corridor":
            raise BriefError(f"{s.name}: a corridor stands on one level; use wishes.level instead of serves")
        if not 0 <= lo <= hi < n:
            raise BriefError(f"{s.name} serves levels {lo}–{hi}, the brief has levels 0–{n - 1}")
        if s.wishes.get("level", lo) != lo:
            raise BriefError(f"{s.name} asks for level {s.wishes['level']} but serves levels {lo}–{hi}")
        if self.level_height is None:
            if hi > lo:
                raise BriefError(f"{s.name} spans several levels, so the brief needs a level_height")
            return s
        return replace(s, h=round((hi - lo + 1) * self.level_height, 3))

    @property
    def by_name(self) -> dict[str, Space]:
        # built once per spaces list: `space()` runs a million times in a beam search (PLAN M20, time ceiling).
        # Nothing edits `spaces` in place; `dataclasses.replace` gives a new list and so a new index.
        key = (id(self.spaces), len(self.spaces))
        cached = self.__dict__.get("_by_name")
        if cached is None or cached[0] != key:
            cached = self.__dict__["_by_name"] = (key, {s.name: s for s in self.spaces})
        return cached[1]

    def space(self, name: str) -> Space:
        return self.by_name[name]

    def required_pairs(self) -> set[frozenset[str]]:
        return {frozenset(p) for p in self.contacts}

    def wall_need_mm(self, a: str, b: str) -> int:
        """Wall a named contact asks for under `contact_wall`; 0 for other pairs. Read for every pair a search tries, so kept on the brief."""
        if self.contact_wall is None:
            return 0
        key = (id(self.contacts), len(self.contacts))
        got = self.__dict__.get("_named")
        if got is None or got[0] != key:
            got = self.__dict__["_named"] = (key, self.required_pairs())
        return to_mm(self.contact_wall) if frozenset((a, b)) in got[1] else 0

    def marked_door_pairs(self) -> set[frozenset[str]]:
        return {frozenset(p) for p in self.door_pairs}

    @property
    def access(self) -> str:
        """`corridor` (every room has a door to a corridor) or `graph` (doors follow the contacts, M30)."""
        return str((self.circulation or {}).get("access") or "corridor")

    # --- serialisation -----------------------------------------------------
    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Brief":
        spaces = []
        for s in d.get("spaces", []):
            s = dict(s)
            tol = s.get("tol")
            if isinstance(tol, dict):
                tol = {k: (float(v[0]), float(v[1])) for k, v in tol.items()}
            serves = s.get("serves")
            tags = s.get("tags") or ()
            tags = (str(tags),) if isinstance(tags, str) else tuple(str(t) for t in tags)
            affs = tuple(dict(a) if isinstance(a, dict) else a for a in (s.get("affinities") or ()))
            if "area" in s and "w" not in s and "l" not in s:   # a schedule row: an area, no shape yet (M27)
                s["w"] = s["l"] = round(float(s["area"]) ** 0.5, 3)
            s.setdefault("h", d.get("level_height") or 3.0)
            spaces.append(Space(name=str(s["name"]), w=float(s["w"]), l=float(s["l"]), h=float(s["h"]),
                                program=s.get("program", "room"), tol=tol, wishes=dict(s.get("wishes", {}) or {}),
                                serves=(int(serves[0]), int(serves[1])) if serves is not None else None,
                                tags=tags, affinities=affs, covered=bool(s.get("covered", True)),
                                height_mode=str(s.get("height_mode", "request")),
                                through=bool(s["through"]) if s.get("through") is not None else None))
        contacts, door_pairs, no_doors = [], [], []
        for c in d.get("contacts", []):
            if len(c) not in (2, 3):
                raise BriefError(f"contact {c!r} must be [a, b] or [a, b, {{door: true}}]")
            a, b = str(c[0]), str(c[1])
            contacts.append((a, b))
            if len(c) == 3 and isinstance(c[2], dict) and c[2].get("door"):
                door_pairs.append((a, b))
            elif len(c) == 3 and isinstance(c[2], dict) and c[2].get("door") is False:
                no_doors.append((a, b))
        return cls(name=str(d.get("name", "brief")), spaces=spaces, contacts=contacts,
                   envelope=d.get("envelope"), levels=d.get("levels"), level_height=d.get("level_height"),
                   circulation=d.get("circulation"), door_pairs=door_pairs, expanded=bool(d.get("expanded", False)),
                   affinities=[dict(a) if isinstance(a, dict) else a for a in (d.get("affinities") or [])],
                   site=dict(d["site"]) if isinstance(d.get("site"), dict) else d.get("site"),
                   paths=[dict(p) if isinstance(p, dict) else p for p in (d.get("paths") or [])],
                   void=dict(d["void"]) if isinstance(d.get("void"), dict) else d.get("void"),
                   groups=[dict(g) if isinstance(g, dict) else g for g in (d.get("groups") or [])],
                   walls=str(d.get("walls") or "square"),
                   sets=[dict(g) if isinstance(g, dict) else g for g in (d.get("sets") or [])],
                   no_doors=no_doors, grow=d.get("grow"), order_variants=d.get("order_variants", 1),
                   contact_wall=d.get("contact_wall"))

    @classmethod
    def from_path(cls, path: str | Path) -> "Brief":
        p = Path(path)
        text = p.read_text()
        data = json.loads(text) if p.suffix == ".json" else yaml.safe_load(text)
        return cls.from_dict(data)

    def to_dict(self) -> dict[str, Any]:
        doors = self.marked_door_pairs()
        d: dict[str, Any] = {"name": self.name, "spaces": [s.to_dict() for s in self.spaces],
                             "contacts": [list(c) + ([{"door": True}] if frozenset(c) in doors else []) for c in self.contacts]}
        if self.envelope:
            d["envelope"] = dict(self.envelope)
        if self.levels is not None:
            d["levels"] = self.levels
        if self.level_height is not None:
            d["level_height"] = self.level_height
        if self.circulation is not None:
            d["circulation"] = self.circulation
        if self.affinities:
            d["affinities"] = [dict(a) if isinstance(a, dict) else a for a in self.affinities]
        if self.site is not None:
            d["site"] = dict(self.site) if isinstance(self.site, dict) else self.site
        if self.paths:
            d["paths"] = [dict(p) if isinstance(p, dict) else p for p in self.paths]
        if self.void is not None:
            d["void"] = dict(self.void) if isinstance(self.void, dict) else self.void
        if self.groups:
            d["groups"] = [dict(g) if isinstance(g, dict) else g for g in self.groups]
        if self.walls != "square":
            d["walls"] = self.walls
        if self.sets:
            d["sets"] = [dict(g) if isinstance(g, dict) else g for g in self.sets]
        if self.expanded:
            d["expanded"] = True
        if self.no_doors:
            closed = {frozenset(p) for p in self.no_doors}
            d["contacts"] = [[*c, {"door": False}] if frozenset(c[:2]) in closed else c for c in d["contacts"]]
        if self.grow is not None:
            d["grow"] = self.grow
        if self.order_variants != 1:
            d["order_variants"] = self.order_variants
        if self.contact_wall is not None:
            d["contact_wall"] = self.contact_wall
        return d

    def to_yaml(self) -> str:
        return yaml.safe_dump(self.to_dict(), sort_keys=False)


def corridor_segments(brief: "Brief") -> int:
    """How many boxes each level's corridor is made of (M15b). 1 = one straight corridor, the default."""
    c = (brief.circulation or {}).get("corridor") or {}
    try:
        return max(1, int(c.get("segments", 1) or 1))
    except (TypeError, ValueError):
        return 1


def corridor_names(brief: "Brief", level: int) -> list[str]:
    """The corridor spaces expansion creates on one level: `corridor_<k>`, or `corridor_<k>_1..N` when chained."""
    n = corridor_segments(brief)
    return [f"corridor_{level}"] if n == 1 else [f"corridor_{level}_{i + 1}" for i in range(n)]


def generated_names(brief: "Brief") -> list[str]:
    """Names that expanding `brief.circulation` will create (corridor_<k>, stairs, lifts). With chained corridors
    the spine name `corridor_<k>` stays accepted as an alias so briefs written for one corridor still load; the
    contacts that use it are dropped during expansion with a warning (M15b)."""
    circ = brief.circulation or {}
    n = int(brief.levels or 1)
    out: list[str] = []
    if circ.get("corridor"):
        for k in range(n):
            out.append(f"corridor_{k}")
            out += [nm for nm in corridor_names(brief, k) if nm != f"corridor_{k}"]
    for key in ("stairs", "lifts"):
        out += [str(item["name"]) for item in (circ.get(key) or []) if "name" in item]
    from .network import node_names  # lazy: network imports this module
    out += node_names(brief)
    return out


def load(path: str | Path) -> Brief:
    return Brief.from_path(path)
