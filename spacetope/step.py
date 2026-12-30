"""M18 step environment: the beam's moves, one decision at a time.

`StepEnv(brief, params, seed)` lays out a brief the way the beam does, but instead of keeping the best states it
waits for someone else (a person, a policy, a transformer) to choose each move from the legal set. It uses the
beam's own pieces: the space order (`placing_order`), starting lengths of corridors and hubs, the
envelope, cores-first stacking across levels with the beam's per-level seeds, and `moves_named` for the legal set.
A derivation from `beam_search(..., derivations=)` replayed move by move gives the beam's placement exactly.

    env = StepEnv(brief, seed=0); env.reset()
    while not env.done:
        move = choose(env.legal_moves())
        env.step(move)
    env.option()          # the finished placement, re-dimensioned like the beam's

`derive(brief, placement)` (M30 part E) goes the other way: it searches for an order of spaces and legal moves
that rebuilds the contacts of a given placement (from `cpsat`, `dual`, or a drawing) in `StepEnv`, so the layout
can enter a corpus as a derivation with correct legal sets. `replay(brief, derivation)` steps one through.

Adapter rule: no topologicpy here (tested by the M18 gate).
"""
from __future__ import annotations

import random
from dataclasses import dataclass, replace

from .brief import Brief, Space
from .levels import assign_levels, core_stacks, envelope_mm, level_height_mm, shafts
from .solve.beam import (OFFSET_STEP_MM, AffinityTerms, BeamParams, Move, State, box_list, effective_params, extend_state, look_ahead, moves_named, normalise,
                         placing_order, planes, redim_all, seed_moves, start_lengths, state_from_placed)
from .solve.grid import OPPOSITE, Box, bounds, contact_area
from .spacegraph import SIDES, Contact


@dataclass
class Obs:
    """What a policy sees before a decision."""
    level: int
    space_to_place: Space | None
    placement: dict[str, Box]
    legal: list[Move]


class StepEnv:
    def __init__(self, brief: Brief, params: BeamParams | None = None, seed: int = 0, grow: str | None = None) -> None:
        self.brief = brief
        self.grow = grow or brief.grow or "corridor"   # M30: an option of `order_variants` may have grown another way
        self.seed = seed
        self.params = effective_params(brief, params or BeamParams())
        self._raw = params or BeamParams()
        # the registry's rule: a brief with levels or an envelope goes through the cores-first assembly
        self.multi = (brief.levels or 1) > 1 or bool(brief.envelope)
        self.n_levels = (brief.levels or 1) if self.multi else 1

    # --- the episode --------------------------------------------------------------------------------------------
    def reset(self) -> Obs:
        b = self.brief
        if self.multi:
            self.H = level_height_mm(b)
            self.envelope = envelope_mm(b)
            self.levels = assign_levels(b, self.seed)
            self.stacks = core_stacks(b, self.levels)
            self.shaft_list = shafts(b)
            self.by_level = {k: [s for s in b.spaces if not s.is_shaft and self.levels[s.name] == k]
                             for k in range(self.n_levels)}
            for sh in self.shaft_list:
                self.by_level[sh.serves[0]].append(sh)
            if self.n_levels == 1:
                self.by_level = {0: None}  # beam_multilevel hands a one-level brief to beam_search whole
        else:
            self.H, self.envelope, self.levels = None, None, {}
            self.by_level = {0: None}  # beam_search(spaces=None): every space
        self.partial: dict[str, Box] = {}
        self._undo: list[dict] = []
        self.done = False
        self._start_level(0)
        return self.obs()

    def _start_level(self, k: int) -> None:
        b, p = self.brief, self.params
        self.level = k
        if k == 0:
            spaces, fixed, below, context, ref_planes = self.by_level[0], {}, None, None, None
            level_seed, z0 = self.seed, 0
        else:
            H, partial = self.H, self.partial
            lower = [bx for bx in partial.values() if bx.z <= (k - 1) * H < bx.z1]
            fixed = {sh.name: partial[sh.name] for sh in self.shaft_list
                     if sh.serves[0] < k <= sh.serves[1] and sh.name in partial}
            for stack in self.stacks:
                prev = [m for m in stack if self.levels[m] == k - 1 and m in partial]
                cur = [m for m in stack if self.levels[m] == k]
                if prev and cur:
                    pb = partial[prev[0]]
                    fixed[cur[0]] = Box(pb.x, pb.y, k * H, pb.w, pb.l, H)
            spaces = [s for s in self.by_level[k] if s.name not in fixed]
            below = {n: bx for n, bx in partial.items() if bx.z1 == k * H and not b.space(n).is_shaft}
            context, ref_planes = list(partial.values()), planes(lower)
            level_seed, z0 = self.seed + 100 * k, k * H
        rng = random.Random(level_seed)
        aff = AffinityTerms.of(b, p, below)
        order = placing_order(b, rng, spaces, p, self.grow, aff, fixed)
        self.aff, self.fixed, self.z0, self.context, self.ref_planes = aff, fixed, z0, context, ref_planes
        self.order = order
        self.tight = start_lengths(b, order, self.envelope, p, self.grow)
        self.ahead = look_ahead(b, p, order, fixed, self.envelope, context, self.tight)
        if fixed:
            self.state: State | None = state_from_placed(b, dict(fixed), p, ref_planes, aff)
        elif order:
            self.state = None  # the next move is the seed
        else:
            self.state = State({})
        self.i = 0
        if self.i >= len(self.order):
            self._finish_level()

    def _finish_level(self) -> None:
        if self.multi and self.n_levels > 1:
            self.partial = {**self.partial, **(self.state.placed if self.state is not None else {})}
        if self.level + 1 < self.n_levels:
            self._start_level(self.level + 1)
        else:
            self.done = True

    # --- what a policy sees -------------------------------------------------------------------------------------
    @property
    def space_to_place(self) -> Space | None:
        return None if self.done else self.order[self.i]

    @property
    def placement(self) -> dict[str, Box]:
        """Everything placed so far, raw (before the final normalising)."""
        return {**self.partial, **(self.state.placed if self.state is not None else {})}

    def move_context(self) -> dict:
        """The keyword arguments `beam.moves` is called with at this step."""
        return {"height": self.H, "envelope": self.envelope, "context": self.context, "level_z": self.z0,
                "tight": self.tight, "aff": self.aff, "grow": self.grow}

    def legal(self, at: dict | None = None) -> list[tuple[Move, dict[str, Box]]]:
        """The legal moves, each with the placement it leads to, in the beam's order. With `at` ({(host, side):
        steps}, M30 part E), the legal `offset` moves at those steps instead (see `beam.moves_named`)."""
        if self.done:
            return []
        space = self.order[self.i]
        if self.state is None:
            return [] if at is not None else seed_moves(space, self.params, self.H, self.tight, self.z0)
        out = moves_named(self.brief, self.state, space, self.params, **self.move_context(), at=at)
        if self.ahead is None:
            return out
        return [mv for mv in out if self.ahead.broken(mv[1]) is None] or out   # none left: as the beam then goes on (M31)

    def legal_moves(self) -> list[Move]:
        return [m for m, _ in self.legal()]

    def obs(self) -> Obs:
        return Obs(self.level, self.space_to_place, self.placement, self.legal_moves())

    def unplaced(self) -> list[Space]:
        """The spaces of this level still to place, in the current order."""
        return [] if self.done else list(self.order[self.i:])

    # --- acting -------------------------------------------------------------------------------------------------
    def place_next(self, name: str) -> Obs:
        """Make `name` (an unplaced space of this level) the next space to place, instead of the beam's choice.
        The rest keep their order. Used by `derive`; a policy that follows the beam's order never calls it."""
        names = [sp.name for sp in self.order[self.i:]]
        if name not in names:
            raise ValueError(f"{name} is not an unplaced space of level {self.level}")
        j = self.i + names.index(name)
        if j != self.i:
            order = list(self.order)
            order.insert(self.i, order.pop(j))
            self.order = order  # replaced, never mutated in place (undo keeps the old list)
        return self.obs()

    def step(self, move: Move | dict) -> Obs:
        if isinstance(move, dict):
            move = Move.from_dict(move)
        if self.done:
            raise ValueError("the episode is over")
        at = {(move.host, move.side): {move.offset}} if move.align == "offset" else None
        for m, pl in self.legal(at):
            if m == move:
                break
        else:
            raise ValueError(f"illegal move {move} for {self.order[self.i].name}")
        self._undo.append(self._save())
        b, p = self.brief, self.params
        if self.state is None:
            st = state_from_placed(b, pl, p, self.ref_planes, self.aff)
            st.moves = (m,)
        else:
            st = extend_state(b, self.state, pl, m.space, p, self.ref_planes, self.aff, move=m)
        self.state = st
        self.i += 1
        if self.i >= len(self.order):
            self._finish_level()
        return self.obs()

    def undo(self) -> Obs:
        if not self._undo:
            raise ValueError("nothing to undo")
        self.__dict__.update(self._undo.pop())
        return self.obs()

    _KEYS = ("level", "aff", "fixed", "z0", "context", "ref_planes", "order", "tight", "ahead", "state", "i", "partial", "done")

    def _save(self) -> dict:
        return {k: getattr(self, k) for k in self._KEYS}  # all replaced, never mutated in place

    def snapshot(self) -> tuple:
        """A comparable picture of the state (for tests)."""
        placed = self.state.placed if self.state is not None else {}
        moves = self.state.moves if self.state is not None else ()
        return (self.level, self.i, self.done, tuple(sorted(placed.items())), tuple(sorted(self.partial.items())),
                moves)

    # --- the result ---------------------------------------------------------------------------------------------
    def placement_before_redim(self) -> dict[str, Box]:
        """The finished placement, normalised as the beam normalises it, before re-dimensioning."""
        if not self.done:
            raise ValueError("the episode is not over")
        if self.multi and self.n_levels > 1:
            bb = bounds(self.partial.values())
            return {n: Box(bx.x - bb.x, bx.y - bb.y, bx.z, bx.w, bx.l, bx.h) for n, bx in self.partial.items()}
        return normalise(self.state.placed)

    def option(self) -> dict[str, Box]:
        """The finished placement as the beam returns it: re-dimensioned on one level (when the params say so)."""
        pl = self.placement_before_redim()
        if self.multi and self.n_levels > 1:
            return pl
        return redim_all(self.brief, [pl])[0] if self.params.redim else pl


# --- derive (M30 part E) --------------------------------------------------------------------------------------------
def _key(a: str, side_a: str, b: str, side_b: str) -> tuple:
    c = Contact(a, side_a, b, side_b).canonical()
    return (c.a, c.side_a, c.b, c.side_b)


def contacts(placement: dict[str, Box]) -> set[tuple]:
    """Every face contact with positive area, as canonical (a, side_a, b, side_b): the assembly signature's terms."""
    names = list(placement)
    out = set()
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            for side in SIDES:
                if contact_area(placement[a], placement[b], side) >= 1:
                    out.add(_key(a, side, b, OPPOSITE[side]))
    return out


def _contacts_with(name: str, box: Box, placed: dict[str, Box]) -> set[tuple]:
    out = set()
    for other, ob in placed.items():
        if other == name:
            continue
        for side in SIDES:
            if contact_area(box, ob, side) >= 1:
                out.add(_key(name, side, other, OPPOSITE[side]))
    return out


def _order(a: Box, b: Box, axis: str) -> int:
    """-1 if a lies wholly below b along the axis, +1 if wholly above, 0 if their extents overlap."""
    a0, a1 = (a.x, a.x1) if axis == "x" else (a.y, a.y1)
    b0, b1 = (b.x, b.x1) if axis == "x" else (b.y, b.y1)
    return -1 if a1 <= b0 else (1 if b1 <= a0 else 0)


class _Budget(Exception):
    pass


def derive(brief: Brief, placement: dict[str, Box], params: BeamParams | None = None, seed: int = 0,
           budget: int = 5000, max_departures: int = 3, offsets: bool = True,
           grow: str | None = None) -> dict | None:
    """An order of spaces and legal `StepEnv` moves whose placement has exactly the contacts of `placement`
    (the same assembly signature), or None. Positions and sizes may differ: the moves place spaces at their
    nominal sizes, as the beam does, and sizes are a later step (re-dimensioning).

    Search: at each step the next space, in the beam's order, that touches the spaces already placed (in
    `placement`); its legal moves are ranked closest to the target box first (position and size), and the search
    allows at most k departures from that ranking, for k = 0 .. `max_departures`. A move is kept
    only if every box it adds or changes (a stretchable corridor grows) has exactly the target's contacts with
    the boxes placed so far: a placed box only grows along a corridor, so a missing or extra contact is not
    repaired later. A room is also refused where it lies, along x or y, on the other side of a placed room from
    where the target has it (rooms never move, so the reversal would be permanent). Where the target's position
    is one no named kind gives (a solver's layout), `offset` moves at whole steps of OFFSET_STEP_MM are ranked
    with the named ones (`offsets=False` turns them off). `budget` caps the legal-set computations. Returns a
    derivation shaped like `beam.derivation_entry`, with `pass_` and `order` as found and `generator` left to the
    caller. `grow`: the way the placement was grown, when it is not the brief's own (an option of `order_variants`)."""
    target = contacts(placement)
    by_space: dict[str, set] = {}
    for c in target:
        by_space.setdefault(c[0], set()).add(c)
        by_space.setdefault(c[2], set()).add(c)
    # the layout is given, so nothing is to be kept open for it; its record says so and `replay` reads that (M31)
    env = StepEnv(brief, replace(params or BeamParams(), doors_ahead=False), seed, grow)
    env.reset()
    if env.multi:
        H = env.H
        for n, bx in placement.items():  # the level assignment must agree, or no derivation can match
            if n in env.levels and not brief.space(n).is_shaft and bx.z // H != env.levels[n]:
                return None
    calls = [0]
    path: list = []
    fixed_at: dict[int, dict] = {0: dict(env.fixed)}

    def required(name: str, placed: dict[str, Box]) -> set:
        return {c for c in by_space.get(name, ()) if (c[2] if c[0] == name else c[0]) in placed}

    def legal(at=None):
        calls[0] += 1
        if calls[0] > budget:
            raise _Budget
        return env.legal(at)

    def valid_moves(name: str, placed: dict[str, Box]) -> list[Move]:
        """The legal moves for `name` that keep the target's contacts and room order, best first: the named moves
        and, where the target's position is one no kind names, `offset` moves at the steps that put it there."""
        env.place_next(name)
        tb = placement.get(name)
        grows = brief.space(name).is_circulation  # a corridor grows, so its order with rooms can change
        ranked = legal()
        frames = [(0, 0)]
        if tb is not None and path:
            # the target's frame: a room anchors it exactly; before the first room only a corridor is placed, and a
            # corridor grows as rooms reach its ends, so it is tried aligned at both its ends
            rooms = [m.space for _, m in path if not brief.space(m.space).is_circulation]
            a = rooms[0] if rooms else path[0][1].space
            ta, pa = placement[a], placed[a]
            frames = [(ta.x - pa.x, ta.y - pa.y)]
            if not rooms:
                frames.append((ta.x1 - pa.x1, ta.y1 - pa.y1))
        if tb is not None and env.state is not None and offsets:
            ranked = ranked + legal(offset_steps(name, tb, placed, frames))
        if tb is not None:
            # closest to the target box first: position (in the target's frame) and size; stable, so the beam's
            # order decides among equals, and a named move comes before an offset move at the same distance
            def dist(mp, tb=tb, frames=frames):
                bx = mp[1][name]
                size = abs(bx.w - tb.w) + abs(bx.l - tb.l)
                return size + min(abs(bx.x + sx - tb.x) + abs(bx.y + sy - tb.y) for sx, sy in frames)
            ranked = sorted(ranked, key=lambda mp: (dist(mp), mp[0].align == "offset"))
        out = []
        for m, pl in ranked:
            # every box the move adds or changes (a stretchable corridor grows when a space is placed at its end)
            after = {**env.partial, **pl}
            changed = [n for n, bx in pl.items() if placed.get(n) != bx]
            if env.state is not None and any(_contacts_with(n, after[n], after) != required(n, after)
                                             for n in changed):
                continue
            if not grows and tb is not None and any(
                    _order(after[name], after[o], ax) * _order(tb, placement[o], ax) < 0
                    for o in placed if o in placement and not brief.space(o).is_circulation for ax in "xy"):
                continue  # two rooms in the reverse order of the target's: rooms never move, so a dead end
            out.append(m)
        return out

    def offset_steps(name: str, tb: Box, placed: dict[str, Box], frames: list) -> dict:
        """{(host, side): steps} that put `name` where the target has it, along each placed space it touches there:
        its low end, or its high end at either nominal length, rounded down and up to whole steps."""
        sp = brief.space(name)
        lengths = {sp.nominal_mm("w"), sp.nominal_mm("l")}
        at: dict = {}
        for c in required(name, placed):
            host, side = (c[2], c[3]) if c[0] == name else (c[0], c[1])
            hb = placed[host]
            axis = "y" if side in ("+x", "-x") else "x"
            lo_h = hb.y if axis == "y" else hb.x
            t_lo, t_hi = (tb.y, tb.y1) if axis == "y" else (tb.x, tb.x1)
            steps = set()
            for sx, sy in frames:
                shift = sy if axis == "y" else sx
                for pos in [t_lo - shift] + [t_hi - shift - n for n in lengths]:
                    q = (pos - lo_h) // OFFSET_STEP_MM
                    steps.update((q, q + 1))
            at[(host, side)] = steps
        return at

    def search(k: int) -> bool:
        """Depth-first, at most `k` departures from the best-ranked move (limited discrepancy search): the
        ranking is usually right, and a wrong choice near the top would otherwise use the whole budget below it.
        With departures left, they are tried before the best move, so the top of the path is revised first."""
        if env.done:
            return contacts(env.placement_before_redim()) == target
        placed = env.placement
        if not path and any(_contacts_with(n, bx, placed) != required(n, placed) for n, bx in env.fixed.items()):
            return False
        rank = {sp.name: i for i, sp in enumerate(env.order)}
        if env.state is None:  # a seed: the beam's first space, then the other circulation spaces
            cands = [sp.name for sp in env.unplaced() if sp is env.order[env.i] or sp.is_circulation]
        else:  # the beam's order among the spaces that touch what is placed
            cands = sorted((sp.name for sp in env.unplaced() if required(sp.name, placed)), key=rank.__getitem__)
        for name in cands:
            valid = valid_moves(name, placed)
            if not valid:
                continue  # this space cannot go next; the next one in order may
            tries = [(m, 1) for m in valid[1:]] + [(valid[0], 0)] if k > 0 else [(valid[0], 0)]
            for m, cost in tries:
                env.place_next(name)
                level = env.level
                env.step(m)
                path.append((level, m))
                if env.level != level:
                    fixed_at[env.level] = dict(env.fixed)
                if search(k - cost):
                    return True
                path.pop()
                env.undo()
            return False  # the space that can go next decides; another order adds nothing for this target
        return False

    ok = False
    try:
        for k in range(max_departures + 1):
            env.reset()
            path.clear()
            fixed_at.clear(); fixed_at[0] = dict(env.fixed)
            if search(k):
                ok = True
                break
    except _Budget:
        return None
    if not ok:
        return None
    levels = []
    for k in sorted({lv for lv, _ in path} | set(fixed_at)):
        moves = [m for lv, m in path if lv == k]
        levels.append({"level": k, "seed": seed + 100 * k if k else seed, "order": [m.space for m in moves],
                       "fixed": {n: box_list(b) for n, b in fixed_at.get(k, {}).items()}, "moves": moves})
    before = env.placement_before_redim()
    return {"brief": brief.name, "seed": seed, "derive_calls": calls[0], "grow": env.grow, "levels": levels,
            "placement": {n: box_list(b) for n, b in before.items()},
            "signature": [list(c) for c in sorted(contacts(before))]}


def replay(brief: Brief, derivation: dict, params: BeamParams | None = None) -> StepEnv:
    """Step a derivation (the beam's or `derive`'s) through `StepEnv`, following its order; the env when done."""
    # a record from before M31 has no `doors_ahead`: it was made without
    params = replace(params or BeamParams(), doors_ahead=derivation.get("params", {}).get("doors_ahead", False))
    env = StepEnv(brief, params, derivation["seed"], derivation.get("grow"))
    env.reset()
    for lv in derivation["levels"]:
        for m in lv["moves"]:
            m = Move.from_dict(m) if isinstance(m, dict) else m
            env.place_next(m.space)
            env.step(m)
    if not env.done:
        raise ValueError("the derivation ends before the episode")
    return env
