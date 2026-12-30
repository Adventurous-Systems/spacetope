# topologicpy notes — verified behaviour for spacetope

Environment: topologicpy **0.9.57**, topologic_core **8.0.0**, Python 3.11.9, macOS 14 arm64. Verified 2026-09-13.
Legend: `[RUN]` executed locally · `[SRC]` read from installed source · `[DOC]` docs/PyPI · `[?]` uncertain.
Companion findings from earlier work: dictionary loss on JSON round-trip, TGraph bugs.

## 1. Install

- `pip install topologicpy==0.9.57 topologic_core==8.0.0`. Requires-Python `>=3.8,<3.15`. Deps: numpy, scipy, pandas, shapely, plotly, lark, webcolors. `[SRC]`
- topologic_core wheels: Windows x86-64, Linux x86-64 manylinux2014, **macOS arm64 only** (no x86_64, no sdist). `[DOC]`
- Latest on PyPI: topologicpy 0.9.68 (2026-09-07), topologic_core 8.0.4. 0.9.68 is pure-Python, signature-identical for everything we use except added `silent` kwargs; `CellComplex.ByCells` source byte-identical. 0.9.68 adds `Core.py` backend switch `TOPOLOGICPY_CORE_BACKEND=pythonocc|topologic_core|auto` and drops the hard `topologic_core` requirement (install it yourself). Licence: 0.9.57 metadata AGPL-3.0; 0.9.68 README says LGPL. `[SRC][DOC]`

## 2. Boxes and transforms `[SRC][RUN]`

```python
Cell.Box(origin=None, width=1, length=1, height=1, uSides=1, vSides=1, wSides=1,
         direction=[0,0,1], placement='center', tolerance=0.0001)
Cell.Prism(...)                # same, plus mantissa=6
```
- `placement`: `center` | `bottom` | `lowerleft` (min corner). width=X, length=Y, height=Z. `lowerleft` box(4,4,3) at origin → centroid (2,2,1.5).
- Keep `uSides=vSides=wSides=1` (subdivision uses `Topology.Slice`, slow).
- `Topology.Translate(t, x, y, z, transferDictionaries=True)`, `Rotate(t, origin, axis=[0,0,1], angle_deg, ...)`, `Place(t, originA, originB)`, `Scale(...)` — all return **new objects**, keep dictionaries by default.
- `Topology.BoundingBox(t)` → a Cell whose dictionary has `xmin..zmax, width, length, height`.
- `Cell.ByWires([bottomRect, topRect], triangulate=False)` lofts (sloped stair volume possible, but sloped faces won't share with neighbours — prefer boxes).

## 3. CellComplex — the tolerance truth `[RUN]`

```python
CellComplex.ByCells(cells, transferDictionaries=False, tolerance=0.0001, silent=False)
CellComplex.ByFaces(faces, transferDictionaries=False, tolerance=0.0001, silent=False)
CellComplex.Decompose(cc, tiltAngle=10.0) -> dict
CellComplex.NonManifoldFaces(cc) / InternalFaces / ExternalFaces / ExternalBoundary(cc) -> Shell
Topology.SelfMerge(t, transferDictionaries=False, tolerance=0.0001)
Topology.Merge/Union/Slice/Impose/Imprint/Difference/Intersect(a, b, tranDict=False, tolerance=0.0001)
```
`ByCells` flattens all faces → `ByFaces` (groups faces by quantised plane, **shapely** subtracts overlapping coplanar polygons so duplicates collapse and partial overlaps split) → core build. Returns a **Cell** if 1 cell results, **None** if 0 (docstring says Cluster; it is None). `[SRC][RUN]`

Two 4×4×3 boxes, box B moved along x:

| Situation | Result |
|---|---|
| exact touch (x=4) | CellComplex, 2 cells, 11 faces, 1 shared face (area 12); graph 2v/1e |
| gap 1e-6, 5e-5 | still merges (below tolerance 1e-4) |
| gap 5e-4, 0.05, 0.5 | **`None` at every tolerance 1e-4…1.0** — tolerance is not a healing distance |
| overlap 0.05 | **3 cells** (47.4, 0.6, 47.4): a sliver phantom room; merged dictionary on the sliver |
| 3×2 box abutting an 8×4 wall | big wall face **auto-split** (12+6+3+3); shared 6 m² face; graph edge created — no Slice/Imprint needed |
| B stacked at z=3 | merges with 1 shared horizontal face |
| disjoint | `Merge` → Cluster; `Graph.ByTopology(cluster)` gives disconnected vertices (fine) |

Consequences: solver emits exact coordinates on an integer mm grid; never rely on tolerance; check cell count after every build.

`Topology.Union` fuses touching cells into one (internal wall removed) — never for rooms. `SelfMerge(Cluster.ByTopologies(cells), transferDictionaries=True)` also yields a CellComplex and kept cell dictionaries in-process.

`Decompose` keys: `cells, externalVerticalFaces, internalVerticalFaces, topHorizontalFaces, bottomHorizontalFaces, internalHorizontalFaces, externalInclinedFaces, internalInclinedFaces`, matching `*Apertures`, plus aggregates. Assumes +Z up.

## 4. Graph `[SRC][RUN]`

```python
Graph.ByTopology(topology, direct=True, directApertures=False, viaSharedTopologies=False,
    viaSharedApertures=False, toExteriorTopologies=False, toExteriorApertures=False,
    toContents=False, toOutposts=False, useInternalVertex=False, storeBREP=False,
    ontology=True, mantissa=6, tolerance=0.0001, silent=False)
```
On 3 rooms + corridor, 3 doors, 1 window:
- `direct=True`: vertex per cell, edge per shared face (4v/5e). Edge dict `relationship='Direct'`.
- `direct=False, directApertures=True`: edges only where the shared face carries an aperture (4v/3e).
- `viaSharedTopologies=True`: **adds a vertex per shared face = our wall nodes** (9v/10e). This is the realised wall-node graph.
- `viaSharedApertures=True`: vertex per door (7v/6e). `toExteriorTopologies=True`: vertex per exterior face (20v/21e). Flags are additive.
- Vertex dicts copy the cell dictionary + `category`, `index`, `ontology_*` (set `ontology=False` to skip).
- `Graph.AddEdge(graph, edge, transferVertexDictionaries, transferEdgeDictionaries)` **mutates** the graph. No `AddEdges`. `Graph.Connect(graph, vsA, vsB)`.
- `Graph.NetworkXGraph(graph)` → nx.Graph with node attrs incl. `x,y,z,pos`; `Graph.ByNetworkXGraph(...)`. `AdjacencyMatrix`, `AdjacencyList`, `AdjacentVertices`, `VertexDegree`.
- `Graph.ShortestPath(graph, vA, vB, edgeKey='Length', ..., useAStar=False, returnVertices=False)` pure-Python; `IsConnected`, `ConnectedComponents`, `Betweenness/ClosenessCentrality`, `Depth`, `Integration/Choice`.
- `Graph.NavigationGraph(face, ...)` / `VisibilityGraph(face, ...)` are 2D on a Face; NavigationGraph spawns processes.
- JSON: `Graph.JSONString/JSONData/ExportToJSON/ByJSONPath`. Format `{"properties":{}, "vertices":{label:{x,y,z,index,...}}, "edges":{label:{source,target,...}}}` — dicts keyed by label. Round-trips names and edges. Also `ExportToCSV` (DGL), `ExportToGEXF`, `BOTGraph`, `ExportToJSONLD`.
- Display: `Graph.Show(...)`, `Graph.PyvisGraph(graph, path)`.

## 5. Dictionaries `[SRC][RUN]`

```python
Dictionary.ByKeysValues(keys, values); ByPythonDictionary(d); PythonDictionary(d); ValueAtKey(d, key, default)
Topology.SetDictionary(t, dict_or_Dictionary)  # returns same object
Topology.Dictionary(t)
Topology.TransferDictionariesBySelectors(t, selectors, tranVertices=False, tranEdges=False,
                                         tranFaces=False, tranCells=False, tolerance=0.0001, numWorkers=None)
```
- Value types round-trip: int, float, str, list, nested dict, None. **bool → int**.
- `ByCells(transferDictionaries=False)` drops all cell dictionaries. `True` re-attaches by point-in-cell lookup (~4× slower; face dictionaries still lost).
- `Merge(tranDict=True)` and `TransferDictionariesBySelectors(numWorkers=None)` spawn **2×CPU processes** — on macOS this crashes without `if __name__ == "__main__"`. **Always `numWorkers=1`.**
- Canonical pattern (Building_Tower notebook): `sel = Topology.InternalVertex(cell); Topology.SetDictionary(sel, d)` for each cell; after the build, `TransferDictionariesBySelectors(cc, sels, tranCells=True, numWorkers=1)`. Verified.

## 6. Apertures (doors/windows) `[RUN]`

- Door = a `Face.Rectangle(origin, width=0.9, length=2.1, direction=<wall normal>)` lying on the wall plane, with a dictionary; `Topology.AddApertures(cc, [door], exclusive=False, subTopologyType="face", tolerance=0.001)` (mutates + returns). Host found by BVH clash + `Vertex.IsInternal`.
- Query: `Topology.Apertures(cc, subTopologyType="face")` (returns the aperture Faces). `Decompose` buckets them.
- Graph flags `directApertures / viaSharedApertures / toExteriorApertures` use them; edge/vertex dicts inherit the aperture dict.

## 7. Serialisation and viewing `[RUN]`

- **Topologic JSON** (`Topology.JSONString/ExportToJSON/ByJSONString/ByJSONPath`): a list of every sub-topology with uuid refs. **Round-trip loses cell/face dictionaries and duplicates apertures** (0.9.57 and 0.9.68). Do not use as the persistence format for tagged buildings.
- **BREP** (`Topology.BREPString(t)`, `ByBREPString(s)`, `ExportToBREP`): geometry only, exact round-trip, ~3.8 KB per box. **Persist BREP + a selector sidecar** `[{"name":..., "xyz":[...], "dict":{...}}]` and re-apply with `TransferDictionariesBySelectors`.
- `[RUN 2026-09-14]` `Topology.MeshData(cc, mode=1)` on a 9-cell complex returns 44 vertices but face indices up to 145: unusable. `mode=0` is consistent (shared vertex table, faces listed per cell so a shared wall appears twice, `cells` = face-index lists in `Topology.Cells` order); On a 12-cell two-level complex with two shafts, `mode=0` returned only 10 `cells` lists. `spacetope/io/mesh.py` therefore uses `Topology.Geometry` per cell of `Topology.Cells` and merges vertices (mm keys) and faces (vertex-set keys) itself; that gives 48 faces on the 9-cell complex, equal to `Topology.Faces`.
- **Mesh for the web**: `Topology.Geometry(t, triangulate=True, mode=0)` → `{vertices, edges, faces, *_dicts}`; `Topology.MeshData(t, mode=1)` adds `cells` (face-index lists per cell) — use per cell to build one GLB node per cell (trimesh). No GLB/glTF/STL exporter in the library; `ExportToOBJ` exists but makes an HTTP call to PyPI for a version header (offline stall).
- **IFC**: import only (`Topology.ByIFCFile/ByIFCPath`, `IFC.TopologiesByPath`); export via ifcopenshell yourself.
- **Plotly**: `Plotly.DataByTopology(t, faceColorKey=..., faceLabelKey=...)` + `Plotly.DataByGraph(g, vertexLabelKey=...)` → `Plotly.FigureByData(data)` → `fig.write_html(path, include_plotlyjs='cdn')` (12 KB). `Topology.Show(..., renderer='browser')` outside Jupyter.

## 8. Analysis helpers `[SRC][RUN]`

`Cell.Volume`, `Face.Area`, `Face.Normal`, `Face.IsCoplanar`, `Face.PlaneEquation`, `Topology.Centroid`, `Topology.InternalVertex`, `Vertex.IsInternal(v, t, identify=True)` (returns containing Cell), `Vertex.EnclosingCells`, `Topology.SharedTopologies(a, b)` → `{vertices, edges, wires, faces}`, `Topology.SharedFaces(a, b)`, `Topology.AdjacentTopologies(cell, cc, topologyType='cell')`, `Topology.SuperTopologies(face, cc, 'cell')` (the 1–2 cells bounding a face), `Vertex.Distance(v, t)`, `Topology.Filter(topologies, key=, value=)`, `Topology.SpatialRelationship(a, b)`. No `Topology.IsInside`, no `Topology.Boolean` (private `_Boolean`).

## 9. Corridors and stairs `[RUN]`

- L/U corridor: `Wire.ByVertices(pts, close=True)` → `Face.ByWire` → `Cell.ByThickenedFace(face, thickness=h, bothSides=False)` (extrudes +normal; `reverse=True` flips). Verified volume 96 for a 6-vertex L × 3 m. `Wire.ByOffset(wire, offset)` shrinks a CCW rectangle inward for positive offset.
- Stairs/elevators: box cells stacked with identical footprints so `ceiling ↔ floor` faces coincide; an elevator may be a single tall cell (lateral faces auto-split against each level's corridor). Vertical link semantics live in the graph (`Graph.AddEdge` with `{"kind": "stair"}` dictionary) or emerge from the shared horizontal face.

## 10. Performance and process model `[RUN]` (M-series arm64)

| Cells | `ByCells` | `ByCells(transferDictionaries=True)` | `Graph.ByTopology` |
|---|---|---|---|
| 25 | 0.8 s | – | 0.1 s |
| 98 (2 levels) | 0.9 s | 4.1 s | 0.5 s |
| 196 | 2.5 s | 10.6 s | 0.9 s |

- `JSONString` 0.4–0.8 s; `Geometry` ≤ 0.13 s; `ShortestPath` < 0.1 s.
- **Not picklable** (`pickle`, `deepcopy` raise). `Topology.Copy(t)` for in-process copies. Multiprocess search must pass specs/BREP strings and rebuild per worker.
- **Threads give no speed-up** (GIL held by the pybind core); thread safety of shared objects untested `[?]` — one topology per thread.
- The library prints warnings to stdout; `silent=True` is not threaded through every inner call.
- `Topology.Show`, `Graph.Show`, OBJ export call PyPI for a version check; nothing at import time.

## 11. Reference examples

- `notebooks/Building_Tower.ipynb` (upstream): prisms + core cut via `Topology.Difference`, `CellComplex.ByCells`, selectors, `Graph.ByTopology`, `Graph.ExportToCSV`.
- Upstream `tests/test_CellComplex.py`, `test_Graph.py`, `test_Aperture.py`, `test_Dictionary.py`, `test_Topology_BREPString.py`.
- Experiment scripts (`docs/experiments/`): `exp.py … exp5.py` — port the two-box cases into `tests/test_topologic_smoke.py` in M0.

## 12. Intermittent kernel failures in long-lived processes `[RUN]`

Seen repeatedly on 2026-09-13 during runs that build hundreds of complexes in one process (gate suites,
the M6 comparison): topologicpy prints, with no exception,

```
Topology.Translate - Error: The core translate operation failed. Returning the original input.
Topology.Scale - Error: Core scale operation failed. Returning None.
Topology.Translate - Error: The input topology parameter is not a valid topology. Returning None.
Topology.SetDictionary - Error: the input topology parameter is not a valid topology ... Returning None.
```

`Cell.Box(placement="lowerleft")` translates internally, so when the core translate fails the box is
silently **left at the origin**, and when a later step gets `None` the cell is `None`. Consequences seen:
a `TypeError` deep in a gate run, and one option that failed verification once and never again (a
misplaced cell overlaps its neighbours, so the cell-count and volume checks reject it). Never reproduced
in a fresh process; cause in the kernel unknown (resource exhaustion suspected).

Mitigation in spacetope: `realise.make_cell` checks each built cell's centroid against the intended box,
retries twice, and raises `RealiseError("kernel failed to build cell ...")`, so the failure is named and
`verify` reports `built: False` instead of the process crashing. Multiprocess search with plain specs per
worker (already the rule) also bounds how much one process asks of the kernel.

**Two more faces of the same fault (2026-11-03 `[RUN]`, on 0.9.71 with `topologic_core`; not seen on PythonOCC, not
searched for there either).** After about 500 realisations in one process, `Dictionary.ValueAtKey` gave a **list** for a
cell's name instead of the string, once. In another long process one door came back from a TPY round trip under the name
of the next door, once, with the count right. Neither came back in a fresh process. `make_cell` proves that a cell is
where it was asked for; nothing proves it for an aperture. `bench/validate.py` therefore gives a worker 8 placements at
most, and tries a crashed case once more before it records it.

## 13. Unused graph machinery and the 0.9.71 differential (2026-09-20)

Full note: `docs/2026-09-20_TOPOLOGICPY_OPPORTUNITIES.md`. Facts, all `[RUN]` unless marked:

- `[RUN 0.9.57]` `TGraph.ByTopology(cc, direct=True, viaSharedTopologies=True)` gives the same order and size as `Graph.ByTopology` (38, 78 on a 12-cell complex) in 0.037 s vs 0.190 s.
- `[RUN 0.9.57]` `TGraph.AccessGraph(cc, viaSharedApertures=True)` returns spaces + doors as vertices (24, 24 for 12 spaces and 12 doors): a kernel-derived door graph.
- `[RUN 0.9.57]` `TGraph.Match(pattern, target, vertexKeys=[...])` finds labelled subgraph matches (12 wish triangles in 1 ms). `TGraph.ExportToCSV` writes a PyG-ready folder (`nodes.csv, edges.csv, graphs.csv, meta.yaml`).
- `[RUN 0.9.57 and 0.9.71]` `TGraph.Integration` fails: `ClosenessCentrality() got an unexpected keyword argument 'mode'`. `BetweennessCentrality`, `CutVertices`, `Bridges` work.
- `[RUN 0.9.57]` `TGraph.IsIsomorphic(a, b, wlKey="kind")` ignores differing vertex labels (True for two 3-paths with different middle labels); structure-only it is correct. Use networkx for labelled isomorphism.
- `[RUN 0.9.57]` `Face.Skeleton` on an L-shaped face: 12 edges, 1.1 s. `ShapeGrammar` operations: Replace, Transform, Union, Difference, Symmetric Difference, Intersect, Merge, Slice, Impose, Imprint, Divide; rules are topology → topology, not graph rewriting. `GA` needs `pygad` (absent).
- `[RUN 0.9.71]` `Topology.ExportToTPY` / `ByTPYPath` round-trip cell dictionaries and face apertures with their dictionaries (2.9 KB, 29 ms / 3 ms). `Topology.JSONString` round trip still loses cell dictionaries.
- `[RUN 0.9.71]` `Cell.Inflate(cell, faces)` moved 4 of 6 faces to the limiting faces (12 → 90 m³). `Topology.Touches/Overlaps/Disjoint` correct on two boxes. New `TGraph.DisjointPaths`, `MinimumCut`, `VertexConnectivity`, `BiconnectedComponents` work on a door-graph-shaped TGraph (2 disjoint paths between corridors; cut = stair + lift).
- `[SRC]` 0.9.71 metadata: LGPL-3.0-or-later; deps numpy, scipy, pandas, shapely, plotly, lark, webcolors, nbformat, requests, packaging. `Graph` API identical to 0.9.57 (188 methods).

## 14. Behaviour changes on the pin bump 0.9.57 → 0.9.71 (2026-09-20, all `[RUN]`)

Found by `tests/test_topologic_smoke.py` on the first run after the bump; probed with two 4 × 4 × 3 m boxes.

| Case | 0.9.57 | 0.9.71 |
|---|---|---|
| exact contact | CellComplex, 2 cells, 11 faces, 1 shared | same |
| gap 0.05 mm (below `tolerance`) | merged: 2 cells | **empty CellComplex** (0 cells, 0 faces) |
| gap 0.5 mm (above `tolerance`) | `None` | **empty CellComplex**, not `None` |
| disjoint (6 m apart) | `None` | **empty CellComplex**, not `None` |
| overlap 50 mm | 3 cells, one a 0.6 m³ sliver | same |
| `ByCells` default dictionaries | dropped (names `None`) | **kept** (`transferDictionaries=False` still returns names) |

Consequences. A failed merge is now an object, so "`ByCells` is not `None`" is no longer a test of anything:
`realise` treats a complex without cells as a failed build on every version. Sub-tolerance gaps no longer heal,
which only tightens rule 1 (exact integer-mm coordinates). Selectors are still applied after `ByCells`; with 0.9.71
they are redundant for cells but harmless, and they remain the path for older pins. Licence: LGPL-3.0-or-later.

**On the PythonOCC backend (topologicpy 0.9.71, `pythonocc-core` 7.9.3, OCC 7.9; 2026-10-25, all `[RUN]`).**
A failed merge looks different again, so the test for it changed (see "Consequences" below).

| Case | topologic_core 8.0.0 | PythonOCC |
|---|---|---|
| exact contact, 2 boxes | 2 cells, 1 shared face | same |
| gap 0.05 mm | empty CellComplex | **2 cells, 1 shared face** (heals, as 0.9.57 did) |
| gap 0.5 mm | empty CellComplex | **2 cells, 0 shared faces** |
| gap 0.5 mm, `tolerance` 1 or 10 mm | empty CellComplex | **healed: 2 cells, 1 shared face, one cell 0.004 m³ larger** |
| disjoint (6 m apart) | empty CellComplex | **2 cells, 0 shared faces** |
| 3 boxes, 0.5 mm gap between the 2nd and 3rd | empty CellComplex | **3 cells, 1 shared face** |
| overlap 50 mm | 3 cells, one a 0.6 m³ sliver | same |
| BREP written on topologic_core, read on PythonOCC | — | every cell, names restored by selectors |

Consequences. "No cells" no longer catches a failed merge, because on PythonOCC the cells come back unjoined. The
test on every backend is now: **the built cells form one group joined through shared faces.** On topologic_core
that is exactly what an empty complex meant: every partial gap measured gives 0 cells. `realise` raises on it, and
`built_nothing` in the smoke tests uses the same definition. Also on PythonOCC: `CellComplex.ExternalFaces` prints
`Topology.Shells - Warning` lines to stdout, so the CLI keeps library output on stderr. Building is about 2×
slower in kernel-heavy gates.

## 15. Behaviour changes on the move 0.9.71 → 0.9.97, `topologic_core` → PythonOCC (2026-12-28, PLAN0, all `[RUN]`)

Environment: conda-forge Python 3.11.18, `pythonocc-core` 8.0.1.2, then pip `topologicpy==0.9.97`. `Core.Backend()` is
`PythonOCCBackend`. 0.9.97 has no other backend: without `pythonocc-core` nothing imports a kernel, and
`topologic_core` is not used even when installed. Probe: `docs/experiments/2026-12-28_two_box_pythonocc.py`, two
4 × 4 × 3 m boxes.

| Case | 0.9.71 / `topologic_core` | 0.9.97 / PythonOCC |
|---|---|---|
| exact contact | CellComplex, 2 cells, 11 faces, 1 shared (12 m²) | same |
| gap 0.05 mm (below `tolerance`) | empty CellComplex | **merged: 2 cells, 1 shared face; one cell is 48.0006 m³** |
| gap 0.5 mm, `tolerance=1e-4` (default) | empty CellComplex | **`None`** |
| gap 0.5 mm, `tolerance=1e-3` or `1e-2` | empty CellComplex | **merged: 2 cells; one cell is 48.006 m³** |
| gap 5 mm, disjoint (6 m apart) | empty CellComplex | **`None`** |
| overlap 0.05 mm | not probed | merged: 2 cells; one cell is 47.9994 m³ |
| overlap 50 mm | 3 cells, one a 0.6 m³ sliver | same (3 cells, 16 faces, 2 shared) |
| `ByCells` default dictionaries | kept | **dropped** (names `None`), with or without `transferDictionaries=False` |
| selectors after `ByCells` | work | work |
| BREP round trip | 2 cells, 1 shared face | same |

Consequences.

- **`tolerance` is a healing distance again, and it moves geometry.** Up to 0.9.71 no tolerance closed a 0.5 mm gap.
  Now any gap or overlap up to the tolerance is closed by moving a face, and the cell's volume changes with it. Rule 1
  is unchanged in what it asks (exact integer-millimetre coordinates) but its reason is sharper: a tolerance above the
  default would let the kernel hide a solver error, and the default itself is too wide for non-box cells (below). The
  smallest gap the integer grid can produce is 1 mm, ten times the default tolerance, so it still builds nothing.
- **spacetope now merges at `tolerance=1e-6`** (`realise.MERGE_TOLERANCE`, used by `realise.py` and `cells.py`). Found
  by the M26 gate, the only gate the kernel broke. On the `club` field fixture (25 prisms, integer-millimetre plan
  polygons) at the default 1e-4: the power tessellation built nothing (its 14 ground-level prisms return `None`
  together, although every touching pair merges alone); the grid tessellation built 25 cells with volumes off by
  up to 131 400 mm³, and Voronoi by 185 200 mm³, with the total unchanged: wall kinks under 0.1 mm had been
  straightened, moving volume from one cell to its neighbour. At 1e-6: power 25 cells, worst error 400 mm³; M26
  24 of 24. At 1e-7 the power case loses a cell and Voronoi builds nothing, so one micron is the working value, not
  "as small as possible". Two boxes at 1e-6: exact contact merges; a 0.05 mm gap gives `None`; a 0.05 mm overlap
  gives a 0.0006 m³ sliver cell. That is the strict behaviour rule 1 assumes. Probes:
  `docs/experiments/2026-12-28_plan0_tolerance.py`.
- **A failed merge is `None` again**, as on 0.9.57. `realise` already treats both `None` and a complex without cells as
  a failed build. The unjoined cells that 0.9.71 returned on PythonOCC (§14) are not seen on 0.9.97: three boxes with
  a 0.5 mm, 1 mm or 12 m gap before the third give `None` at 1e-4 and at 1e-6 (2026-12-29). `realise` keeps the test
  that the cells form one connected group, as a guard.
- **Volumes are the check for healing.** `verify`'s `no_slivers` compares each cell's volume with its box to 1000 mm³;
  a healed 0.05 mm gap on a 12 m² face is 600 000 mm³, so it is caught.
- **Dictionaries are dropped by `ByCells` again.** Selectors are no longer redundant: they are the only path.
- **`topologicpy.Graph` is removed** (`Graph_deprecated.py` remains). `verify.py` and `io/graph.py` now read the
  realised graph through `spacetope/tgraph.py` only; their `Graph` fallbacks are deleted.
- **TGraph needs no kernel.** Importing `topologicpy.TGraph` and building with `AddVertex` / `AddEdge` loads neither
  PythonOCC nor networkx (also true on 0.9.71). On 0.9.71 `TGraph.ByVerticesEdges` given plain dictionaries as
  vertices did load the kernel.
- **`TGraph.IsIsomorphic(a, b, vertexIDKey="kind", edgeWeightKey="side")`** agrees with networkx's labelled
  `is_isomorphic` on 10,128 directed side-graph tests from four fixtures, on 0.9.71 and 0.9.97. It is an exact
  backtracking search `[SRC]`. Time inside the calls: 0.9.71 2.81 s against networkx 1.49 s; 0.9.97 1.34 s against
  1.27 s. This supersedes the 0.9.57 note in §13 that labelled isomorphism needs networkx (that note used `wlKey`).
- **Eight TGraph algorithms agree with networkx** on 60 random graphs of 4 to 14 nodes, on both versions: connected
  components, connectedness, cut vertices, bridges, betweenness (`nxCompatible=True`, normalised), topological
  distance, vertex connectivity between two non-adjacent nodes, diameter. Scripts: `docs/experiments/2026-12-28_tgraph_*.py`.
- Licence: topologicpy 0.9.97 LGPL; `pythonocc-core` LGPL-3.0; OCCT LGPL-2.1 with exception. No AGPL component
  remains in the environment `[SRC]` for topologicpy's metadata, `[?]` for the conda packages (read their licence
  files before a release).

## 16. TGraph as the ordinary graph library (2026-12-29, topologicpy 0.9.97, all `[RUN]` unless marked)

`spacetope/tgraph.py` holds the adapter, `NamedGraph`: names in, names out. `tests/gates/test_graph.py` compares it with
networkx on the graphs of every brief and on 100 random graphs; rerun it at every pin bump.

- `TopologicalDistance(g, a, b, mode="all")` is `None` when b cannot be reached, 0 from a vertex to itself, and also
  `None` for an index that does not exist.
- `ShortestPathsFromSource(g, a, mode="all", edgeKey="hop", snapEndpoints=False)` is a dict `{index: [a, ..., index]}`
  over all vertices, `None` where unreachable; `returnCost=True` gives `([...], cost)`. The default `edgeKey` is
  `"Length"`, a geometric length. For the mean depth of one vertex `MeanDepth(g, sources=[a], mode="all")` is
  shorter: a dict, -1.0 for an isolated vertex.
- `DepthFirstSearch` visits neighbours in **index order**, not in the order the edges were added. Same order as networkx
  on 75 of 300 random graphs with shuffled edges, and on 300 of 300 against networkx with sorted neighbours. Code whose
  result depends on networkx's order (the beam's `pair_adjacent`) must number its vertices to suit.
- `VertexConnectivity(g, a, b)` counts a direct edge as one way: for all 4,488 adjacent pairs tried it equals 1 + the
  connectivity with that edge removed. Unreachable pairs give 0.
- `Diameter` is `None` on a graph that is not connected.
- `BetweennessCentrality` **rounds to six places by default** (`mantissa=6`), which can tie vertices that differ.
  Pass `mantissa=None`; the values then equal networkx's to 1e-9 with `normalize=True, nxCompatible=True`.
- `AddEdge` on a pair already joined returns `None` and leaves the edge as it was; networkx updates its attributes.
- `AddVertex` and `AddEdge` write their own keys into the dictionary: `index`, `active`, and for edges `src`, `dst`,
  `directed`. An attribute of the same name is lost.
- Nothing above loads a geometry kernel; `Diameter` and `MeanDepth` load scipy.

Time, best of 5 interleaved rounds, 32 beam placements per brief (`docs/experiments/2026-12-29_tgraph_timing.py`), in ms:

| | office_30, networkx / TGraph | clinic | house_ground | small_hospital |
|---|---|---|---|---|
| topology classes, as they were / one-for-one on TGraph (turned copies kept) | 687 / 332 | 66 / 92 | 18 / 36 | 407 / 1545 |
| topology classes as shipped: same code on networkx / TGraph | 80 / 110 | 14 / 22 | 6.6 / 10.7 | 191 / 233 |
| `AssemblyGraph` construction | 10.1 / 24.8 | 3.6 / 8.9 | 2.2 / 5.1 | 16.6 / 99 |
| `signature()` | 3.4 / 4.5 | 1.05 / 1.29 | 0.63 / 0.76 | 8.2 / 10.2 |
| `assembly_from_placement` | 62 / 79 | 11 / 16 | 5.3 / 8.5 | 186 / 248 |

The first row leaves out the contact tests; the shipped rows include them. `IsIsomorphic` colours the vertices before it searches, so it is quick where networkx searches long
(office_30, many identical rooms) and slow where networkx refuses at once (small_hospital, many different classes).
`topology_classes` therefore counts walls by label first and runs the exact search only where the counts agree.
Building a TGraph costs about twice networkx even without the adapter, so `AssemblyGraph` stays on networkx.
