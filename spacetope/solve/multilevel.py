"""Cores-first multi-level assembly (MANSION / Rodrigues discipline).

Shaft briefs (M7): each stair or lift is one tall box, placed once while assembling its first served level
and passed unchanged as a fixed box to every other level it serves; corridors and rooms on each level are
assembled around the shafts present there.
Legacy briefs: per-floor stair and lift members are copied to every level at the same footprint.
Each upper level gets a stacking bonus for wall planes aligned with the level below, inside the shared envelope."""
from __future__ import annotations

from dataclasses import asdict, replace

from ..brief import Brief
from ..levels import assign_levels, core_stacks, envelope_mm, level_height_mm, shafts
from ..placement import assembly_from_placement
from .beam import BeamParams, beam_search, effective_params, evaluate, planes
from .grid import Box, bounds


def _normalise_all(placement: dict[str, Box]) -> dict[str, Box]:
    bb = bounds(placement.values())
    return {n: Box(b.x - bb.x, b.y - bb.y, b.z, b.w, b.l, b.h) for n, b in placement.items()}


def beam_multilevel(brief: Brief, params: BeamParams | None = None, seed: int = 0,
                    base_options: int = 4, per_level: int = 2, scorer=None, batch_scorer=None,
                    trace: list | None = None, derivations: list | None = None,
                    grow: str | None = None, ways: dict[str, Box] | None = None) -> list[dict[str, Box]]:
    """`derivations`, when a list, receives one entry per returned option (M18): one move list per level, the
    cores copied from the level below recorded as fixed, not as moves (`beam.derivation_entry`).
    `ways`: corridors that stand already, on any level (M50 C); they are fixed too, and the rest is placed on them."""
    p = params or BeamParams()
    grow = grow or brief.grow or "corridor"
    n_levels = brief.levels or 1
    H = level_height_mm(brief)
    env = envelope_mm(brief)
    levels = assign_levels(brief, seed)
    stacks = core_stacks(brief, levels)
    shaft_list = shafts(brief)
    by_level = {k: [s for s in brief.spaces if not s.is_shaft and levels[s.name] == k] for k in range(n_levels)}
    for sh in shaft_list:
        by_level[sh.serves[0]].append(sh)  # a shaft is placed with its first served level
    laid = {k: {n: b for n, b in (ways or {}).items() if b.z == k * H} for k in range(n_levels)}
    by_level = {k: [s for s in v if s.name not in laid[k]] for k, v in by_level.items()}
    if n_levels == 1:
        return beam_search(brief, p, seed, spaces=by_level[0] if ways else None, fixed=laid[0] or None, envelope=env, height=H, scorer=scorer, batch_scorer=batch_scorer, trace=trace,
                           derivations=derivations, grow=grow)

    want = derivations is not None
    d0: list = []
    base = beam_search(brief, p, seed, spaces=by_level[0], fixed=laid[0] or None, envelope=env, height=H, z0=0,
                       normalise_output=False, redim=False, scorer=scorer, batch_scorer=batch_scorer, trace=trace,
                       derivations=d0 if want else None, grow=grow)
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
                                         if sh.serves[0] < k <= sh.serves[1] and sh.name in partial} | laid[k]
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
                                   derivations=dk if want else None, grow=grow)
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
            from .beam import box_list
            derivations.append({"brief": brief.name, "seed": seed, "params": asdict(effective_params(brief, p)), "grow": grow,
                                "levels": levels_of[id(combo)], "placement": {n: box_list(b) for n, b in pl.items()},
                                "signature": [list(c) for c in sig]})
        if len(results) >= p.k:
            break
    return results


def grown_ways(brief: Brief) -> list[str]:
    """The ways of growing `order_variants` tries (M30 B): the brief's own, then the order from before M30 and the
    other seeds. `core` needs a stair or a lift."""
    own = brief.grow or "corridor"
    others = [g for g in ("corridor", "hub", "core", "coalesce") if g != own and (g != "core" or any(s.is_vertical for s in brief.spaces))]
    return ([own] + others)[:brief.order_variants]


def doors_if_needed(search, brief: Brief, p: BeamParams, derivations: list | None = None) -> list[dict[str, Box]]:
    """`search(params, derivations)` without the door look-ahead; when it finds nothing or a plan fails the kernel-free
    checks, once more with it, and the result with more passing plans is kept (M31 C1). So a brief whose plans all pass
    keeps them. Only when `p.doors_ahead` is None and the brief is not `access: graph`, where look-ahead is always on."""
    if p.doors_ahead is not None or brief.access == "graph":
        return search(p, derivations)
    from ..preverify import preverify
    best, most = [], -1
    for ahead in (False, True):
        ders = None if derivations is None else []
        plans = search(replace(p, doors_ahead=ahead), ders)
        passing = sum(preverify(brief, pl)[0] for pl in plans)
        if passing > most:
            best, most, kept = plans, passing, ders
        if plans and passing == len(plans):
            break
    if derivations is not None:
        derivations.extend(kept)
    return best


def beam_grown(brief: Brief, params: BeamParams | None = None, seed: int = 0,
               derivations: list | None = None) -> list[dict[str, Box]]:
    """The beam on a brief as written (`_grown`), with the door look-ahead when it is needed."""
    return doors_if_needed(lambda p, ders: _grown(brief, p, seed, ders), brief, params or BeamParams(), derivations)


def _grown(brief: Brief, p: BeamParams, seed: int, derivations: list | None) -> list[dict[str, Box]]:
    """The beam on a brief as written: one level or several, in the brief's way of growing or in several of them
    (`order_variants`). Of several, the best `k` distinct options are kept: those that pass the kernel-free checks
    first, then by the beam's own score of the finished plan."""
    search = beam_multilevel if (brief.levels or 1) > 1 or brief.envelope else beam_search
    if brief.order_variants <= 1:
        return search(brief, p, seed, derivations=derivations)
    from ..preverify import preverify
    q = effective_params(brief, p)
    pool, seen = [], set()
    for way in grown_ways(brief):
        ders: list = []
        for pl, d in zip(search(brief, p, seed, derivations=ders, grow=way), ders, strict=True):
            sig = assembly_from_placement(brief, pl).signature()
            if sig not in seen:
                seen.add(sig)
                pool.append((not preverify(brief, pl)[0], -evaluate(brief, pl, q), pl, d))
    pool.sort(key=lambda t: t[:2])
    if derivations is not None:
        derivations.extend(d for *_, d in pool[:p.k])
    return [pl for _, _, pl, _ in pool[:p.k]]
