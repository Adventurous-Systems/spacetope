"""Which geometry kernel topologicpy is running on, and the version pinned for it (docs/PLAN0.md).

topologicpy 0.9.97 has one backend, PythonOCC. Up to 0.9.71 there were two, chosen by TOPOLOGICPY_CORE_BACKEND.
options.json records the answer, so a stored option says which kernel built it."""
from __future__ import annotations

PINS = {"pythonocc": "8.0.1"}  # pythonocc-core 8.0.1.x from conda-forge, on OCCT 8.0.1
_NAMES = {"PythonOCCBackend": "pythonocc"}


def active() -> dict[str, str]:
    """{"backend": "pythonocc", "version": ...} for the kernel topologicpy is using now."""
    import OCC
    from topologicpy.Core import Core
    name = Core.Backend().__class__.__name__
    return {"backend": _NAMES.get(name, name), "version": OCC.VERSION}
