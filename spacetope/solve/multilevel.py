"""Cores-first multi-level assembly (MANSION / Rodrigues discipline).

Shaft briefs (M7): each stair or lift is one tall box, placed once while assembling its first served level
and passed unchanged as a fixed box to every other level it serves; corridors and rooms on each level are
assembled around the shafts present there.
Legacy briefs: per-floor stair and lift members are copied to every level at the same footprint.
Each upper level gets a stacking bonus for wall planes aligned with the level below, inside the shared envelope."""
from __future__ import annotations

from dataclasses import asdict

from ..brief import Brief
from ..levels import assign_levels, core_stacks, envelope_mm, level_height_mm, shafts
from ..placement import assembly_from_placement
from .beam import BeamParams, beam_search, planes
from .grid import Box, bounds


def _normalise_all(placement: dict[str, Box]) -> dict[str, Box]:
    bb = bounds(placement.values())
    return {n: Box(b.x - bb.x, b.y - bb.y, b.z, b.w, b.l, b.h) for n, b in placement.items()}


def beam_multilevel(brief: Brief, params: BeamParams | None = None, seed: int = 0,
                    base_options: int = 4, per_level: int = 2, scorer=None, batch_scorer=None,
                    trace: list | None = None, derivations: list | None = None) -> list[dict[str, Box]]:
    """`derivations`, when a list, receives one entry per returned option (M18): one move list per level, the
    cores copied from the level below recorded as fixed, not as moves (`beam.derivation_entry`)."""
    p = params or BeamParams()
    n_levels = brief.levels or 1
    H = level_height_mm(brief)
    env = envelope_mm(brief)
    levels = assign_levels(brief, seed)
    stacks = core_stacks(brief, levels)
    shaft_list = shafts(brief)
    by_level = {k: [s for s in brief.spaces if not s.is_shaft and levels[s.name] == k] for k in range(n_levels)}
    for sh in shaft_list:
        by_level[sh.serves[0]].append(sh)  # a shaft is placed with its first served level
    if n_levels == 1:
        return beam_search(brief, p, seed, envelope=env, height=H, scorer=scorer, batch_scorer=batch_scorer, trace=trace,
                           derivations=derivations)

    want = derivations is not None
    d0: list = []
    base = beam_search(brief, p, seed, spaces=by_level[0], envelope=env, height=H, z0=0,
                       normalise_output=False, redim=False, scorer=scorer, batch_scorer=batch_scorer, trace=trace,
                       derivations=d0 if want else None)
    combos: list[dict[str, Box]] = []
    levels_of: dict[int, list] = {}   # id(combo) -> per-level derivation entries (M18)
    for j, b0 in enumerate(base[:base_options]):
        partials = [dict(b0)]
        lv_of = {id(partials[0]): [d0[j]["levels"][0]] if want else []}
        for k in range(1, n_levels):
            nxt: list[dict[str, Box]] = []
            for partial in partials:
                lower = [b for b in partial.values() if b.z <= (k - 1) * H < b.z1]
                fixed: dict[str, Box] = {sh.name: partial[sh.name] for sh in shaft_list
                                         if sh.serves[0] < k <= sh.serves[1] and sh.name in partial}
                for stack in stacks:
                    # member on level k inherits the footprint of the member on level k-1
                    prev = [m for m in stack if levels[m] == k - 1 and m in partial]
                    cur = [m for m in stack if levels[m] == k]
                    if prev and cur:
                        pb = partial[prev[0]]
                        fixed[cur[0]] = Box(pb.x, pb.y, k * H, pb.w, pb.l, H)
                todo = [s for s in by_level[k] if s.name not in fixed]
                # the finished level underneath, by name: lets `stack` be judged when an upper room is placed (M20)
                below = {n: b for n, b in partial.items() if b.z1 == k * H and not brief.space(n).is_shaft}
                dk: list = []
                outs = beam_search(brief, p, seed + 100 * k, spaces=todo, fixed=fixed, below=below,
                                   context=list(partial.values()), ref_planes=planes(lower),
                                   envelope=env, height=H, z0=k * H, normalise_output=False, redim=False,
                                   scorer=scorer, batch_scorer=batch_scorer, trace=trace,
                                   derivations=dk if want else None)
                for i, o in enumerate(outs[:per_level]):
                    merged = dict(partial); merged.update(o)
                    nxt.append(merged)
                    if want:
                        lv_of[id(merged)] = lv_of[id(partial)] + [{**dk[i]["levels"][0], "level": k}]
            partials = nxt
        combos.extend(partials)
        if want:
            levels_of.update({id(pl): lv_of[id(pl)] for pl in partials})
    seen, results = set(), []
    for combo in combos:
        pl = combo
        pl = _normalise_all(pl)
        if env:
            bb = bounds(pl.values())
            if bb.w > env["w"] or bb.l > env["l"] or bb.z1 > env["h"]:
                continue
        sig = assembly_from_placement(brief, pl).signature()
        if sig in seen:
            continue
        seen.add(sig)
        results.append(pl)
        if want:
            from .beam import box_list, effective_params
            derivations.append({"brief": brief.name, "seed": seed, "params": asdict(effective_params(brief, p)),
                                "levels": levels_of[id(combo)], "placement": {n: box_list(b) for n, b in pl.items()},
                                "signature": [list(c) for c in sig]})
        if len(results) >= p.k:
            break
    return results
