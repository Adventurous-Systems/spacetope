"""M18 step environment: the beam's moves, one decision at a time.

`StepEnv(brief, params, seed)` lays out a brief the way the beam does, but instead of keeping the best states it
waits for someone else (a person, a policy, a transformer) to choose each move from the legal set. It uses the
beam's own pieces: the space order (`order_spaces`, `pair_adjacent`, affinity runs), tight-corridor lengths, the
envelope, cores-first stacking across levels with the beam's per-level seeds, and `moves_named` for the legal set.
A derivation from `beam_search(..., derivations=)` replayed move by move gives the beam's placement exactly.

    env = StepEnv(brief, seed=0); env.reset()
    while not env.done:
        move = choose(env.legal_moves())
        env.step(move)
    env.option()          # the finished placement, re-dimensioned like the beam's

Adapter rule: no topologicpy here (tested by the M18 gate).
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from .brief import Brief, Space
from .levels import assign_levels, core_stacks, envelope_mm, level_height_mm, shafts
from .solve.beam import (AffinityTerms, BeamParams, Move, State, effective_params, extend_state, moves_named, normalise,
                         order_spaces, pair_adjacent, planes, redim_all, seed_moves, state_from_placed, tight_corridors)
from .solve.grid import Box, bounds


@dataclass
class Obs:
    """What a policy sees before a decision."""
    level: int
    space_to_place: Space | None
    placement: dict[str, Box]
    legal: list[Move]


class StepEnv:
    def __init__(self, brief: Brief, params: BeamParams | None = None, seed: int = 0) -> None:
        self.brief = brief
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
        order = order_spaces(b, rng, spaces)
        aff = AffinityTerms.of(b, p, below)
        if p.pair_order:
            from .solve.beam import _must_pairs
            order = pair_adjacent(b, order, _must_pairs(aff))
        if aff is not None and p.affinity_order:
            order = aff.group_run(order)
        self.aff, self.fixed, self.z0, self.context, self.ref_planes = aff, fixed, z0, context, ref_planes
        self.order = order
        self.tight = tight_corridors(b, order, self.envelope, p)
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
                "tight": self.tight, "aff": self.aff}

    def legal(self) -> list[tuple[Move, dict[str, Box]]]:
        """The legal moves, each with the placement it leads to, in the beam's order."""
        if self.done:
            return []
        space = self.order[self.i]
        if self.state is None:
            return seed_moves(space, self.params, self.H, self.tight, self.z0)
        return moves_named(self.brief, self.state, space, self.params, **self.move_context())

    def legal_moves(self) -> list[Move]:
        return [m for m, _ in self.legal()]

    def obs(self) -> Obs:
        return Obs(self.level, self.space_to_place, self.placement, self.legal_moves())

    # --- acting -------------------------------------------------------------------------------------------------
    def step(self, move: Move | dict) -> Obs:
        if isinstance(move, dict):
            move = Move.from_dict(move)
        if self.done:
            raise ValueError("the episode is over")
        for m, pl in self.legal():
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

    _KEYS = ("level", "aff", "fixed", "z0", "context", "ref_planes", "order", "tight", "state", "i", "partial", "done")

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
