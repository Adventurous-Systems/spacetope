"""Generator registry: name -> callable(brief, params, seed) -> list[placement]."""
from .beam import BeamParams
from .multilevel import beam_grown
from .treemap import treemap
from .cpsat import cpsat_generator
from .dual import NotPlanar, WillNotTile, dual_generator


def _beam(brief, params, seed, derivations=None):
    """`derivations`, when a list, receives one derivation per returned option (M18)."""
    reason = unsupported_reason("beam", brief)
    if reason:
        raise GeneratorUnsupported(reason)
    return beam_grown(brief, BeamParams(**(params or {})), seed, derivations=derivations)


class GeneratorUnsupported(ValueError):
    """The generator cannot handle this kind of brief (M7.5)."""


# What each generator can do; the API and the UI read this.
CAPABILITIES = {
    "treemap": {"multi_level": False},
    "beam": {"multi_level": True},
    "cpsat": {"multi_level": True, "access_graph": False},   # its access rule is still "every room touches a corridor" (M31 E)
    "dual": {"multi_level": False},
}


# What a user can choose: the generators, and the engine that runs the beam and cpsat for several forms of circulation (M50 C, `pipeline.generate_forms`).
CHOICES = {**CAPABILITIES, "forms": {"multi_level": True}}


def unsupported_reason(name: str, brief) -> str | None:
    caps = CAPABILITIES.get(name)
    if caps and not caps["multi_level"] and (brief.levels or 1) > 1:
        return f"{name} is single-level only"
    if caps and name != "cpsat" and any(s.is_tall and s.serves[1] > s.serves[0] for s in brief.spaces):
        return f"{name} cannot place a room that spans several levels; use cpsat"
    if caps and brief.access == "graph" and not caps.get("access_graph", True):
        return f"{name} still asks every room to touch a corridor, so it cannot lay out a brief with access: graph; use beam"
    return None


def _cpsat(brief, params=None, seed=0, info=None):
    """`info`, when a dict, receives the solver's status (M18a)."""
    reason = unsupported_reason("cpsat", brief)
    if reason:
        raise GeneratorUnsupported(reason)
    return cpsat_generator(brief, params, seed, info)


def _treemap(brief, params, seed):
    reason = unsupported_reason("treemap", brief)
    if reason:
        raise GeneratorUnsupported(reason)
    return treemap(brief, params, seed)


def _dual(brief, params, seed):
    reason = unsupported_reason("dual", brief)
    if reason:
        raise GeneratorUnsupported(reason)
    try:
        return dual_generator(brief, params, seed)
    except (NotPlanar, WillNotTile) as e:
        raise GeneratorUnsupported(f"dual: {e}") from e


GENERATORS = {"treemap": _treemap, "beam": _beam, "cpsat": _cpsat, "dual": _dual}
