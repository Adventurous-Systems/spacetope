"""PLAN0 step 0.2: the two-box facts on topologicpy 0.9.97 / PythonOCC. Run with .venv-occ/bin/python."""
from topologicpy.Vertex import Vertex
from topologicpy.Cell import Cell
from topologicpy.CellComplex import CellComplex
from topologicpy.Topology import Topology
from topologicpy.Dictionary import Dictionary
from topologicpy.Face import Face
from topologicpy.TGraph import TGraph


def box(x, y, z, w, l, h, name):
    c = Cell.Box(origin=Vertex.ByCoordinates(x, y, z), width=w, length=l, height=h, placement="lowerleft")
    Topology.SetDictionary(c, Dictionary.ByKeysValues(["name"], [name]))
    return c


def report(label, bx, **kw):
    cc = CellComplex.ByCells([box(0, 0, 0, 4, 4, 3, "A"), box(bx, 0, 0, 4, 4, 3, "B")], silent=True, **kw)
    if cc is None:
        print(f"{label:34s} None"); return
    cells = Topology.Cells(cc) or []
    shared = CellComplex.NonManifoldFaces(cc) or [] if cells else []
    vols = [round(Cell.Volume(c), 4) for c in cells]
    names = [Dictionary.ValueAtKey(Topology.Dictionary(c), "name") for c in cells]
    g = TGraph.ByTopology(cc, direct=True, silent=True) if cells else None
    print(f"{label:34s} {Topology.TypeAsString(cc):12s} cells {len(cells)} faces {len(Topology.Faces(cc) or [])} "
          f"shared {len(shared)} {[round(Face.Area(f), 4) for f in shared]} vols {vols} names {names} "
          f"graph {(TGraph.Order(g), TGraph.Size(g)) if g else None}")


report("exact contact", 4)
report("gap 0.05 mm", 4 + 5e-5)
for tol in (0.0001, 0.001, 0.01):
    report(f"gap 0.5 mm, tolerance {tol}", 4.0005, tolerance=tol)
report("gap 5 mm", 4.005)
report("disjoint 6 m", 10)
report("overlap 0.05 mm", 4 - 5e-5)
report("overlap 50 mm", 3.95)
report("exact, transferDictionaries=False", 4, transferDictionaries=False)
