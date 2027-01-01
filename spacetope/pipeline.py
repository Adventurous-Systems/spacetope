"""Generate -> realise -> verify -> score -> rank. Produces Options and scoreboard rows."""
from __future__ import annotations

import inspect
import time
from dataclasses import dataclass, field

from . import affinity, orient
from .brief import Brief
from .placement import Placement, assembly_from_placement, space_graph, topology_classes  # noqa: F401 (re-exported)
from .realise import Realised
from .score import METRICS, analysis, score
from .verify import VerifyReport, verify


@dataclass
class Option:
    placement: Placement
    signature: tuple
    report: VerifyReport
    scores: dict[str, float] = field(default_factory=dict)
    generator: str = ""
    seed: int = 0
    analysis: dict = field(default_factory=dict)   # reported, not ranked (PLAN M9)
    growth: dict = field(default_factory=dict)     # access, and for the beam grow and the order of spaces per level (M30)

    @property
    def ok(self) -> bool:
        return self.report.ok

    @property
    def realised(self) -> Realised | None:
        return self.report.realised

    def to_dict(self) -> dict:
        return {"generator": self.generator, "seed": self.seed, "ok": self.ok, "scores": self.scores, "analysis": self.analysis,
                "signature": [list(s) for s in self.signature],
                "placement": {n: b.to_dict() for n, b in self.placement.items()},
                "verify": self.report.to_dict(), **self.growth}


def evaluate_placements(brief: Brief, placements: list[Placement], generator: str = "", seed: int = 0) -> list[Option]:
    opts = []
    for pl in placements:
        intent = assembly_from_placement(brief, pl)
        rep = verify(brief, pl, intent)
        sc = score(rep.realised) if rep.ok and rep.realised else {}
        an = analysis(rep.realised) if rep.ok and rep.realised else {}
        if rep.ok and rep.realised and affinity.expand(rep.realised.brief):
            an["affinity"] = affinity.measure(rep.realised.brief, pl)  # reported, not ranked (M19)
            for it in an["affinity"]["items"]:                          # what the generator did with this wish (M42)
                it["commitment"] = affinity.commitment(generator, it["kind"], it["strength"], bool(rep.realised.brief.circulation))
        opts.append(Option(pl, intent.signature(), rep, sc, generator, seed, an))
    return opts


# the one table `rank` and `evaluate_top` both read; `affinity` is 1.0 on a brief without affinities (PLAN M20)
RANK_WEIGHTS = {"adjacency": 10, "deviation": -5, "compactness": 3, "circulation": -1, "stacking": 1,
                "vertical": 10, "envelope_fit": 0, "daylight": 2, "affinity": 5}


def rank(options: list[Option], weights: dict[str, float] | None = None) -> list[Option]:
    w = dict(RANK_WEIGHTS)
    if weights:
        w.update(weights)
    def key(o: Option) -> float:
        return sum(w[m] * o.scores.get(m, 0.0) for m in METRICS) if o.ok else -1e9
    return sorted(options, key=key, reverse=True)


def evaluate_top(brief: Brief, placements: list[Placement], generator: str = "", seed: int = 0, keep: int = 3) -> tuple[list[Option], dict]:
    """PLAN M10: pre-verify every placement on integer boxes, rank on box-only scores, and build geometry only
    until `keep` options have passed the full verifier. Returns the built options and what was skipped."""
    from .score import cheap_scores
    from .verify import preverify
    passed = []
    rejected = 0
    for pl in placements:
        ok, _ = preverify(brief, pl)
        if ok:
            sc = cheap_scores(brief, pl)
            passed.append((sum(RANK_WEIGHTS[k] * sc.get(k, 0.0) for k in METRICS), pl))
        else:
            rejected += 1
    passed.sort(key=lambda t: t[0], reverse=True)
    out: list[Option] = []
    seen: set = set()
    built = 0
    for _, pl in passed:
        if sum(1 for o in out if o.ok) >= keep:
            break
        intent = assembly_from_placement(brief, pl)
        sig = intent.signature()
        if sig in seen:
            continue
        seen.add(sig)
        out.extend(evaluate_placements(brief, [pl], generator, seed)); built += 1
    return out, {"placements": len(placements), "prerejected": rejected, "built": built, "skipped": len(passed) - built}


def generate(gen, brief: Brief, seed: int = 0, params: dict | None = None, name: str = "",
             build: str = "all", keep: int = 3) -> tuple[list[Option], float, float]:
    if not brief.expanded:  # every brief is validated; circulation sections are expanded (M7)
        from .circulation import prepare
        brief, _ = prepare(brief)  # raises BriefInvalid with plain messages
    t0 = time.perf_counter()
    grown: list[dict] = []
    if "derivations" in inspect.signature(gen).parameters:
        placements = gen(brief, params, seed, derivations=grown)
    else:
        placements = gen(brief, params, seed)
    t_gen = time.perf_counter() - t0
    t1 = time.perf_counter()
    records: dict[int, dict] = {}
    growth = {id(pl): {"grow": d["grow"], "order": [lv["order"] for lv in d["levels"]]} for pl, d in zip(placements, grown)}
    if orient.wants_facade(brief):  # M21: turn or mirror each finished plan for its facade wishes, before de-duplication
        turned = []
        for pl in placements:
            q, rec = orient.best(brief, pl)
            records[id(q)] = rec
            if id(pl) in growth:
                growth[id(q)] = growth[id(pl)]
            turned.append(q)
        placements = turned
    if build == "top":
        options, _info = evaluate_top(brief, placements, name, seed, keep)
    else:
        options = evaluate_placements(brief, placements, name, seed)
    for o in options:
        o.growth = {"access": brief.access, **growth.get(id(o.placement), {})}
        if id(o.placement) in records:
            o.analysis["orientation"] = records[id(o.placement)]
    t_real = time.perf_counter() - t1
    return options, t_gen, t_real


def generate_forms(brief: Brief, seed: int = 0, k: int = 6, workers: int = 1, **kw) -> tuple[list[Option], float, float]:
    """Several plans with different forms of circulation (`rooms.options`, M50 C), each built and verified with its own corridor pieces, in the order
    found: the most coherent of every form first. `rank` is not for them: it would put the forms it likes together. Options, seconds to find, seconds to build."""
    from . import rooms
    t0 = time.perf_counter()
    plans = rooms.options(brief, seed, k, workers=workers, **kw)
    t1 = time.perf_counter()
    out = []
    for p in plans:
        pl, rec = orient.best(p.brief, p.placement) if orient.wants_facade(p.brief) else (p.placement, None)
        o = evaluate_placements(p.brief, [pl], p.by, seed)[0]
        o.analysis |= {"forms": {str(k): f for k, f in p.forms.items()}, "coherence": p.coherence, **({"orientation": rec} if rec else {})}
        o.growth = {"access": p.brief.access}
        out.append(o)
    return out, t1 - t0, time.perf_counter() - t1


def summarise(brief: Brief, options: list[Option], t_gen: float, t_real: float) -> dict:
    """One scoreboard row from options already built."""
    ok = [o for o in options if o.ok]
    distinct = len({o.signature for o in ok})
    expanded = ok[0].realised.brief if ok and ok[0].realised is not None else brief
    distinct_topologies = len(set(topology_classes(expanded, [o.placement for o in ok]))) if ok else 0
    def mean(metric: str) -> float:
        return round(sum(o.scores[metric] for o in ok) / len(ok), 4) if ok else 0.0
    return {"options": len(options), "verified": len(ok), "distinct": distinct, "distinct_topologies": distinct_topologies,
            **{m: mean(m) for m in METRICS}, "t_gen": round(t_gen, 3), "t_realise": round(t_real, 3)}


def run_generator(gen, brief: Brief, seed: int = 0, params: dict | None = None, name: str = "") -> dict:
    options, t_gen, t_real = generate(gen, brief, seed, params, name)
    return summarise(brief, options, t_gen, t_real)


def generate_with_fallback(brief: Brief, seed: int = 0, cpsat_seconds: float = 60.0,
                           params: dict | None = None) -> list[Option]:
    """M30 part E: the fallback order per brief. The beam first; if none of its options verifies, `cpsat` within
    `cpsat_seconds`. Each option carries the generator that made it (`Option.generator`). `cpsat` is not
    deterministic under load (OR-Tools 9.15, tied optima), so a corpus stores the layouts it returns."""
    from .solve.registry import GENERATORS, GeneratorUnsupported, unsupported_reason
    no_beam, no_cpsat = unsupported_reason("beam", brief), unsupported_reason("cpsat", brief)
    if no_beam and no_cpsat:                    # a room over several levels (M43) in a brief with access: graph (M30)
        raise GeneratorUnsupported(f"{no_beam}; {no_cpsat}")
    options: list[Option] = []
    if not no_beam:                             # a room over several levels goes straight to cpsat (M43)
        options, _, _ = generate(GENERATORS["beam"], brief, seed, params, "beam")
    if any(o.ok for o in options) or no_cpsat:
        return options
    cp, _, _ = generate(GENERATORS["cpsat"], brief, seed, {"time_limit": cpsat_seconds}, "cpsat")
    return options + cp
