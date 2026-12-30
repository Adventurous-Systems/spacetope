import time
from spacetope import field, cells
from spacetope.brief import load
from spacetope.layout import conform
from topologicpy.CellComplex import CellComplex
from topologicpy.Cell import Cell
from topologicpy.Topology import Topology
from topologicpy.Vertex import Vertex
f = field.prepare(load("fixtures/field/club.yaml"), 4)
for kind in ("power", "grid", "voronoi"):
    try:
        lay = conform(field.build(f, field.relax(f, 4), kind))
    except Exception as e:
        print(kind, "skip", e); continue
    cs = [cells.prism_cell(n, p, {"name": n}) for n, p in lay.items()]
    want = sorted(p.volume / 1e9 for p in lay.values())
    for tol in (1e-4, 1e-5, 1e-6, 1e-7):
        t0 = time.perf_counter()
        cc = CellComplex.ByCells(cs, tolerance=tol, silent=True)
        dt = time.perf_counter() - t0
        if cc is None or not Topology.Cells(cc):
            print(f"{kind:8s} tol {tol:g}: nothing built ({dt:.2f}s)"); continue
        got = sorted(Cell.Volume(c) for c in Topology.Cells(cc))
        worst = max(abs(w - g) for w, g in zip(want, got)) if len(got) == len(want) else None
        print(f"{kind:8s} tol {tol:g}: {len(got)} cells of {len(want)}, worst volume error {worst if worst is None else round(worst * 1e9)} mm3, shared faces {len(CellComplex.NonManifoldFaces(cc) or [])} ({dt:.2f}s)")
def box(x, name="c"):
    return Cell.Box(origin=Vertex.ByCoordinates(x, 0, 0), width=4, length=4, height=3, placement="lowerleft")
for tol in (1e-4, 1e-6):
    for label, x in (("exact", 4), ("gap 0.05mm", 4 + 5e-5), ("gap 1mm", 4.001), ("overlap 0.05mm", 4 - 5e-5), ("overlap 1mm", 3.999)):
        cc = CellComplex.ByCells([box(0), box(x)], tolerance=tol, silent=True)
        n = None if cc is None else len(Topology.Cells(cc) or [])
        vols = [] if not n else [round(Cell.Volume(c), 6) for c in Topology.Cells(cc)]
        print(f"two boxes tol {tol:g} {label:15s}: {n} cells {vols}")
