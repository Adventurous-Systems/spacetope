"""Contract with topologicpy: the two-box facts in docs/TOPOLOGICPY_NOTES.md §3.
If any of these change after a version bump, update the notes, then the rules, never just the assertion."""
import pytest

pytestmark = [pytest.mark.gate_m0, pytest.mark.slow]

from topologicpy.Vertex import Vertex
from topologicpy.Cell import Cell
from topologicpy.CellComplex import CellComplex
from topologicpy.Cluster import Cluster
from topologicpy.Topology import Topology
from topologicpy.Dictionary import Dictionary
from topologicpy.TGraph import TGraph
from topologicpy.Face import Face


def box(x, y, z, w, l, h, name="c"):
    c = Cell.Box(origin=Vertex.ByCoordinates(x, y, z), width=w, length=l, height=h, placement="lowerleft")
    Topology.SetDictionary(c, Dictionary.ByKeysValues(["name"], [name]))
    return c


def build(cells, **kw):
    return CellComplex.ByCells(cells, silent=True, **kw)


def test_exact_touch_shares_one_face():
    cc = build([box(0, 0, 0, 4, 4, 3, "A"), box(4, 0, 0, 4, 4, 3, "B")])
    assert cc is not None and len(Topology.Cells(cc)) == 2
    assert len(Topology.Faces(cc)) == 11
    shared = CellComplex.NonManifoldFaces(cc)
    assert len(shared) == 1 and abs(Face.Area(shared[0]) - 12.0) < 1e-6
    g = TGraph.ByTopology(cc, direct=True, silent=True)
    assert TGraph.Order(g) == 2 and TGraph.Size(g) == 1


def built_nothing(cc) -> bool:
    """A failed merge: None on 0.9.57 and 0.9.97, an empty CellComplex on 0.9.71 with topologic_core, and on
    0.9.71 with PythonOCC every cell with no shared face across the gap (notes §14, §15). One test covers all three: the cells are not one group joined
    through shared faces. realise() raises on the same condition."""
    import networkx as nx
    cells = (Topology.Cells(cc) or []) if cc is not None else []
    if not cells:
        return True
    key = lambda c: tuple(round(v, 6) for v in Vertex.Coordinates(Topology.Centroid(c)))
    g = nx.Graph()
    g.add_nodes_from(key(c) for c in cells)
    for f in CellComplex.InternalFaces(cc) or []:
        pair = Topology.SuperTopologies(f, cc, topologyType="cell") or []
        if len(pair) == 2:
            g.add_edge(key(pair[0]), key(pair[1]))
    return not nx.is_connected(g)


def test_gap_below_tolerance_never_makes_a_sliver():
    # 0.9.57 healed a 0.05 mm gap into 2 cells; 0.9.71 built nothing; 0.9.97 heals it again by moving a face
    # (one cell comes out 48.0006 m3). Either way: two cells or none, never three.
    cc = build([box(0, 0, 0, 4, 4, 3), box(4 + 5e-5, 0, 0, 4, 4, 3)])
    assert built_nothing(cc) or len(Topology.Cells(cc)) == 2


def test_gap_above_tolerance_builds_nothing_at_the_default_tolerance():
    # 0.5 mm gap at the default tolerance (1e-4): nothing is built.
    assert built_nothing(build([box(0, 0, 0, 4, 4, 3), box(4.0005, 0, 0, 4, 4, 3)], tolerance=0.0001))


def test_a_wider_tolerance_heals_a_gap_by_changing_a_volume():
    # 0.9.97 / PythonOCC (notes §15): tolerance is now a healing distance. A 0.5 mm gap closes at 1e-3 and above,
    # and the price is geometry that is no longer what the solver asked for: one cell grows by 0.006 m3. Up to
    # 0.9.71 nothing was built at any tolerance. Hence: never pass a tolerance above the default, and compare volumes.
    for tol in (0.001, 0.01):
        cc = build([box(0, 0, 0, 4, 4, 3), box(4.0005, 0, 0, 4, 4, 3)], tolerance=tol)
        if built_nothing(cc):
            continue   # the older behaviour
        vols = sorted(Cell.Volume(c) for c in Topology.Cells(cc))
        assert len(vols) == 2 and abs(vols[1] - 48.0) > 1e-3


def test_gap_between_two_of_three_cells_is_a_failed_merge():
    # 0.9.97 returns None (measured 2026-12-29); 0.9.71 with PythonOCC kept all three cells and one shared face
    assert not built_nothing(build([box(0, 0, 0, 4, 4, 3), box(4, 0, 0, 4, 4, 3), box(8, 0, 0, 4, 4, 3)]))
    assert built_nothing(build([box(0, 0, 0, 4, 4, 3), box(4, 0, 0, 4, 4, 3), box(8.0005, 0, 0, 4, 4, 3)]))


def test_overlap_creates_sliver_cell():
    cc = build([box(0, 0, 0, 4, 4, 3), box(3.95, 0, 0, 4, 4, 3)])
    assert cc is not None and len(Topology.Cells(cc)) == 3


def test_partial_abut_splits_big_face():
    big = box(0, 0, 0, 8, 4, 3, "big")
    small = box(8, 1, 0, 3, 2, 3, "small")  # -x face spans y 1..3, z 0..3 -> 6 m2
    cc = build([big, small])
    assert cc is not None and len(Topology.Cells(cc)) == 2
    shared = CellComplex.NonManifoldFaces(cc)
    assert len(shared) == 1 and abs(Face.Area(shared[0]) - 6.0) < 1e-6
    # big's +x face (12 m2) is split into shared 6 + remainder pieces
    assert len(Topology.Faces(cc)) > 11


def test_stacked_shares_horizontal_face():
    cc = build([box(0, 0, 0, 4, 4, 3), box(0, 0, 3, 4, 4, 3)])
    assert cc is not None and len(Topology.Cells(cc)) == 2
    shared = CellComplex.NonManifoldFaces(cc)
    assert len(shared) == 1 and abs(Face.Area(shared[0]) - 16.0) < 1e-6


def test_disjoint_cells_form_cluster_with_disconnected_graph():
    a, b = box(0, 0, 0, 4, 4, 3), box(10, 0, 0, 4, 4, 3)
    assert built_nothing(build([a, b]))
    cl = Cluster.ByTopologies([a, b])
    assert len(Topology.Cells(cl)) == 2
    g = TGraph.ByTopology(cl, direct=True, silent=True)
    assert TGraph.Order(g) == 2 and TGraph.Size(g) == 0


def test_dictionaries_are_recovered_by_selectors_whatever_the_default():
    cells = [box(0, 0, 0, 4, 4, 3, "A"), box(4, 0, 0, 4, 4, 3, "B")]
    cc = build(cells)
    names = [Dictionary.ValueAtKey(Topology.Dictionary(c), "name") for c in Topology.Cells(cc)]
    assert names in ([None, None], ["A", "B"], ["B", "A"])   # dropped on 0.9.57, kept on 0.9.71; selectors work on both
    selectors = []
    for c in cells:
        v = Topology.InternalVertex(c)
        Topology.SetDictionary(v, Topology.Dictionary(c))
        selectors.append(v)
    cc = Topology.TransferDictionariesBySelectors(cc, selectors, tranCells=True, numWorkers=1)
    names = sorted(Dictionary.ValueAtKey(Topology.Dictionary(c), "name") for c in Topology.Cells(cc))
    assert names == ["A", "B"]


def test_brep_roundtrip_keeps_cells():
    cc = build([box(0, 0, 0, 4, 4, 3), box(4, 0, 0, 4, 4, 3)])
    s = Topology.BREPString(cc)
    back = Topology.ByBREPString(s)
    assert len(Topology.Cells(back)) == 2 and len(CellComplex.NonManifoldFaces(back)) == 1
