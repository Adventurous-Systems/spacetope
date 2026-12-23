# SpaceTope: verified generation of multi-level non-manifold cell complexes from tolerant architectural briefs

Theodoros Dounas [AUTHOR: co-authors, affiliations, corresponding address]

Target journal: Advanced Engineering Informatics. Draft of 2026-12-01, second version. Results are from
`bench/paper/RESULTS.md`; the requirements analysis is from `docs/ALGORITHM_SURVEY.md`. Figure slots marked
**[FIGURE … to supply]** are for the visual material listed in the table at the end.

---

## Highlights

- SpaceTope assembles tolerant room lists into multi-level cell complexes with corridors, cores and doors.
- An analysis of 41 layout methods against five requirements selects four generators behind one verifier.
- Nine checks against the brief rejected 2,517 of 2,517 injected faults and no control placement.
- The exact CP-SAT generator solved 520 of 520 planted briefs; a beam search solved 262 and ran 3–50× faster.
- Three of eight scores never separate verified options, and most realised contacts are unrequested.

> **[GRAPHICAL ABSTRACT to supply]** One strip, left to right: a brief as a short table of rooms; the same
> rooms as boxes with wall nodes; four generator icons; the nine checks as a gate; three verified options of
> the same brief that differ in which walls are shared. Source: the pipeline and option views of the Field
> Guide, sections 2 and 3.

## Abstract

Building design starts from a brief, a list of spaces with sizes, tolerances and required adjacencies, and
turning it into a first arrangement is manual work. Published generators return 2D plans and report
scores, but they do not test each plan against the brief, and the test itself is never validated. We present
SpaceTope, which represents a space as a box with six wall nodes and a building as contacts between wall
nodes, places boxes on an integer millimetre grid, rebuilds each placement as a non-manifold cell complex in
a geometry kernel, and shows only options that pass nine checks. An analysis of 41 method entries against
five requirements selected four generators: an exact constraint model, a beam search, a rectangular-dual
enumerator and a treemap baseline. We validated the verifier by fault injection and metamorphic testing on
424 placements and compared the generators on 14 briefs of 3 to 64 spaces and on 1,800 runs over planted
briefs with a known solution. The verifier rejected all 2,517 injected faults and none of 321 controls. The
constraint model solved 520 of 520 planted briefs, against 262 for the beam search and 1 of 240 for the
treemap; the beam search was 3 to 50 times faster, and without its warm start the constraint model verified
3 options on the two largest briefs instead of 58. Three of eight scores never distinguished verified
options. Exactness belongs to the representation and the verifier, so any proposal method can be compared
on one scoreboard.

**Keywords:** space layout planning; non-manifold topology; cell complex; constraint programming;
rectangular dual; design verification; metamorphic testing

---

## 1. Introduction

An architectural brief is a list of spaces, each with a nominal size, a tolerance, a programme and a few
required contacts, together with the stairs and lifts that serve several levels. We call the step from that
list to a first three-dimensional arrangement *space assembly*, and each arrangement offered to the
architect an *option*. Briefs for schools, clinics and offices list dozens of such spaces [AUTHOR: one
sourced number on brief size or on early-stage planning effort, for example a public school or hospital
brief]. The step has been automated since the 1970s [1, 2, 3], and it has
exact acceptance criteria. A room is within its tolerance or it is not, two rooms share a wall wide enough
for a door or they do not, and a stair reaches every level it serves or it does not. An arrangement that
fails one criterion is a drawing of a building that does not meet its brief.

Three definitions fix what those criteria mean in this paper. A *contact* is a shared face whose overlap is
at least the door need of the pair, 1.1 m for a 0.9 m room door with two 0.1 m jambs, and it is not
proximity. A *tolerance band* is a lower and an upper bound on every side of a space, ±10 % for rooms by
default. A *cell complex* is a set of 3D cells that meet exactly on shared faces; in non-manifold topology
the shared face is one entity owned by two cells, so adjacency, access and storeys can be read from the
model and need not be asserted [4, 5]. A brief is met when every required contact is a
shared face of the complex and every space lies inside its band.

Practice resolves briefs by hand, and the tools that automate the step do not test those criteria.
Architects work from adjacency matrices, bubble diagrams and test-fit sketches, which keeps them in control
of every trade-off and takes days per alternative, so few alternatives are compared. Commercial test-fit and
generative tools produce many options in seconds [AUTHOR: name two or three tools that can be cited or
described from their documentation]. Graph-conditioned learned models generate convincing residential plans
from bubble graphs, trained on more than 80,000 plans [6, 7, 8]. In all three
routes nothing checks that every wish became a wall with room for a door, that every room stayed inside its
band, or that every level reaches a stair. The practice problem follows: the architect needs several
alternatives that differ in topology, each a checked model, and today receives one hand-made model or many
unchecked images.

The gap is in knowledge representation before it is in search. Relational models of layout hold the intent
of a plan as left-of and below relations [9, 10]; non-manifold models hold its geometry as
cells and shared faces [4]. No published system joins the two, so no generator can compare what it
built with what the brief asked. Evaluation consequently rests on scores computed from a generator's own
output, and no study reports whether its evaluation would reject a plan that violates the brief. Recent work
in this journal on layout by reinforcement learning and by constraint programming with learning
[11, 12, 13] makes the same assumption, that the reward or the constraint model
is itself correct.

This paper reports a representation, the reasoning built on it, and their validation. The study is
exploratory in its first half, where a structured analysis of 41 method entries derives five requirements
and selects formulations, and causal in its second, where experiments test whether the verifier and the
selected generators do what they claim. The paper follows the hourglass research structure
[14]. It contributes three things: (C1) the wall-node contact representation with a verifier of
nine checks, in which exactness belongs to the representation and any proposal method can use the same
decoder from relations to integer coordinates; (C2) a validation protocol for layout verifiers and
generators that combines fault injection, metamorphic relations, a second solver and planted briefs with a
known solution; and (C3) an open benchmark of four generators on briefs of 3 to 64 spaces and one to four
levels, with two formulations reported as negative results. The method analysis is the instrument that
selected the generators and is not claimed as a contribution.

Section 2 reviews space layout generation and cell-complex modelling and ends with the research questions.
Section 3 defines the representation and the verifier. Section 4 analyses the surveyed methods and argues
for each algorithm selected. Section 5 sets out the generators and the validation programme, Section 6 the
results, and Section 7 discusses them. Section 8 concludes.

## 2. Background and related work

Every ingredient that space assembly needs exists in a separate literature, and the methods in it differ
first in how they compose a layout. We therefore classify generation methods by mechanism, review each
class for what it provides and what it does not, and then turn to two related areas. The coded comparison
of individual methods is Section 4, and the full list is Appendix A.

### 2.1 A classification by generation mechanism

Layout generation methods fall into seven classes when they are sorted by what their search holds and what
one move does to it (Table 1). Earlier reviews sort by technique or by period: procedural, constraint-based
and evolutionary, with learned methods added as a fourth group [3, 15, 16]. Those
groups say which tool a method uses and not whether it can keep a promise about a named wall. The mechanism
does say so, because a required adjacency can be fixed before sizing, tested at each placement, written as
a constraint, charged as a cost, encoded in a rule, or learned, and each class does exactly one of these.
A method that combines mechanisms is assigned by the outermost loop that explores alternatives, so an
evolutionary search around an exact sizing step is iterative improvement, and a trained policy that applies
cuts is learned sampling. The classification also absorbs agent-based space planning without an eighth
class: the three kinds of agent that Veloso, Rhee and Krishnamurti distinguish, agents that move, agents
that occupy and agents that partition, are improvement, constructive search and subdivision
[17].

**Table 1.** Seven classes of layout generation, by what the search holds, what one move does, and how a
required adjacency is obtained.

| Class | The search holds | One move | A required adjacency is | Representative works |
|---|---|---|---|---|
| 1. Topology, then dimension | an adjacency structure of all spaces, without sizes | enumerate or transform the structure, then size it by a linear or integer programme | fixed in the structure before sizing | [9, 18, 19, 20, 21, 22] |
| 2. Constructive search | a partial layout in which some spaces have coordinates | place or grow one space; keep one or several partial layouts | tested or scored at each placement | [23, 24, 25, 26] |
| 3. Subdivision | a boundary and a tree of cuts | split one region in two | a by-product of the order of cuts | [27, 28, 29, 30] |
| 4. Simultaneous constraint solving | a partial assignment in one model that holds every space | propagate and branch inside a solver | a constraint of the model | [10, 31, 32, 33] |
| 5. Iterative improvement | a complete layout, or an encoding that decodes to one | perturb, recombine or relax, and accept by cost | a term of the cost | [34, 35, 36, 37, 38, 39] |
| 6. Rule-based assembly | a labelled shape or a structure of parts | apply a local rewriting or attachment rule | present only if a rule encodes it | [40, 41, 42, 43] |
| 7. Learned sampling | the state of a trained model | a forward pass or a policy rollout, without backtracking | learned from data or from a reward | [7, 8, 44, 45, 46] |

### 2.2 Class 1: topology, then dimension

The oldest automated route fixes which rooms touch and then sizes them, and its linear-programming bounds
already express a tolerance band. Mitchell, Steadman and Liggett enumerate the rectangular dissections of up
to eight rooms and dimension each by linear programming [18]. Flemming generalises to loosely
packed arrangements through orthogonal structures, sets of left-of and below relations that a rule system
enumerates [9, 47], and Roth, Hashimshony and Wachman turn an adjacency graph into a
dimensioned rectangular plan through its dual [19]. Schwarz, Berry and Shaviv hold the relations as
two constraint graphs, one per axis, and derive plans from them [48], and Medjdoub and Yannou
enumerate every topological solution by constraint programming before any dimension is chosen, so that the
architect compares sketches and not coordinates [21]. The minimum and maximum side lengths in
these programmes are the same object as a ±10 % band. Tolerance was therefore expressible forty years ago;
what was missing was a method that also reaches several levels.

Rectangular-dual theory makes the topology step exact. Koźmiński and Kinnen characterise the planar graphs
that have a rectangular dual [49], Bhasker and Sahni construct one in linear time
[50], and the regular edge labellings of Kant and He index the distinct duals of one graph
[20]. GPLAN enumerates dimensioned plans from an adjacency graph [22], its successor
extends the method to graphs that are not triangulated [51], and graph transformation rules let a
user edit the dual graph before a plan is derived from it [52]. The class yields exact walls and
topologically distinct alternatives. It is 2D and single-level, a perfect dissection leaves no slack for a
room to stay inside its band, and the wish graph of a real brief is rarely properly triangulated without a
corridor node.

### 2.3 Classes 2 and 3: constructive search and subdivision

Constructive methods build a layout one space at a time and are legal at every step. Constrained growth
expands rooms from seeds on a grid [23], and the Magnetizing generator attaches rooms one by one to
a growing corridor spine, so access is met by the order of operations [24]. MANSION removes the
core footprints from every floor before it grows rooms and aligns cores and exterior contours vertically
[26]; it targets scene generation for embodied agents, and its cores-first rule is the discipline
SpaceTope adopts for several levels. Shi and colleagues search the same kind of step with Monte Carlo tree
search and satisfy dense adjacency and non-adjacency constraints on rectangular single-level plans
[25]. The class is fast and its partial layouts are alternatives in their own right. A greedy
placement cannot be undone, however, so a required contact that the early moves block is lost unless the
search keeps several partial layouts, and none of these methods reads its result back from a geometry
kernel.

Subdivision is legal by construction and blind to the brief. Squarified treemaps
[27, 28], split grammars [29] and k-d subdivision [30] cannot produce an
overlap or a gap, because a cut does not allow one. A cut cannot be asked for a named shared wall, and a
leaf takes the size the cut leaves and not the size the brief allows. Koenig and Knecht compare subdivision
with dense packing under one evolutionary search and find neither clearly superior for rectangular layouts
[53].

### 2.4 Classes 4 and 5: simultaneous solving and iterative improvement

Simultaneous methods put every space into one model, where a required adjacency is a constraint and not a
preference. Baykan and Fox formulate layout as disjunctive constraint satisfaction over rectangles and
choose which disjunction to instantiate next by heuristics computed on the current state [31]. Wu
and colleagues write non-overlap as binary disjunctions and a required adjacency as an equality between two
coordinates whose direction a binary variable selects, so a contact is exact and needs no post-processing
[10]. Peng, Yang and Wonka tile a domain with deformable templates by integer programming
[32], and Klawitter, Klesen and Wolff split an office building into an assignment of rooms to floors
and a programme per floor [33]. The class gives exactness, per-side bounds and a proof of
infeasibility. Its cost is known: pairwise relation variables grow quadratically with the number of
spaces, and published models stop at one level or decompose by level.

Iterative improvement starts from a complete layout and accepts changes by cost, which reaches three
dimensions and real programmes and leaves contact to a penalty. Michalek, Choudhary and Papalambros put an
evolutionary loop over topology around a gradient-based sizing step [34]. Rodrigues, Gaspar and
Gomes extend an evolutionary search to several levels with stairs and lifts [36], Dino searches
3D layouts [54], Guo and Li let agents find a multi-floor topology before an evolutionary
refinement [55], and Nisztuk and Myszkowski combine evolutionary and greedy steps [56].
Merrell and colleagues anneal a grid plan against a learned cost [37], Laignel and colleagues
wrap a genetic search around constraint programming on a grid [57], Arvin and House model each
design objective as a force on the plan elements [35], and Bao and colleagues characterise the
space of good layouts around each optimum they find [58]. Penalty formulations land near a solution
and need snapping, and snapping can move a room out of its band. Options are counted and are rarely
classified by topology.

### 2.5 Classes 6 and 7: rule-based assembly and learned sampling

Rule-based assembly composes a design from parts by local rules, which is the closest relative of
wall-to-wall attachment and the furthest from a brief. Graph implementations of shape grammars rewrite a
labelled plan [40]. Model synthesis propagates local adjacency rules between tiles as constraints
[42], graph grammars assemble parts that carry connection sites [41], and Wasp
aggregates discrete building parts through a connection graph, at random or along a field [43].
Gan represents volumetric modules and their connections as a graph derived from a building information
model [59]. These methods share the attach-by-compatible-face move with SpaceTope. Their parts have
fixed sizes, their rules are local, so nothing closes a cycle of rooms geometrically, and nothing checks a
named adjacency on the result.

Learned generators produce plausible plans and guarantee none of the acceptance criteria. Graph-conditioned
models trained on residential plans [6] generate layouts from a bubble diagram or a boundary:
Graph2Plan [7], House-GAN and House-GAN++ [44, 60] and HouseDiffusion
[8]. Building-GAN and Building-graph-AI reach three dimensions through voxel and component
graphs [61, 62]. Trained policies place walls or parts step by step: laser-wall
partitioning [46, 63], multi-agent policies for residential plans [11], a policy
over tile assembly rules [64], and post-training of language models with connectivity and
space-syntax rewards [65, 66]. Para and colleagues come nearest to a guarantee, since their
model emits a constraint graph and a constrained optimisation produces the layout [45]. Reviews of
the field reach the same assessment, that evaluation relies on aggregate similarity and the individual
plan is not tested [3, 15, 16]. A sample does not guarantee a shared face, a band
or a second level, the corpora are 2D and residential, and a reward for connectivity is not a check that
geometry closes. The verifiable-reward line needs the kind of verifier this paper builds.

### 2.6 Related area: chip floorplanning

Chip floorplanning solved a problem of the same shape under a different objective, and it is the source
of the encodings that class 5 anneals. Slicing trees annealed
as Polish expressions [38], sequence pairs [39] and B*-trees [67] encode
left-of and below relations between modules, and compaction against those relations produces exact
abutment. Fixed-outline floorplanning is the envelope constraint [68], soft modules are rooms with
freedom of size [69], and layered 3D floorplanning assigns blocks to layers and solves each layer
in 2D [70]. The field also has what layout generation lacks, shared benchmark suites on which
methods are compared [71, 72]. Chips minimise wire length, so abutment of named
pairs has to be added as a constraint, and compaction towards an origin can pull a module off the wall it
must share. Section 6.5 measures that effect.

### 2.7 Related area: non-manifold topology and test oracles

Non-manifold topology gives a building model in which adjacency is stored and not inferred. Non-manifold
boundary representations let one face bound two cells [73, 74], and Aish and Pratap used
enclosed cells to drive structural and energy models [75]. Topologic and topologicpy bring the model
to architecture as cells, shared faces, apertures, dictionaries and graphs derived from the geometry
[4, 5, 76, 77, 78], with uses in graph learning
[79, 80]. Indoor navigation standards use the same duality, in which cells become
nodes and shared boundaries become edges [81, 82]. These tools analyse complexes that exist
or generate parametric datasets. Brief-driven synthesis exists in 2D [18, 83]
and work from grammars to topology is starting [84], but we found no peer-reviewed work that
builds a multi-level cell complex from a brief.

Software testing has methods for validating a program when the correct output is unknown, and layout
research has not used them. The oracle problem names the difficulty: a test needs a way to decide whether an
output is right [85]. Mutation analysis measures a test by injecting small faults and counting those
it detects [86]. Metamorphic testing replaces the unknown correct output with relations that must
hold between outputs, such as invariance under a transformation of the input [87]. Differential
testing compares two implementations of one specification [88], and instances with a planted
solution measure the completeness of a solver without an exhaustive search [89]. Each method
applies directly to a layout verifier and a layout generator.

### 2.8 Gaps in knowledge

Four gaps follow from the strands above.

- **G1.** No published method returns a multi-level cell complex in which named contacts, per-side
  tolerance and vertical access are satisfied by construction and then checked against the realised
  geometry.
- **G2.** The acceptance test of a generated layout has not been validated: no study reports whether its
  checks reject layouts that violate the brief.
- **G3.** The diversity of options is reported as a count of outputs and not as classes of plan topology,
  so it is unclear whether a generator offers the architect different plans.
- **G4.** Layout generation has no shared benchmark comparable to the suites of chip floorplanning, so
  methods are rarely compared on the same briefs under the same checks.

### 2.9 Research problem, objectives and questions

The research problem is to turn a tolerant, multi-level brief into K topologically distinct cell complexes
whose geometry is checked against the brief, and to establish by experiment how far that check and the
generators behind it can be trusted. Three objectives follow, each with one question and hypotheses that
can fail (Table 2).

**Table 2.** Objectives, research questions and hypotheses.

| | Objective | Research question | Hypotheses |
|---|---|---|---|
| RQ1 | A representation and verifier in which exactness is structural | Can a tolerant multi-level brief be assembled into a cell complex whose required contacts, bands and access are read back from the geometry, and does the verifier reject every placement that violates the brief and accept every placement that does not? | H1a, geometric soundness: every injected geometric fault is rejected, and the box-level pre-verifier never accepts what the kernel rejects. H1b, faithfulness: no accepted placement misses a required contact or leaves its band, and the verdict is invariant under transformations that do not change the plan. |
| RQ2 | Generators selected by a requirements analysis, compared on one scoreboard | Which selected formulations return verified options for briefs with a known solution, and how do they trade reliability, size deviation, topological variety and time from 3 to 64 spaces? | H2a: the exact model returns a verified option for every brief that has a solution, within the benchmark budget, and the heuristic does not. H2b: the dual enumerator yields more topology classes per option than either. H2c: a packing encoding loses required contacts under compaction. |
| RQ3 | Scores that inform a choice | Do the scores attached to verified options distinguish one option from another? | H3: each of the eight scores takes different values on different verified options of one brief. |

## 3. Representation and verifier

Exactness is a property of the representation and not of any generator: every space is an integer
millimetre box, contacts exist only by coordinate equality, and the graph that the verifier reads comes
from the built complex. This section states the scope, the brief model, the two graphs, the kernel
behaviour that fixes the design, and the checks.

### 3.1 Scope

SpaceTope generates orthogonal buildings made of boxes. In scope are axis-aligned boxes for rooms,
corridors, stairs, lifts and voids; levels of one height; stairs and lifts as single tall boxes through the
levels they serve; doors as apertures on shared faces; and an optional box envelope. Out of scope are
non-orthogonal and L-shaped rooms, although a corridor may chain as an L or a U, sloped or curved geometry,
structure, rooms taller than one storey, and a site boundary other than a box. A brief that declares
something out of scope is told so in a plain sentence before anything is generated. We chose boxes because
contact between two boxes is decided by integer interval arithmetic, and the verification pipeline rests on
that property. SpaceTope does not choose an option: it returns up to K verified options with scores, and
the architect selects.

### 3.2 The brief as constraint knowledge

A brief is a tuple B = (S, R, E, L, H). S is the set of spaces, each with a programme, nominal sizes in
millimetres and an integer band on each axis. R ⊆ S × S is the set of required contacts, some of them
marked as door pairs. E is an optional envelope, L the number of levels and H the level height. A space may
also carry wishes: an outside wall, or a given level. Default bands depend on the programme (Table 3), and
a brief may override them per space. A compact circulation section declares one corridor template, the
stairs, the lifts and the door sizes; it expands deterministically into one corridor per level and one
shaft per stair or lift.

**Table 3.** Default tolerance bands by programme.

| Programme | Width | Length | Height |
|---|---|---|---|
| room | −10 % to +10 % | −10 % to +10 % | the level height, or a stated minimum |
| corridor | fixed | −50 % to +200 % | the level height |
| stair, lift | fixed | fixed | spans the levels served |
| void | −90 % to +300 % | −90 % to +300 % | the level height |

A contact is a qualitative spatial relation with a quantitative guard. In the terms of the rectangle
algebra [90, 91], two spaces a and b are in contact along x when the interval of a
*meets* the interval of b on x, their intervals overlap on y by at least δ(a, b), and their intervals
overlap in height. The guard δ is a rule of the brief and not a tuning parameter: a room door needs 0.9 m
plus two 0.1 m jambs, so 1.1 m of shared wall, and stair and lift doors need 1.2 m and 1.3 m. Access is a
derived requirement: every room must have a door contact with a circulation space on its level, and every
shaft with the corridor of each level it serves. The verifier's task is then stated exactly: derive the
relations that hold in the built complex, and test that R and the access requirement are among them.

The representation corresponds to existing standards, which matters for transfer. A space node corresponds
to an `IfcSpace`, a contact to a second-level `IfcRelSpaceBoundary` between two spaces [92, 93], and the graph of spaces and shared faces to the cell-space duality of IndoorGML
[82]. SpaceTope does not yet export to either standard. The correspondence shows that the brief
model is a constraint layer over objects the industry already exchanges.

### 3.3 Two graphs: intent and realisation

Each space is a star graph of one space node and six wall nodes, and a building is the union of these stars
joined by contact edges (Fig. 1). The wall nodes are the faces +x, −x, +y, −y, floor and ceiling, each
with its normal and extent. A contact edge joins two wall nodes of different spaces with opposite normals
and states that the two faces will coincide over a rectangle and become one shared face, so a contact names
the side of each space that carries it. Contacts between a ceiling and a floor stack spaces, so levels
emerge from the graph and are not drawn by anyone. Circulation needs no separate construct: a corridor is a
space with a fixed width and a free length. We call this graph the *assembly graph*. It records intent and
holds no coordinates.

> **[FIGURE 1 to supply]** *One space is a box and a star graph of six wall nodes; a horizontal contact
> makes one shared wall and a vertical contact makes a storey.* Three panels: (a) a room in plan and
> section with its six walls named; (b) the same room as one space node and six wall nodes; (c) two
> contacts, `living.+x — kitchen.−x` and `office_c.floor — office_a.ceiling`, with a stair as one tall box
> through both levels. Source: the two diagrams of the Field Guide, section 1.

The same graph exists on the geometric side, and that correspondence is the reason for the representation.
When the kernel merges the boxes into a cell complex, every pair of coincident faces becomes one
non-manifold face. The realised graph is read from the kernel: the non-manifold faces of the complex are
the shared faces, the cells above each face are the two spaces, and the face normal gives the side.
Verification reduces to graph comparison between the relations required by the brief and the relations
found in the complex, and it never compares intent with itself. The set of contact edges is also a
relational encoding in the sense of Flemming [9] and Wu and colleagues [10], so a
generator may search over contacts and leave coordinates to a sizing step, or search over coordinates and
read the contacts back.

### 3.4 Exact coordinates: what the kernel does with near-contacts

All coordinates are integer millimetres, because the kernel's tolerance is a coincidence threshold and not
a snapping distance. We probed the kernel with two boxes of 4 × 4 × 3 m before designing anything else
(Table 4). At the pinned version any gap, even 0.05 mm, yields an empty complex, and an overlap of 50 mm
yields a third, sliver cell without any error. A small box against a long wall is handled correctly: the
wall face is split and the shared face created. The design rule follows. A generator that rounds or snaps
after solving can move a room out of its band or create a sliver, and one that emits exact integers
cannot. Generators therefore work on an integer grid, coordinates are converted to metres only when the
boxes are built, and no stage moves geometry to make a merge succeed.

**Table 4.** How the kernel's cell-complex merge treats two boxes in near-contact (topologicpy 0.9.71,
topologic_core 8.0.0).

| Case | Result |
|---|---|
| Exact contact | 2 cells, 1 shared face |
| Gap of 0.05 mm, below the kernel tolerance | empty complex |
| Gap of 0.5 mm or more | empty complex |
| Overlap of 50 mm | 3 cells, one a sliver of 0.6 m³ |
| Small box against a long wall | wall face split, shared face created |

### 3.5 The pipeline

The pipeline applies the same six stages to every generator (Fig. 2). The brief is expanded and validated.
A generator returns placements, a placement being one integer box per space. A pre-verifier tests each
placement on its boxes in microseconds. The survivors are realised: each box becomes a cell, the cells are
merged into one cell complex, doors are attached as apertures on the shared faces, and each cell receives a
dictionary with its name, programme and level. The verifier runs nine checks on the realised complex, and
the options that pass are scored and ranked. The ordering follows one rule, search on the cheap model and
verify on the expensive one, since realising and verifying one option takes 0.1 to 10 s and an interval
test takes microseconds. Options are built only until K have passed, and every failure is reported with
its cause.

> **[FIGURE 2 to supply]** *Candidates that fail the box-level checks never reach the kernel; those that
> pass are built until K have passed all nine checks.* A left-to-right flow: brief, expand and validate,
> generators, pre-verify (µs), realise (cell complex), verify (nine checks, with a "discard, with cause"
> branch), score and rank, K options. Mark the cheap stages and the kernel stages. Source: the pipeline
> diagram of the Field Guide, section 2, updated from seven to nine checks.

### 3.6 The verifier: nine checks

The nine checks fall into three groups (Table 5). Five test that the kernel built what the placement
describes, two test hard constraints of the building, and two test the placement against the brief. The
last two exist because of a pilot experiment. The first verifier derived its intended contacts from the
placement under test, so a placement that had lost a required contact was compared with itself and passed.
On 70 placements that verifier rejected 13 of 13 geometric and hard-constraint faults and 4 of 21 faults
against the brief; a treemap tiling passed all seven checks with 6 of 9 rooms outside their bands. We
added `required_contacts` and `bands`, which read the brief directly, before running any experiment
reported here. A pure pre-verifier runs every check that does not need the kernel on the integer boxes, so
that a generator can discard a placement during search.

**Table 5.** The nine checks. An option is shown only if all pass.

| Group | Check | Passes when | Catches |
|---|---|---|---|
| Build | `built` | the kernel returns a cell complex whose cells form one group joined through shared faces | gaps, disjoint parts, kernel failures |
| Build | `cell_count` | the complex has exactly one cell per space | overlaps that split cells |
| Build | `no_slivers` | every cell has the volume of its box | stray cells from overlaps |
| Build | `contacts` | every contact of the placement is a realised shared face | a merge that differs from the placement |
| Build | `dictionaries` | every cell keeps its name, programme and sizes | lost data |
| Hard constraint | `constraints` | envelope, level count and shaft spans hold | a layout out of its envelope, a shaft that stops short |
| Hard constraint | `doors` | every planned door fits its shared wall, matches the kernel's door graph, and gives every room access | a wall too short for its door, an unreachable room |
| Brief | `required_contacts` | every contact in R is a realised shared face | a placement that lost a wish |
| Brief | `bands` | every space is inside its band in plan, in either orientation, and meets its height rule | a room too large or too small |

### 3.7 Scores

Eight scores rank the verified options, and the weights are exposed to the architect. With R_real the
realised contacts, bars for nominal sizes, V the built volume and A_ext the external surface, the first
three are

$$\mathrm{adjacency}=\frac{|R\cap R_{\mathrm{real}}|}{|R|},\qquad
\mathrm{deviation}=\frac{1}{3|S|}\sum_{s\in S}\Big[\min\Big(\tfrac{|w_s-\bar w_s|}{\bar w_s}+\tfrac{|l_s-\bar l_s|}{\bar l_s},\ \tfrac{|w_s-\bar l_s|}{\bar l_s}+\tfrac{|l_s-\bar w_s|}{\bar w_s}\Big)+\tfrac{|h_s-\bar h_s|}{\bar h_s}\Big],\qquad
\mathrm{compactness}=\min\Big(1,\frac{6V^{2/3}}{A_{\mathrm{ext}}}\Big).$$

The other five are `circulation`, the floor area of corridors and cores over the floor area of rooms;
`stacking`, the share of wall planes on a level that coincide with a plane on the level below; `vertical`,
the share of spaces in the largest component connected through doors; `envelope_fit`, built volume over
envelope volume; and `daylight`, the share of rooms with a vertical face not fully covered by neighbours.
Space-syntax readings of the door graph, such as the depth from the busiest space and the number of
vertex-disjoint routes from each upper level to the ground [94], are reported with each option
and are not ranked.

### 3.8 What counts as a different option

Two options belong to one *topology class* when their shared-wall graphs are isomorphic under one of the
eight symmetries of the plan, with every space labelled by its programme and nominal size and every
contact by its side. The eight symmetries are four rotations, each with or without a mirror, and the test
allows any swap of identical spaces; it uses the VF2 algorithm [95] as implemented in networkx
[96]. A generator that returns eight options in one class has offered the architect one plan
eight times, which a count of options hides and a count of classes shows. The class is a proxy for plans
that an architect would read as different. Whether architects read them so is not tested in this paper.

### 3.9 Implementation

SpaceTope is a Python 3.11 package. The search layer is pure Python with networkx and OR-Tools 9.15 and
does not import the kernel; realisation, verification and export use topologicpy 0.9.71 [97] on
topologic_core 8.0.0. Kernel objects cannot cross process boundaries, so parallel work passes plain
placements and rebuilds geometry in each worker. An option is exported as one GLB file with a node per
cell and JSON files for the graph, the cell data and the scores, or as a boundary representation with a
selector file that restores the cell data. A command-line tool, a web service and a browser canvas sit on
the same pipeline (Fig. 3). The source is released under AGPL-3.0-or-later.

> **[FIGURE 3 to supply]** *The architect sees the checked complex and the graph that was checked.* A
> screenshot of the browser canvas on one brief: the brief editor on the left, the option cards with their
> checks and scores, and the 3D cell complex with doorways cut out behind the wall-node graph, one wall
> node selected and its two cells highlighted. Source: the running canvas, on `two_levels_stair` or
> `school_wing`.

## 4. Analysis of the surveyed methods and selection of algorithms

The generators were selected by a structured analysis of published methods against requirements derived
from the representation, and this section gives the argument for each algorithm chosen. The analysis is an
instrument for selection and not a systematic review, which is why it follows the representation that
defines its criteria. Selecting by analysis and test has a precedent in architectural optimisation, where
Wortmann benchmarks optimisers on seven design problems and argues against choosing genetic algorithms by
habit [98].

### 4.1 Protocol and requirements

The survey ran on 2026-09-13 with about 35 searches across architecture, computer graphics, chip design
and constraint programming. Each method was coded for how it handles adjacency, how it handles dimensional
tolerance, whether its contacts are exact (yes; only after snapping; no) and its dimensionality, and was
then scored from 1 to 5 for suitability against SpaceTope's need and not against the claims of its own
paper. The table has 41 entries; several entries bundle related works, so entries and cited works are
counted separately. The survey first grouped the entries by field of origin. That grouping mixed the
mechanism of a method with its dimensionality and its source discipline, and some formulations appeared in
two groups, so on 2026-12-04 each entry was assigned to one of the seven classes of Table 1 by the rule of
Section 2.1. The codes and the scores were not changed. One author coded all entries. A second coder and
an agreement statistic are the main limit of this analysis, and we state it again in Section 7.

Five requirements, derived from Sections 1 and 3, are what the scores test.

- **R1, exactness.** Shared faces and not near-misses, because snapping after the solve moves dimensions
  and can break the tolerance that the search has just satisfied.
- **R2, tolerance.** Both bounds known on every side. A fixed area with a free aspect ratio does not
  qualify, and neither does a count of grid cells.
- **R3, named adjacency.** This corridor to that office with a door's width of overlap. A cost term that
  prefers closeness does not make that promise.
- **R4, several levels.** Cores stacked through the levels they serve, a corridor per level, walls that
  line up between floors.
- **R5, options.** K alternatives that differ in topology, because an architect chooses and does not
  merely receive.

### 4.2 Findings by class

Exact contact with adjacency as a constraint occurs in four of the seven classes, and no method in any
class meets all five requirements (Table 6). Of the 41 entries, 38 are generation methods and three are
substrates that verify and do not synthesise. Twenty entries scored 4 or 5 and seven scored 5. The classes
fail in characteristic ways. Topology-first methods (class 1) give exact walls and distinct alternatives on
one level. Constructive search (class 2) is legal at every step, reaches several levels through growth,
and commits early. Subdivision (class 3) is always legal and cannot be asked for a named wall. Simultaneous
solving (class 4) holds the strongest exact formulations and pays for them quadratically. Iterative
improvement (class 5) is the largest class and holds the encodings that scale and the methods that reach
several levels, with contact left to a penalty or to compaction. Rule-based assembly (class 6) and learned
sampling (class 7) hold no entry that scored above 3: tile rules do not close cycles of rooms, and samples
are plausible and unverified, with no public corpus of multi-level, corridor-served, tolerance-annotated
briefs to train on.

**Table 6.** The 41 surveyed entries by class of Table 1: the number in which adjacency is a constraint and
contact is exact, the number that scored 4 or 5 for suitability, what the class provides (+) and lacks (Δ),
and its place in SpaceTope. Appendix A lists every entry.

| Class | Entries | Hard and exact | Scored 4–5 | + | Δ | In SpaceTope |
|---|---|---|---|---|---|---|
| 1. Topology, then dimension | 5 | 3 | 3, one at 5: rectangular duals [20, 22] | relations fixed first, sizes within bounds (R1, R2, R3); alternatives differ in topology (R5) | one level (R4); a dual needs a triangulated planar graph and leaves no slack | generator `dual` |
| 2. Constructive search | 5 | 2 | 3: cores-first growth [26], corridor spine [24], beam over partial assemblies | every state legal (R1); partial layouts are options (R5); growth reaches several levels (R4) | early moves are not undone, so a required contact can be blocked (R3) | generator `beam` |
| 3. Subdivision | 3 | 0 | 2: treemap plans [28], slicing of a volume | no overlap and no gap by construction (R1) | no named shared wall (R3); a leaf takes the size the cut leaves (R2) | generator `treemap`, baseline |
| 4. Simultaneous constraint solving | 7 | 4 | 4, three at 5: mixed-integer programme [10], box placement in CP-SAT, relational model over face pairings | adjacency as coordinate equality, bounds native (R1, R2, R3); proves infeasibility | pairwise variables grow quadratically; one level unless decomposed (R4) | generator `cpsat`; SMT cross-check |
| 5. Iterative improvement | 12 | 2 | 7, two at 5: slicing trees [38], sequence pairs [39] | encodings that scale to hundreds of modules; several levels [36, 70] | adjacency is a cost, and contact comes from snapping or compaction (R1, R3) | sequence pair with annealing, built and declined (Section 6.5) |
| 6. Rule-based assembly | 3 | 0 | 0 | attachment by compatible faces; suits repeated modules | parts of fixed size (R2); local rules do not close cycles or name a pair (R3) | not tested |
| 7. Learned sampling | 3 | 0 | 0 | natively 3D in part (R4); many samples (R5) | unverified samples (R1, R2, R3); 2D residential corpora | learned move scorers, built and declined (Section 6.5) |
| Not generators | 3 | n/a | 1 at 5, as substrate: topologicpy [78] | merges cells, splits partial abutments, returns shared faces | analyses and verifies; does not synthesise | realisation and verification |

Two coded properties explain nearly every score (Fig. 4). The first is whether a method treats adjacency
as a hard constraint, a cost, or something obtained indirectly. The second is whether its contacts are
exact, exact only after snapping, or absent. Of the 38 generation entries, eleven sit in the cell where
adjacency is hard and contact is exact: three in class 1, two in class 2, four in class 4 and two in class
5, where an exact inner step sits inside an evolutionary loop. Classes 3, 6 and 7 have none. Six
generation entries scored 5, and four of them are in that cell: rectangular duals, the mixed-integer
formulation, box placement in CP-SAT and the relational model over face pairings. The other two, slicing
trees and sequence pairs, are class 5 encodings whose contact comes from compaction, which is where the
sequence-pair result of Section 6.5 breaks.

The classes held when further works were added after the selection. A second search on 2026-12-03 added 15
works, among them the constraint-based planners of the 1990s, tree search, force-based planning and
discrete assembly, and each fell into one of the seven classes by the rule of Section 2.1 (Table A2). None
of them changes the cell counts above in kind: the additions with hard adjacency and exact contact are
again in classes 1, 2 and 4. These works were classified from their abstracts and publication records and
were not scored, because the selection had already been made.

> **[FIGURE 4 to supply]** *Methods that treat adjacency as a constraint and produce contact by
> construction lie in classes 1, 2, 4 and 5, and the selected generators come from that cell.* A 3 × 3
> grid: adjacency handling (hard, cost, indirect) against contact (exact, after snapping, none), with the
> 38 generation entries of Table A1 placed as labelled dots coloured by class and the selected entries
> ringed. Source: the coding in Appendix A; a first drawing is "The map" slide of the survey deck, to be
> redrawn by class with 38 entries.

### 4.3 The algorithms selected, and why

We kept one formulation for each role that the requirements create: an exact reference, a fast
constructive search, a discipline for several levels, an enumerator of topologies and a baseline (Table
7). The four generators that result are one from each of classes 1 to 4, the classes in which legality or
contact holds by construction. The two leading candidates from classes 5 and 7 were built and measured
before they were declined, and class 6 was not tested. The arguments follow, one role at a time.

**Table 7.** Selection: the role each formulation plays, its class, the reason it was chosen, and its
state in the evaluated code.

| Rank | Formulation | Class | Role | Deciding argument | State |
|---|---|---|---|---|---|
| 1 | Relational constraint model with tolerance bounds, after [10], in CP-SAT [99] | 4 | exact reference | adjacency is an equality and tolerance is a native integer bound, so nothing is snapped; proves infeasibility | generator `cpsat` |
| 2 | Rectangular dual with integer sizing [20, 49] | 1 | enumerator for dense wish graphs | the only method that lists distinct plan topologies from the wish graph | generator `dual`, one level |
| 3 | Sequence pair or slicing tree with annealing [38, 39] | 5 | scalable encoding | scales to hundreds of modules | built, failed its test, not registered (Section 6.5) |
| 4 | Cores first, a solve per level, alignment as a soft term [26, 36, 70] | 2 and 5 | discipline for several levels | buildings have floor plates, so layering replaces 3D packing | inside `beam` and `cpsat` |
| 5 | Beam search over wall-to-wall attachment | 2 | fast constructive search | the move is native to the wall-node graph; the frontier is the option set | generator `beam` |
| 6 | Slicing treemap [27, 28] | 3 | baseline | legal by construction, blind to the brief | generator `treemap` |
| 7 | Corridor spine [24] | 2 | corridor heuristic | access is met by the order of moves | corridor-first order and stretch inside `beam` |
| 8 | SMT enumeration [100] | 4 | cross-check | a second encoding written from the definition | development tool |

**The exact reference is a relational constraint model, because it is the only formulation that makes
every requirement of the brief a constraint.** Wu and colleagues state a required adjacency as an equality
between two coordinates, selected by a binary variable, so a contact holds because a constraint says so
and no post-processing step exists in which a room could drift out of its band [10]. Their program is
mixed-integer quadratic over continuous coordinates. We wrote the same relations for CP-SAT [99]
for three reasons that follow from the requirements. Sizes are integer variables in millimetres whose
domain is the band, so R2 is a native bound and R1 needs no rounding. The solver enumerates: adding a
clause that forbids the last assignment of required contacts to sides yields a next option that differs in
relations and not in millimetres, which is R5. And the solver reports infeasibility, so an architect whose
brief cannot be built is told so and is not handed a near-miss. The cost of this formulation is known in
advance, since the pairwise side literals grow quadratically with the number of spaces.

**The fast search is a beam over wall-to-wall attachments, because that move is the representation's own
and its frontier is the option set.** Each step is a triple of a free wall face, an unplaced space and an
offset, validity is an incremental interval test, and the states that survive pruning are K partial
buildings that already differ in which walls are shared. No other surveyed search has that property: an
annealer or an evolutionary method yields variations of one incumbent, and a learned sampler yields
unverified samples. The beam takes its corridor logic from the Magnetizing generator, in which rooms
attach to a growing spine and access is satisfied by the order of operations [24]. It
complements the exact model in two ways. It answers in a fraction of a second on small briefs, and its
best placement gives the exact model a starting point on briefs where the model alone would exhaust its
budget before finding a first solution. It is also the natural host for a learned policy that scores
moves, which we tested (Section 6.5). The beam scores required contacts and does not enforce them, so it
can fail R3, and we count those failures.

**Several levels are handled by layering, cores first, because buildings have floor plates.** Chip
designers reached three dimensions by assigning blocks to layers and solving each layer in 2D, with
alignment between layers as a soft term [70], and volumetric packing is harder and unnecessary when
every space sits on a floor. MANSION adds the rule that the cores leave the free region before anything
else is placed [26], and evolutionary allocation has been extended to several levels
[36]. SpaceTope places each stair or lift once as a tall box, passes it as fixed to
every level it serves, assembles each level around the shafts present there, and rewards wall planes that
align with the level below. The alternative, a single model over all levels, is what the exact generator
does within its budget; the layered rule is what makes the beam usable on 64 spaces.

**The enumerator is a rectangular dual, because it is the only method that starts from the wish graph and
lists the plan topologies that satisfy it.** Every regular edge labelling of a properly triangulated graph
is one distinct rectangular plan [20], so enumeration over labellings is enumeration over
topologies, and for a given triangulation it is complete. That is R5 obtained from theory where the other
generators obtain it from search. The corridor node repairs wish graphs that are not triangulated, the
same move the corridor plays in practice. The limit was also known in advance from Section 2.2: a perfect
dissection leaves no slack, so a brief whose rooms cannot tile a rectangle within their bands has no dual
at that tolerance, and the generator must say so.

**The baseline is a slicing treemap, because it is the simplest method that is legal by construction.** A
recursive cut cannot overlap or leave a gap, so the treemap satisfies R1 and nothing else: it ignores
bands, contacts and levels. We keep it to show what the checks against the brief remove, since a tiling
can be geometrically valid and fail every requirement. It is not a competitor to the other three, and no
comparison in this paper rests on it.

**A second solver cross-checks the first.** The relational model was written again for the Z3 solver
[100], from its definition and not from the CP-SAT code. SMT solvers are weaker than CP-SAT on
the optimisation objective and well suited to enumerating feasible assignments, so Z3 serves as a
differential test [88] of the exact generator and does not generate.

### 4.4 Declined, with reasons

Three classes supplied no generator, and individual methods were declined inside the other four. In class
5, assignment to a grid by quadratic assignment returns blobs and no exact walls [2], and the
sequence pair with annealing was built and measured before it was declined. In class 7, learned 2D plan
models are unverified as generators and trained on dwellings [7, 8, 44]; they
could propose arrangements for the verifier to filter, and a learned scorer for beam moves was built and
measured. Section 6.5 reports both measurements. Class 6 was declined on paper: tile-based synthesis suits
cores on a structural grid and not rooms of differing sizes, and a jigsaw of templates suits programmes
whose rooms repeat. Within class 2, bin and strip packing heuristics tolerate gaps, which a cell complex
does not. True 3D packing, in any class, is unnecessary for buildings with floor plates. Class 6 is
therefore the one class whose exclusion rests on argument alone, and we return to it in Section 7.

## 5. Generators and validation programme

Every generator has one contract: a brief, parameters and a seed go in, and a list of integer millimetre
placements comes out. The verifier and the scores, and not the generator, decide what is shown. This
section gives the generators in enough detail to reproduce, the briefs, and the experiments.

### 5.1 The four generators

The generators search different spaces and promise different things before verification (Table 8, Fig.
5).

**Table 8.** The four generators.

| Generator | Searches over | Holds by construction | Cannot promise |
|---|---|---|---|
| `cpsat` | all placements at once: integer sizes in bands, positions, rotation, one Boolean per required pair and side | no overlap; every required contact with door overlap; door access for every room; shafts aligned across levels; a proof when the brief is infeasible | a solution within a short budget on large coupled levels; the same plans on two runs |
| `beam` | sequences of wall-to-wall attachments, keeping the best 16 partial placements | no overlap; every attachment is a shared wall | that every required contact is met; a valid placement when corridor frontage is short |
| `dual` | regular edge labellings of the triangulated wish graph | every wished contact is a wall; one labelling is one plan topology | a result when the rooms cannot tile a rectangle within tolerance; more than one level |
| `treemap` | one slicing tree with areas proportional to nominal areas | a tiling with no overlap and no gap | any wish; any band; more than one level |

> **[FIGURE 5 to supply]** *The beam decides one wall at a time, the constraint model decides every wall
> at once, and the dual starts from the wishes and lists the plan topologies that satisfy them.* Four
> panels on the same nine-space brief: (a) beam, three successive states (corridor; one room attached;
> three rooms attached) and the frontier of 16; (b) CP-SAT, boxes with unknown x, y, w, l and the rules
> listed beside them; (c) dual, wish graph, triangulation with void ring, one edge labelling, the sized
> plan; (d) treemap, the slicing tree and its tiling. Source: the three engine diagrams of the Field
> Guide, section 5, with a treemap panel added.

*Treemap.* Spaces sorted by nominal area split one rectangle recursively at the cut nearest half the area,
alternating direction, with an aspect ratio between 1.0 and 1.5 drawn from the seed. It tiles exactly and
returns one placement per call.

*Beam.* A state is a placement of a prefix of the spaces. A move attaches the next space to a free segment
of a placed wall at an offset from a small set (the ends and centre of the target, the door-minimum
overlaps, the ends of coplanar neighbours), in either orientation, and may stretch a corridor within its
length band. Spaces are ordered corridor first, then cores, then rooms by number of required partners and
by area; chains of room-to-room partners are placed as one run. A corridor whose partners need more than
75 % of its two long sides starts long and takes rooms narrow side on. The state score is a weighted sum:
30 per required contact made, 4 per room with door access, 0.3 per m² of contact, −2 per metre of
bounding-box half-perimeter, −0.25 per m² of uncovered ground, −40 per unit of summed size deviation, a
bonus for wall planes aligned with the level below, and a seed-driven jitter of ±0.05. The width is 16 and
K is 8; states are de-duplicated on their set of relations. A final pass re-dimensions each single-level
survivor with CP-SAT while keeping every contact and separation. This pass is the decoder that turns a set
of relations into integer coordinates, and any proposal method could use it.

*CP-SAT.* Each space has integer x, y, w and l inside its band and a rotation Boolean. A no-overlap
constraint holds per level. Each required pair has four side literals, exactly one true, each implying
plane equality and the overlap inequalities for the door need. Every room reaches a corridor and every
shaft reaches the corridor of each level it serves; core stacks share a footprint; identical spaces are
ordered to break symmetry; and a redundant cut states that the rooms on one side of a corridor must fit
along it. The objective is the fractional deviation scaled by 10⁶, plus 20 per millimetre of the
bounding box's width and length, minus 3,000 per wall plane aligned with the level below. K options come
from blocking clauses on the side literals. The model is given the beam's best placement as a hint. The
benchmark budget is 20 s per call and 5 s per solve on eight workers.

*Dual.* The wish graph is tested for planarity and chorded into a properly triangulated planar graph with
a ring of void cells and four outer vertices. Up to 12 regular edge labellings per triangulation are found
with CP-SAT and blocking clauses. The walls are the faces of the two directed graphs that a labelling
defines, and a second integer model sizes them within the bands and door overlaps. Voids are dropped, and
an option is kept only if its topology class is new. When it cannot tile, the generator declines and names
the reason.

### 5.2 Briefs

The hand-written set has 14 briefs of 3 to 64 spaces on one to four levels (Table 9, Fig. 6). Eight are
single-level and six have two to four levels with stairs and lifts. Counts are after the circulation
section is expanded. Together they cover dense room-to-room wishes (`house_ground`, `gallery_rich`),
corridor-served plans (`hotel_floor`, `office_30`), a chained corridor (`school_l_corridor`) and stacked
cores (`small_hospital`, `school_three_levels`). They were written during development, and the generators
were tuned on some of them, which is the reason for the second set.

**Table 9.** The 14 hand-written briefs after expansion.

| Brief | Spaces | Levels | Required contacts | Of which room to room |
|---|---|---|---|---|
| three_rooms | 3 | 1 | 2 | 2 |
| house_ground | 7 | 1 | 9 | 3 |
| eight_rooms_corridor | 9 | 1 | 9 | 1 |
| gallery_rich | 9 | 1 | 13 | 5 |
| clinic | 11 | 1 | 13 | 3 |
| two_levels_stair | 12 | 2 | 12 | 0 |
| school_l_corridor | 14 | 1 | 2 | 1 |
| school_wing | 14 | 2 | 14 | 0 |
| apartments_four_levels | 14 | 4 | 16 | 0 |
| hotel_floor | 15 | 1 | 15 | 0 |
| three_levels_core | 15 | 3 | 17 | 1 |
| office_30 | 30 | 1 | 29 | 0 |
| small_hospital | 51 | 2 | 57 | 5 |
| school_three_levels | 64 | 3 | 75 | 8 |

`school_l_corridor` lists two required contacts because a chained corridor replaces room-to-corridor
contacts with the door rule.

> **[FIGURE 6 to supply]** *The briefs span houses, clinics, schools, offices and a hospital, from 3
> spaces on one level to 64 on three.* A gallery of the building programmes: one verified option per brief
> as a small axonometric, cells coloured by programme (room, corridor, stair, lift), ordered by number of
> spaces, with the space and level counts under each. A second row may show one sampled brief from each of
> the four programme families (office, secondary school, clinic, housing). Source: GLB exports of the
> saved options under `bench/paper/placements/`.

A planted brief is written back from a placement that is built first, so at least one exact solution
exists by construction, as in planted satisfiable instances [89]. Family A cuts a rectangle
into n rooms, by guillotine cuts or with pinwheel inserts that no slicing tree can produce, and has no
circulation. A fraction ρ of the realised room-to-room contacts become required contacts, chosen so that
the contact graph stays connected, and about half of them carry doors. Family B places rooms along a
corridor 1.8 m wide, straight or L-shaped, on one to three levels with a stair and a lift. Its frontage
ratio is the share of the corridor's two sides that the rooms' narrow sides occupy. Each nominal size is
the planted size multiplied by 1 + u, with u uniform in (−t/2, t/2), under a band of ±t, so the planted
solution lies inside the band and off its centre. One factor varies at a time around a base point, with 20
seeds per point: n from 4 to 16, t from 0.02 to 0.20, ρ from 0.25 to 1.0 and slicing in family A; rooms
from 8 to 64, t, frontage from 0.6 to 0.95, corridor shape and levels in family B. Every planted placement
passes the nine checks before its brief is used.

### 5.3 The validation programme

A verified option is a claim about geometry and not about architecture, so the programme gives each
experiment to the layer whose claim it tests and names the oracle that judges it (Fig. 7, Table 10). The
split follows the validation square of Pedersen and colleagues, which separates whether a method is
internally consistent from whether it is useful [101], and the distinction between verification
and validation drawn for simulation models [102]. Where nothing gives the right answer directly,
the programme tests relations that must hold between answers [85]: an injected fault must be
rejected, a symmetry must not change a verdict, a planted solution must be found, and a second solver must
agree. The lower layers carry RQ1 and RQ2 and were run for this paper. The upper layers need data or
people the project does not yet have, and they decide whether a verified option is a good one; we list
them because a reader should see what was not tested.

> **[FIGURE 7 to supply]** *Each layer of the programme has its own oracle, and the layers run for this
> paper are the lower five.* A ladder of seven layers, bottom to top: kernel, verifier, solvers,
> benchmark, metrics, real buildings, architects; beside each layer its oracle and the experiments of
> Table 10 as chips, filled where run and outlined where designed only. Source: the validation ladder of
> the paper scaffold, updated to the final status.

**Table 10.** The validation programme by layer. Run times are wall-clock on the machine of Section 5.5.

| Layer | Experiment | Design | Oracle and measure | Status |
|---|---|---|---|---|
| Verifier · RQ1 | E1 fault injection [86] | 424 verified placements; seven faults and one control, one per placement | rejection rate with Wilson interval; the failing check names the fault; a rejected control is a false alarm | run, 0.5 h |
| Verifier · RQ1 | E1b metamorphic relations [87] | the same placements under six relations | verdict, topology class and scores unchanged | run, with E1 |
| Verifier · RQ1 | E1d pre-verifier against kernel | both verdicts on 6,237 placements | confusion matrix; false rejects must be zero | run, from records |
| Kernel · RQ1 | E1c kernel differential [88] | realise every placement with a second kernel back end | cell count, shared faces and contact areas agree to 1 mm² | designed, not run |
| Solvers · RQ1 | E5 solver cross-check | CP-SAT and Z3 enumerate side assignments on small briefs | identical sets; both infeasible on a contradictory brief | run, under 1 min |
| Solvers · RQ2 | E9 planted briefs [89] | 26 sweep points, 20 seeds, up to four generators; 1,800 calls | share solved against each parameter; where it falls marks the hard briefs [103] | run, 3.5 h |
| Solvers · RQ2 | E9b exhaustive ground truth | all side assignments of briefs up to six spaces, sized and classed | recall of topology classes per generator | designed, not run |
| Solvers · RQ2 | E6 declined formulations | sequence pair against beam; learned scorers against beam on 20 held-out briefs | verified options, adjacency, time; the measured cause | run during development, before the code freeze |
| Benchmark · RQ2 | E2 main comparison, E3 scaling | 14 briefs, four generators, five seeds; 196 calls, 1,156 options | verified over options; deviation; topology classes; generation and realisation time | run, 1.6 h |
| Benchmark · RQ2 | E8 ablations | beam without re-dimensioning; CP-SAT without the beam's hint; 140 calls | change in verified options, classes and time, paired by brief and seed | run, 0.7 h |
| Benchmark | E14 reproducibility | two deterministic and three default repeats | identical ordered placements; overlap of option sets | run, 1.8 h, one machine |
| Benchmark · RQ2 | E4 programme families, E7 external baseline | 100 sampled briefs per programme; plans from a published dual tool and a diffusion model through the same verifier | share that verify; which check catches what | designed, not run |
| Metrics · RQ3 | E10 score discrimination | the 1,057 verified options of E2 | range of each score across the options of one call; contacts per option | run, from records |
| Metrics | E10b proxies against simulation | daylight, compactness and circulation against simulated daylight, energy demand and egress | rank correlation over verified options | designed, not run |
| Real buildings | E11 retrodiction, E13 exchange | briefs derived from IFC models; export to IFC and re-import | hit rate of the as-built class; round-trip graph equality | designed, not run |
| Architects | E12 designer study | pairwise choices and odd-one-out triads on options of one brief | agreement of choices with scores and with class boundaries | designed, not run; needs ethics approval |

*Fault injection.* Seven faults cover the three groups of checks: a room pushed 50 mm into its neighbour
(geometry); a shaft cut to half its height and a layout moved out of its envelope (hard constraints); and
a room moved 1 mm off a required contact, a room narrowed to 75 % of its width, a room grown 30 % into
free space, and a room slid along its corridor until the shared wall is shorter than a door with its jambs
(brief). The control moves a room 1 mm off a contact that nobody required, where the move has no other
effect. It must pass, since a verifier that rejects everything would also score 100 % on the faults. The
sample is every verified placement of seeds 0 and 1 of the main comparison, from all generators and
briefs, and a fault is applied wherever the placement has the feature it needs.

*Metamorphic relations.* We translated each placement, mirrored it in x and in y, rotated it by 90°,
reordered the list of spaces, and swapped two identical spaces. Under each relation the verdict, the
topology class and every score except `envelope_fit` must equal those of the original. Translation and
rotation apply only where the brief has no envelope or a square one. Two spaces count as identical when
they have the same programme, size, tolerance, wishes, required contacts and marked doors.

*Generator comparison.* The main comparison ran all four generators on the 14 briefs with seeds 0 to 4 at
the benchmark budgets and recorded every option, including those that failed and the checks they failed.
A generator that declines a brief with a stated reason is recorded as declining. On planted briefs the
measure is *solved*: at least one option of the call passes the nine checks. Reproducibility was measured
by repeating the comparison, twice in a deterministic mode that gives CP-SAT one worker and a
deterministic time limit, and three times in default mode.

### 5.4 Assumptions

Three assumptions bound the conclusions. We assume that the geometry kernel is the reference for what
counts as a shared face, and we test that assumption only through agreement with an integer pre-verifier
that shares no code with the kernel; the kernel differential E1c is designed and not run. We assume that
briefs written by the authors may favour the authors' generators, and we counter it with planted briefs
produced by a program. We assume that a solved planted brief measures completeness and not quality, since
the planted solution is one of many and has no claim to be the best.

### 5.5 Statistics, hardware and data

Proportions carry Wilson 95 % intervals [104]. Means carry the standard deviation over seeds.
Generators and ablations are compared with paired Wilcoxon signed-rank tests [105] on the 70
cells formed by brief and seed, and no mean is taken across briefs of different sizes, so every table is
per brief. All runs used one Apple M3 Pro with 11 cores and 18 GB of memory under macOS 14.1, with Python
3.11.9, topologicpy 0.9.71, topologic_core 8.0.0, OR-Tools 9.15 and networkx 3.6. Timed runs ran alone;
runs that only verify saved placements used six worker processes. The code was frozen and tagged before
the runs, and every record carries its commit. Two definitions in the validation harness were corrected
after a first run, as Section 6.1 reports, and both runs are kept in the data. Each record is a triple of
brief, candidate placement and verdict with the failed checks named, and failed candidates are kept; the
briefs, placements, records and analysis scripts are in the project repository [AUTHOR: archive DOI].

## 6. Results

The results follow the questions: the verifier (6.1), the generators on hand-written briefs (6.2) and on
planted briefs (6.3), the ablations and reproducibility (6.4), the declined formulations (6.5), and the
scores (6.6).

### 6.1 The verifier rejects every injected fault and accepts every control (RQ1)

All 2,517 faulty placements were rejected and all 321 controls were accepted (Table 11). The 950 geometric
and hard-constraint faults give a Wilson interval of 99.6 to 100 % for the rejection rate, and the 1,567
faults against the brief give 99.8 to 100 %. Each fault failed the check that names it. An overlap failed
all five build checks on all 424 placements. A lost required contact failed `required_contacts` on all
408, a room outside its band failed `bands` on all 848, and a slid room failed `doors` on all 311. The
two faults that the pilot verifier had let through, a room grown out of its band and a room 1 mm off a
required contact, were rejected on every placement. The adjacency score, by contrast, fell below 1 for
the lost contact and stayed at 1 for all 424 rooms grown out of band and all 315 layouts outside their
envelope.

**Table 11.** Fault injection on 424 verified placements. The pilot used the seven-check verifier on 70
placements.

| Fault | Kind | Placements | Rejected (Wilson 95 %) | Check that names the fault | Adjacency < 1 |
|---|---|---|---|---|---|
| Room pushed 50 mm into a neighbour | geometry | 424 | 424 (99.1–100 %) | `built`, `no_slivers` | 297 |
| Shaft at half height | hard constraint | 211 | 211 (98.2–100 %) | `constraints` | 176 |
| Layout out of envelope | hard constraint | 315 | 315 (98.8–100 %) | `constraints` | 0 |
| Room 1 mm off a required contact | brief | 408 | 408 (99.1–100 %) | `required_contacts` | 408 |
| Room narrowed to 75 % | brief | 424 | 424 (99.1–100 %) | `bands` | 107 |
| Room grown 30 % | brief | 424 | 424 (99.1–100 %) | `bands` | 0 |
| Room slid below door width | brief | 311 | 311 (98.8–100 %) | `doors` | 0 |
| Room 1 mm off an unrequired contact | control | 321 | 0 (0.0–1.2 %) | none | 0 |
| Pilot, geometry and hard constraint | | 13 | 13 | | |
| Pilot, brief | | 21 | 4 | | |

Some faults against the brief also failed the build, and correctly. On 21 placements the room moved off
its required contact, and on 11 the narrowed room, had been joined to the rest of the plan only through
that wall. The cells then no longer formed one group through shared faces, which the `built` check
rejects, and every other check failed with it.

The verdict, the topology class and the scores were unchanged under all six relations (Table 12).
Mirroring, reordering and swapping were tested on 329 to 424 placements each, and translation and rotation
on the 109 placements without a constraining envelope. No relation changed any verdict, class or score.

**Table 12.** Metamorphic relations. Each cell: placements for which the quantity is unchanged over
placements tested.

| Relation | Verdict | Topology class | Scores |
|---|---|---|---|
| Translation | 109/109 | 109/109 | 109/109 |
| Mirror in x | 424/424 | 424/424 | 424/424 |
| Mirror in y | 424/424 | 424/424 | 424/424 |
| Rotation by 90° | 109/109 | 109/109 | 109/109 |
| Reordered space list | 424/424 | 424/424 | 424/424 |
| Swap of identical spaces | 329/329 | 329/329 | 329/329 |

Both tables come from a second run, after the first exposed two errors in our test definitions and none in
the verifier. In the first run the control was rejected on 81 of 364 placements. Every rejection was
correct: the 1 mm move had also pushed the room out of the envelope (66 placements), left a door wall 1 mm
short (18), or taken the room off its only corridor (10). The swap relation failed on 87 of 359
placements, all of them swaps of two rooms of equal size of which only one had a required neighbour; in
the clinic brief two consulting rooms are the same size and only one must touch the treatment room. The
swap broke a required contact and the verifier rejected it. We restricted the control to moves with no
side effect and the swap to rooms with the same required contacts, and reran both experiments. In both
cases the verifier found a fault that the test author had introduced by accident.

The integer pre-verifier agreed with the kernel verifier on 6,235 of 6,237 placements, and it never
rejected a placement that the kernel accepted (Table 13). The two disagreements were placements that the
pre-verifier accepted and the kernel rejected, each costing one wasted build. In one the kernel build
failed outright on a placement that built correctly in a fresh process, an intermittent kernel fault that
Section 7 returns to. In the other the kernel failed the `doors` check alone, and we have not traced the
cause. On the solver cross-check, CP-SAT and Z3 enumerated identical sets of 16 and 64 feasible
assignments on briefs of three and four rooms, each solver running to exhaustion, and both proved a
contradictory brief infeasible.

**Table 13.** Pre-verifier against kernel verifier on every placement of the experiments.

| Source | Placements | Both accept | Both reject | Pre-verifier accepts, kernel rejects | Pre-verifier rejects, kernel accepts |
|---|---|---|---|---|---|
| Generator options (main comparison) | 1,156 | 1,057 | 97 | 2 | 0 |
| Faults and control | 2,838 | 321 | 2,517 | 0 | 0 |
| Unmodified originals | 424 | 424 | 0 | 0 | 0 |
| Metamorphic transforms | 1,819 | 1,819 | 0 | 0 | 0 |
| All | 6,237 | 3,621 | 2,614 | 2 | 0 |

### 6.2 On hand-written briefs the constraint model is reliable and the beam is fast (RQ2)

On the three core briefs both search generators met every required contact with almost no size deviation,
and the treemap met none (Table 14). The beam and CP-SAT each verified eight of eight options on every
seed, at adjacency 1.000 and deviation at most 0.001. The treemap returned one tiling per call, and none
passed. The dual verified everything it returned, and every one of its options was a topology class of its
own (Fig. 8).

**Table 14.** Core briefs, mean ± SD over five seeds.

| Brief | Generator | Verified / options | Deviation | Topology classes | Generation (s) | Realise and verify (s) |
|---|---|---|---|---|---|---|
| three_rooms | treemap | 0.0 / 1.0 | – | 0.0 | 0.00 | 0.12 ± 0.02 |
| three_rooms | beam | 8.0 / 8.0 | 0.000 | 3.0 ± 0.0 | 0.05 ± 0.04 | 0.85 ± 0.02 |
| three_rooms | cpsat | 8.0 / 8.0 | 0.000 | 3.6 ± 0.5 | 0.16 ± 0.02 | 0.61 ± 0.02 |
| three_rooms | dual | 1.0 / 1.0 | 0.031 | 1.0 ± 0.0 | 19.48 ± 1.18 | 0.11 ± 0.05 |
| eight_rooms_corridor | treemap | 0.0 / 1.0 | – | 0.0 | 0.00 | 0.38 ± 0.00 |
| eight_rooms_corridor | beam | 8.0 / 8.0 | 0.001 ± 0.001 | 4.0 ± 0.7 | 0.35 ± 0.03 | 3.39 ± 0.03 |
| eight_rooms_corridor | cpsat | 8.0 / 8.0 | 0.000 | 5.0 ± 0.7 | 13.82 ± 2.73 | 3.42 ± 0.15 |
| eight_rooms_corridor | dual | 7.4 ± 0.5 / 7.4 ± 0.5 | 0.013 ± 0.003 | 7.4 ± 0.5 | 19.84 ± 2.95 | 2.39 ± 0.82 |
| two_levels_stair | beam | 8.0 / 8.0 | 0.000 | 7.4 ± 0.9 | 0.72 ± 0.07 | 6.40 ± 0.27 |
| two_levels_stair | cpsat | 8.0 / 8.0 | 0.000 | 7.8 ± 0.4 | 11.52 ± 0.93 | 4.50 ± 0.09 |

> **[FIGURE 8 to supply]** *Options of one brief differ in which walls are shared and not merely in
> coordinates.* Three verified options per generator on `eight_rooms_corridor` (beam, CP-SAT, dual) in
> plan, rooms coloured by programme, shared walls drawn heavy and required contacts marked, with the
> topology class of each option labelled; the treemap tiling beside them with the rooms out of band
> hatched. Source: the option explorer of the Field Guide, section 3, regenerated from
> `bench/paper/placements/`.

Across all 14 briefs CP-SAT verified nearly everything it returned and the beam returned more and lost
some (Table 15). CP-SAT returned 499 options over the 70 calls and 498 passed the nine checks; it
returned fewer than eight per call on the larger briefs because the 20 s budget ended first; Fig. 9 shows one of its
options on the largest brief. The beam returned eight options on every call, 560 in all, and 502 passed (89.6 %). Of its 58 failures, 34 were on
the school with an L-shaped corridor chain, where it verified 6 of 40. None of the treemap's 40 tilings
passed, each failing `bands` or `required_contacts`. The dual ran on four of the eight single-level
briefs, where all 57 of its options passed. It declined the other four with a stated reason: on three the
rooms cannot tile a rectangle within their tolerance, and on one a wished contact encloses a room.

**Table 15.** Main comparison on 14 briefs, five seeds. Each cell: verified options / options returned ·
mean topology classes per call · mean generation time. "–": the generator declines the brief.

| Brief | Spaces | Levels | `treemap` | `beam` | `cpsat` | `dual` |
|---|---|---|---|---|---|---|
| three_rooms | 3 | 1 | 0/5 | 40/40 · 3.0 · 0.1 s | 40/40 · 3.6 · 0.2 s | 5/5 · 1.0 · 19.5 s |
| house_ground | 7 | 1 | 0/5 | 31/40 · 4.0 · 0.2 s | 40/40 · 2.8 · 2.5 s | – |
| eight_rooms_corridor | 9 | 1 | 0/5 | 40/40 · 4.0 · 0.3 s | 40/40 · 5.0 · 13.8 s | 37/37 · 7.4 · 19.8 s |
| gallery_rich | 9 | 1 | 0/5 | 33/40 · 3.6 · 0.4 s | 35/35 · 3.2 · 21.3 s | – |
| clinic | 11 | 1 | 0/5 | 40/40 · 2.8 · 0.5 s | 35/35 · 7.0 · 21.3 s | 1/1 · 1.0 · 4.8 s |
| two_levels_stair | 12 | 2 | – | 40/40 · 7.4 · 0.7 s | 40/40 · 7.8 · 11.5 s | – |
| school_l_corridor | 14 | 1 | 0/5 | 6/40 · 1.0 · 2.1 s | 30/30 · 6.0 · 19.1 s | – |
| school_wing | 14 | 2 | – | 40/40 · 7.2 · 1.1 s | 40/40 · 8.0 · 15.6 s | – |
| apartments_four_levels | 14 | 4 | – | 33/40 · 6.6 · 1.9 s | 40/40 · 2.0 · 5.2 s | – |
| hotel_floor | 15 | 1 | 0/5 | 40/40 · 2.2 · 0.9 s | 35/35 · 7.0 · 21.5 s | 14/14 · 2.8 · 20.7 s |
| three_levels_core | 15 | 3 | – | 40/40 · 8.0 · 1.6 s | 40/40 · 7.8 · 12.7 s | – |
| office_30 | 30 | 1 | 0/5 | 40/40 · 2.2 · 3.6 s | 25/25 · 5.0 · 17.3 s | – |
| small_hospital | 51 | 2 | – | 40/40 · 7.0 · 6.0 s | 29/30 · 5.8 · 19.1 s | – |
| school_three_levels | 64 | 3 | – | 39/40 · 7.8 · 24.0 s | 29/29 · 5.8 · 20.6 s | – |

Options are not topologies, and the count of classes shows where each generator repeats itself. On
single-corridor briefs with repeated rooms the beam's eight options fell into two or three classes: 2.2 on
the hotel floor, 2.8 on the clinic and 2.2 on the 30-room office. CP-SAT's blocking clauses gave 7.0, 7.0
and 5.0 classes on the same briefs from fewer options. The order reverses where levels multiply the
choices: on the four-level apartments the beam returned 6.6 classes and CP-SAT 2.0, and on the hospital
and the three-level school the beam returned 7.0 and 7.8 against 5.8. Every option of the dual was a new
class wherever it ran, as its construction requires, which supports H2b per option; per call it returned
fewer classes than CP-SAT on three of its four briefs because it returned fewer options.

> **[FIGURE 9 to supply]** *A verified multi-level option: stairs and lifts are single cells through the
> levels they serve, and every room reaches a corridor through a door.* One option of
> `school_three_levels` (64 spaces, three levels) or `small_hospital`: an exploded axonometric of the
> levels with cells coloured by programme, the shafts continuous, doors as openings in shared faces, and
> beside it the door graph with the routes from the top level to the ground marked. Source: GLB export of
> a saved CP-SAT or beam option; the level-by-level door view of the Field Guide, section 4, is the plan
> version.

The paired comparison separates the two search generators on reliability and on time, and less clearly on
variety (Table 16). CP-SAT had the higher verified share in 11 cells and the beam in one (p = 0.004), and
CP-SAT's deviation from nominal sizes was lower in 28 cells against 10 (p = 0.002). The beam was faster in
65 of 70 cells (p < 0.001), by a factor of 3 to 50 on the briefs of up to 51 spaces. CP-SAT returned more
topology classes in 34 cells and the beam in 21, a difference the test does not confirm (p = 0.080).

**Table 16.** Beam against CP-SAT on the 70 paired cells of brief and seed.

| Measure | Beam higher | CP-SAT higher | Equal | Wilcoxon p |
|---|---|---|---|---|
| Verified share | 1 | 11 | 58 | 0.004 |
| Adjacency | 0 | 5 | 65 | 0.025 |
| Deviation (lower is better) | 28 | 10 | 32 | 0.002 |
| Topology classes | 21 | 34 | 15 | 0.080 |
| Generation time | 65 | 5 | 0 | < 0.001 |

Realisation and verification dominate the total time from about ten spaces up (Table 17, Fig. 10). The
beam's generation time grew from 0.05 s at 3 spaces to 24 s at 64, and the time to realise and verify its
eight options grew from 0.9 s to 83 s. CP-SAT's generation time is its budget: it stayed between 5 and
22 s from nine spaces up. Its realisation time was lower than the beam's on the largest briefs only
because it returned fewer options to build.

**Table 17.** Scaling: generation time and time to realise and verify, mean ± SD over five seeds, in
seconds.

| Brief | Spaces | Beam, generation | Beam, realise and verify | CP-SAT, generation | CP-SAT, realise and verify |
|---|---|---|---|---|---|
| three_rooms | 3 | 0.05 ± 0.04 | 0.85 ± 0.02 | 0.16 ± 0.02 | 0.61 ± 0.02 |
| house_ground | 7 | 0.22 ± 0.02 | 3.12 ± 0.05 | 2.47 ± 0.15 | 3.21 ± 0.06 |
| eight_rooms_corridor | 9 | 0.35 ± 0.03 | 3.39 ± 0.03 | 13.82 ± 2.73 | 3.42 ± 0.15 |
| gallery_rich | 9 | 0.42 ± 0.02 | 4.65 ± 0.12 | 21.26 ± 0.02 | 3.99 ± 0.07 |
| clinic | 11 | 0.52 ± 0.03 | 5.76 ± 0.15 | 21.33 ± 0.02 | 5.00 ± 0.16 |
| two_levels_stair | 12 | 0.72 ± 0.07 | 6.40 ± 0.27 | 11.52 ± 0.93 | 4.50 ± 0.09 |
| school_l_corridor | 14 | 2.05 ± 0.14 | 7.49 ± 0.13 | 19.07 ± 0.03 | 5.93 ± 0.30 |
| school_wing | 14 | 1.07 ± 0.09 | 8.05 ± 0.09 | 15.61 ± 1.77 | 5.48 ± 0.29 |
| apartments_four_levels | 14 | 1.85 ± 0.30 | 8.26 ± 0.18 | 5.23 ± 2.20 | 8.21 ± 0.26 |
| hotel_floor | 15 | 0.94 ± 0.05 | 8.41 ± 0.13 | 21.55 ± 0.02 | 7.19 ± 0.20 |
| three_levels_core | 15 | 1.57 ± 0.06 | 9.49 ± 0.47 | 12.72 ± 2.60 | 6.61 ± 0.38 |
| office_30 | 30 | 3.63 ± 0.50 | 20.67 ± 0.33 | 17.34 ± 5.31 | 11.43 ± 4.89 |
| small_hospital | 51 | 5.99 ± 0.26 | 51.31 ± 11.56 | 19.10 ± 0.04 | 22.42 ± 4.65 |
| school_three_levels | 64 | 24.03 ± 1.49 | 82.67 ± 19.46 | 20.61 ± 1.05 | 41.50 ± 8.09 |

![Fig. 10](../bench/paper/figures/e3_scaling.png)

**Fig. 10.** Generation time is flat for CP-SAT at its 20 s budget and grows for the beam, while
realisation and verification grow with the number of spaces for every generator and exceed generation
from about ten spaces. Mean of five seeds per brief; log scales.

### 6.3 On planted briefs the constraint model solves every one and the beam solves half (RQ2)

CP-SAT returned a verified option on 520 of 520 planted briefs, across every swept value, including 64
rooms on one corridor and three levels (Table 18, Fig. 11). Each cell of 20 has a Wilson interval of 84 to
100 %. The beam solved 193 of 240 briefs in family A. Its rate fell with the number of rooms, from 20 of
20 at n = 4 to 9 of 20 at n = 16, and with the share of contacts required, from 19 of 20 at ρ = 0.25 to 6
of 20 at ρ = 1.0. It did not change with tolerance or with slicing. In family B the beam solved 69 of 240
one-level briefs and none of the 40 briefs on two or three levels, and no swept parameter, including the
frontage ratio, moved that rate outside the intervals of its neighbours. The dual solved all 143 family A
briefs it accepted and declined the other 97, most of them at 12 rooms or more, at tolerances of 5 % or
less and at high ρ; it declined all of family B. The treemap solved 1 of 240.

**Table 18.** Planted briefs solved (at least one verified option) of 20 per sweep point. Base points:
family A, n = 9, t = 0.10, ρ = 0.5, slicing; family B, 16 rooms, t = 0.10, frontage 0.75, straight
corridor, one level. For `dual`: solved / accepted.

| Family | Sweep point | `treemap` | `beam` | `cpsat` | `dual` |
|---|---|---|---|---|---|
| A | n = 4 | 1 | 20 | 20 | 20/20 |
| A | n = 6 | 0 | 20 | 20 | 20/20 |
| A | n = 9 (base) | 0 | 19 | 20 | 20/20 |
| A | n = 12 | 0 | 14 | 20 | 2/2 |
| A | n = 16 | 0 | 9 | 20 | 1/1 |
| A | t = 0.02 | 0 | 19 | 20 | 1/1 |
| A | t = 0.05 | 0 | 19 | 20 | 6/6 |
| A | t = 0.20 | 0 | 19 | 20 | 20/20 |
| A | ρ = 0.25 | 0 | 19 | 20 | 20/20 |
| A | ρ = 0.75 | 0 | 10 | 20 | 7/7 |
| A | ρ = 1.0 | 0 | 6 | 20 | 12/12 |
| A | non-slicing | 0 | 19 | 20 | 14/14 |
| B | 8 rooms | | 3 | 20 | 0/0 |
| B | 16 rooms (base) | | 6 | 20 | 0/0 |
| B | 24 rooms | | 3 | 20 | 0/0 |
| B | 32 rooms | | 5 | 20 | 0/0 |
| B | 48 rooms | | 7 | 20 | 0/0 |
| B | 64 rooms | | 6 | 20 | 0/0 |
| B | t = 0.05 | | 7 | 20 | 0/0 |
| B | t = 0.20 | | 6 | 20 | 0/0 |
| B | frontage 0.6 | | 8 | 20 | 0/0 |
| B | frontage 0.85 | | 4 | 20 | 0/0 |
| B | frontage 0.95 | | 6 | 20 | 0/0 |
| B | L-shaped corridor | | 8 | 20 | 0/0 |
| B | 2 levels | | 0 | 20 | 0/0 |
| B | 3 levels | | 0 | 20 | 0/0 |
| | Total | 1/240 | 262/520 | 520/520 | 143/143 |

![Fig. 11](../bench/paper/figures/e9_success.png)

**Fig. 11.** CP-SAT solves every planted brief at every swept value; the beam's rate falls with the number
of rooms and the share of required contacts in family A and stays near three in ten in one-level family B.
Bands are Wilson 95 % intervals over 20 seeds.

The planted briefs also show the price of completeness (Table 19). CP-SAT's generation time on family B
rose from 1.5 s at 8 rooms to 19 s at 32, 62 s at 48 and 144 s at 64, which is seven times its nominal
budget; the time includes the beam run that supplies the hint. The beam's own time on the same briefs
reached 284 s at 64 rooms. In family A, which has no corridor, CP-SAT used its whole budget from six rooms
up while the beam took about one second or less.

**Table 19.** Generation time on planted briefs, mean ± SD over 20 seeds, in seconds.

| Family | Sweep point | `beam` | `cpsat` | `dual` |
|---|---|---|---|---|
| A | n = 4 | 0.1 ± 0.0 | 0.5 ± 0.1 | 19.3 ± 5.3 |
| A | n = 6 | 0.1 ± 0.0 | 19.7 ± 2.7 | 20.0 ± 2.6 |
| A | n = 12 | 0.4 ± 0.1 | 21.3 ± 0.1 | 20.0 ± 0.0 |
| A | n = 16 | 0.9 ± 0.3 | 21.5 ± 0.2 | 20.0 ± 0.0 |
| B | 8 rooms | 1.2 ± 0.6 | 1.5 ± 0.6 | – |
| B | 24 rooms | 17.7 ± 2.9 | 11.6 ± 1.5 | – |
| B | 32 rooms | 32.3 ± 1.5 | 19.1 ± 0.7 | – |
| B | 48 rooms | 114.5 ± 12.1 | 61.5 ± 4.8 | – |
| B | 64 rooms | 283.8 ± 18.2 | 144.0 ± 8.2 | – |

The planted topology class was rarely among the verified options: 24 times for CP-SAT in 520 briefs, of
which 15 were at ρ = 1.0, and 13 times for the beam, of which 11 were at n = 4. Planted rooms all differ
in size, and the class labels each room by its size, so recovering the class means recovering the very
room in the very place with the same incidental contacts. Where the brief pins the plan down it happens,
and elsewhere almost never. A looser class that ignores room size was tried on 32 small briefs and
recovered 2, so it was not adopted. *Solved* is the result of this experiment; recall of topology classes
needs the exhaustive ground truth of E9b.

### 6.4 The warm start carries the constraint model to the largest briefs

Without the beam's hint CP-SAT lost the two largest briefs (Table 20). Over five seeds its verified
options fell from 29 to 1 on the 51-space hospital and from 29 to 2 on the 64-space school. On the twelve
smaller briefs the hint changed the count of verified options by at most ten in either direction, and on
two of them, the 30-room office and the L-corridor school, CP-SAT returned more options without it (35
against 25 and 35 against 30). The pooled test on verified options (p = 0.046) mixes these opposite
effects, so the per-brief counts are the result. Removing the beam's re-dimensioning pass cut its
generation time in all 70 cells, by about a third. It raised deviation in 11 cells and lowered it in none
(p = 0.003), and it changed the number of verified options in two cells, in opposite directions.

**Table 20.** Ablations against the main comparison, verified options / options returned over five seeds.
Briefs not listed changed by at most one option under either ablation.

| Brief | Spaces | `beam` | `beam`, no re-dimensioning | `cpsat` | `cpsat`, no warm start |
|---|---|---|---|---|---|
| gallery_rich | 9 | 33/40 | 31/40 | 35/35 | 35/35 |
| school_l_corridor | 14 | 6/40 | 6/40 | 30/30 | 35/35 |
| school_wing | 14 | 40/40 | 40/40 | 40/40 | 36/36 |
| office_30 | 30 | 40/40 | 40/40 | 25/25 | 35/35 |
| small_hospital | 51 | 40/40 | 40/40 | 29/30 | 1/1 |
| school_three_levels | 64 | 39/40 | 40/40 | 29/29 | 2/2 |

Reproducibility depends on the generator and the mode (Table 21). The beam and the treemap returned
identical placements in every repeated call. CP-SAT in deterministic mode repeated exactly in all 25 calls
that returned options; three of its 28 calls returned none, on the 30-room office for both seeds and the
hospital for one, where default mode had returned options in every call of the main comparison. CP-SAT in
default mode never repeated, and two runs shared 8 % of their options on average. The dual repeated in 3
of 7 deterministic calls, because the deterministic setting does not reach its internal sizing solves.

**Table 21.** Repeated runs: calls returning identical ordered placements, and the mean smallest Jaccard
overlap between the option sets of two runs.

| Mode | Generator | Identical calls (Wilson 95 %) | Overlap |
|---|---|---|---|
| Deterministic, 2 runs | `treemap` | 16/16 (81–100 %) | 1.00 |
| Deterministic, 2 runs | `beam` | 28/28 (88–100 %) | 1.00 |
| Deterministic, 2 runs | `cpsat` | 25/25 (87–100 %) | 1.00 |
| Deterministic, 2 runs | `dual` | 3/7 (16–75 %) | 0.55 |
| Default, 3 runs | `treemap` | 8/8 (68–100 %) | 1.00 |
| Default, 3 runs | `beam` | 14/14 (78–100 %) | 1.00 |
| Default, 3 runs | `cpsat` | 0/14 (0–22 %) | 0.08 |
| Default, 3 runs | `dual` | 2/4 (15–85 %) | 0.58 |

### 6.5 Two declined formulations: sequence pairs and learned move scorers

Two formulations that the analysis ranked highly were built and measured during development, and both
fell short of the beam. These measurements predate the code freeze and the two brief-level checks, so
they used the seven-check verifier; we report them as the evidence behind the selection and not as part
of the frozen benchmark.

The sequence pair lost required contacts under compaction, as H2c predicts. The generator encoded each
level as two orderings [39], evaluated a candidate by bottom-left packing in O(n log n)
[106], and annealed swaps, rotations and corridor lengths [107] against a cost of
contact distance, access distance, envelope overrun, perimeter and dead area. On a synthetic level of 60
rooms the beam returned eight of eight legal options in 5.4 s and the annealer returned none in 63 s. The
cause was isolated by repacking layouts that already worked: taking a verified beam layout, reading its
two orderings and packing them again moved 0 of 9 spaces on the eight-room corridor brief, 1 of 15 on the
hotel floor, 3 of 11 on the clinic and 6 of 7 on the house, and every space that moved lost a contact. The
loss was largest on the brief with the most room-to-room wishes and not on the corridor briefs.

The learned scorers did not exceed the hand-written score at equal width. A linear scorer and a two-layer
relational graph network [108] replaced the beam's score at width 8, trained by pairwise
ranking on labels from the hand-tuned beam over 50 teacher briefs, and were compared on 20 held-out
synthetic briefs of 10 to 30 spaces and one to three levels (Table 22). The linear scorer verified
slightly more options than the hand-written score and met fewer required contacts. The graph network
verified 2.00 of 8 options. Its options on multi-level briefs lacked shaft-to-corridor and
room-to-corridor contacts, so they failed the door check; on a single-level brief it verified eight of
eight.

**Table 22.** Learned move scorers against the hand-written beam score on 20 held-out briefs (development
record, seven-check verifier). Means per brief.

| Scorer | Beam width | Verified options of 8 | Adjacency | Deviation | Generation (s) |
|---|---|---|---|---|---|
| Hand-written | 16 | 7.05 | 0.999 | 0.010 | 1.81 |
| Hand-written | 8 | 7.05 | 0.948 | 0.059 | 0.92 |
| Linear, learned | 8 | 7.20 | 0.875 | 0.104 | 1.27 |
| Graph network, learned | 8 | 2.00 | 0.250 | 0.751 | 1.99 |

### 6.6 Three scores never separate verified options, and most contacts are unrequested (RQ3)

Adjacency and the vertical score took the same value on every verified option of every call, and daylight
varied in 4 of 143 calls (Table 23, Fig. 12). Compactness varied in 138 of the 143 calls with more than
one verified option. Deviation, circulation and stacking varied in 22 to 42 % of the calls of the beam and
CP-SAT. Rounded to four decimals, 267 of the beam's 502 verified options and 347 of CP-SAT's 498 had a
score vector that no other option of the same call shared, and in five calls all options had one vector.

**Table 23.** Calls in which a score varies across the verified options / calls with more than one
verified option, and the largest range seen in any call.

| Generator | Adjacency | Deviation | Compactness | Circulation | Stacking | Vertical | Envelope fit | Daylight |
|---|---|---|---|---|---|---|---|---|
| `beam` | 0/64 | 18/64, 0.03 | 60/64, 0.22 | 18/64, 0.08 | 27/64, 0.26 | 0/64 | 11/64, 0.04 | 0/64 |
| `cpsat` | 0/69 | 19/69, 0.07 | 68/69, 0.17 | 19/69, 0.35 | 15/69, 0.13 | 0/69 | 15/69, 0.01 | 4/69, 0.17 |
| `dual` | 0/10 | 10/10, 0.03 | 10/10, 0.04 | 10/10, 0.05 | 0/10 | 0/10 | 5/10, 0.02 | 0/10 |

![Fig. 12](../bench/paper/figures/e10_spread.png)

**Fig. 12.** Compactness is the only score with a wide range across the options of one call for all three
generators; adjacency, vertical and daylight have none. Each box is the distribution over calls of the
largest minus the smallest score.

Verified options contain many shared walls that the brief did not request, and their number grows with the
brief (Table 24). On the nine-space corridor brief an option had 14 touching pairs, of which 9 were
required and 5 were room-to-room pairs nobody requested. On the 64-space school an option had 190 touching
pairs, 75 required and about 105 unrequested room-to-room pairs. Summed over all verified options,
unrequested room-to-room contacts outnumbered required room-to-room contacts by 10,739 to 1,056 for the
beam and 8,107 to 967 for CP-SAT (Table 25). No check tests these contacts and no score counts them.

**Table 24.** Contacts per verified option, mean: touching pairs · required pairs · room-to-room pairs
that nobody requested.

| Brief | Spaces | `beam` | `cpsat` | `dual` |
|---|---|---|---|---|
| three_rooms | 3 | 2 · 2 · 0.2 | 3 · 2 · 0.7 | 3 · 2 · 1.0 |
| house_ground | 7 | 10 · 9 · 1.4 | 11 · 9 · 2.0 | |
| eight_rooms_corridor | 9 | 14 · 9 · 5.0 | 14 · 9 · 5.0 | 14 · 9 · 5.0 |
| gallery_rich | 9 | 15 · 13 · 2.0 | 14 · 13 · 1.2 | |
| clinic | 11 | 19 · 13 · 5.6 | 18 · 13 · 5.4 | 18 · 13 · 5.0 |
| two_levels_stair | 12 | 24 · 12 · 7.3 | 23 · 12 · 6.8 | |
| school_l_corridor | 14 | 25 · 2 · 9.3 | 24 · 2 · 8.4 | |
| school_wing | 14 | 32 · 14 · 12.3 | 28 · 14 · 9.2 | |
| apartments_four_levels | 14 | 32 · 16 · 7.8 | 35 · 16 · 10.0 | |
| hotel_floor | 15 | 26 · 15 · 8.9 | 24 · 15 · 7.2 | 26 · 15 · 8.6 |
| three_levels_core | 15 | 33 · 17 · 8.9 | 32 · 17 · 10.5 | |
| office_30 | 30 | 57 · 29 · 26.0 | 48 · 29 · 17.8 | |
| small_hospital | 51 | 141 · 57 · 78.3 | 138 · 57 · 73.3 | |
| school_three_levels | 64 | 190 · 75 · 108.0 | 190 · 75 · 104.9 | |

**Table 25.** Unrequested contacts by programme pair, summed over all verified options, with the required
contacts of the same pair in brackets.

| Programme pair | `beam` (502 options) | `cpsat` (498 options) | `dual` (57 options) |
|---|---|---|---|
| room–room | 10,739 (1,056) | 8,107 (967) | 315 (50) |
| room–stair | 411 (0) | 533 (0) | 22 (0) |
| lift–room | 457 (40) | 375 (35) | 12 (14) |
| corridor–room | 209 (8,256) | 540 (6,766) | 0 (474) |
| corridor–corridor | 349 (46) | 367 (55) | 0 (0) |
| lift–stair | 208 (0) | 85 (0) | 0 (0) |
| stair–stair | 79 (0) | 37 (0) | 0 (0) |

These results converge on one statement per question. The verifier rejected every one of 2,517 injected
faults, accepted every control and was invariant under six relations. CP-SAT solved 520 of 520 planted
briefs and the beam 262, in 3 to 50 times less time on the hand-written briefs of up to 51 spaces. Three
of eight scores carried no information among verified options.

## 7. Discussion

A tolerant multi-level brief can be assembled into a cell complex whose required contacts, bands and
access are read back from the geometry, and the verifier that reads them rejected every violation we
constructed and no valid placement. Of the selected formulations, the exact constraint model returned a
verified option for every brief known to have one, the beam search did so for half and in a fraction of
the time, and the dual enumerator solved every brief it accepted and declined seven in ten. Adjacency,
vertical connectivity and daylight do not distinguish verified options. H1a, H1b and H2a survived the
tests designed to refute them; H2b holds per option and not per call; H2c is supported by a development
measurement; H3 is refuted for three scores and holds for compactness.

### 7.1 Why the results came out this way

Exactness held because it was never asked of a generator. Coordinates are integers, a contact exists only
by equality, and the kernel's tolerance is not a healing distance (Table 4), so a near-miss fails loudly
and does not pass quietly. The verifier's faithfulness has a different cause, which is where it reads its
requirements. The seven-check verifier compared a placement with intent derived from that placement and
passed 17 of 21 faults against the brief. The two added checks read the brief, and the same kinds of fault
were then rejected 1,567 times in 1,567. The adjacency score saw one of the four kinds of brief fault,
which shows that a score computed on the output cannot stand in for a check against the input. The two
corrections to our own tests support the same reading from the other side: in both, the verifier rejected
placements that we had believed valid, and it was right.

The generators differ because one enforces the brief and the other scores it. CP-SAT makes each required
contact a constraint, so any placement it returns meets the brief unless the model is wrong, and the Z3
cross-check and 498 verified options of 499 indicate that it is not. The beam commits to one attachment at
a time and cannot revise an early choice, so its success falls as more contacts are required and as rooms
multiply, which is the pattern in family A. It works on corridor briefs because attaching rooms to a
growing corridor satisfies access by the order of moves, and it fails where corridor frontage runs out,
which the chained-corridor school shows. Its low rate on planted corridor briefs is not explained by any
parameter we swept, and it contrasts with 79 of 80 verified options on the hand-written hospital and
school. Either the planted corridor briefs are harder in a way the hand-written briefs are not, or the
beam's corridor heuristics were fitted to the hand-written briefs. We cannot separate the two with the
present data, and the second reading is the reason planted briefs belong in an evaluation of this kind.

The coupling of the two generators is what scales. Alone, the exact model rarely finds a first feasible
placement for 51 or 64 spaces within 20 s; with the beam's placement as a hint it verified 29 options on
each. The pairwise side literals grow quadratically, so the budget and not the formulation decides whether
an option appears. The heuristic is therefore worth keeping even where it is incomplete, as the source of
a starting point for the method that is complete. The cost is visible on planted briefs, where the time
for 64 rooms reached 144 s against a nominal 20 s, and on two mid-size briefs, where the hint reduced the
number of options returned. A budget rule that charges the beam run to the solver's allowance would make
the stated budget true, and we have not yet written it.

The dual's variety and its refusals come from the same place. Its options are distinct topologies because
each is a different edge labelling, and it declines because a dissection leaves no slack: when the rooms
cannot tile a rectangle within ±10 %, no labelling can be sized. A tolerance band and a perfect dissection
pull against each other, which is why the dual accepted every family A brief at t = 0.20 and one of 20 at
t = 0.02. The sequence pair fails for a reason the chip literature never meets. Compaction produces
contact towards an origin, while a brief names which pairs must touch, so repacking a working layout moves
rooms off the walls they share. The learned scorers imitated the beam's scores and not the verifier's
verdicts, from 50 teacher briefs; the graph network's collapse coincides with multi-level briefs, where
its options lacked the contacts that decide whether an option builds.

The scores lose information because the checks absorbed it. Once every required contact is a condition of
being shown, adjacency equals 1 for every option shown, and the same holds for connectivity through doors.
The daylight proxy counts a room as lit when any wall is not fully covered, which almost every room on a
corridor-served plan satisfies. A score that every valid option maximises is a constraint stated twice,
and it cannot rank. What remains is form: compactness, and to a lesser degree deviation, circulation and
stacking. The count of unrequested contacts identifies what the brief format fails to express. An
architect who requires 75 contacts and receives 190 has been given 105 room-to-room adjacencies by
accident. Many are harmless party walls between classrooms; others could be the contacts an architect
rejects first, such as a classroom against a plant room.

### 7.2 Contributions against the gaps

Against G1, SpaceTope is a pipeline from a tolerant brief to a verified multi-level cell complex, with
four generators behind one verifier, released as open source. Its limit is geometric: orthogonal boxes,
one storey height, no structure. Against G2, the validation protocol transfers the oracle methods of
software testing to a layout verifier, and to our knowledge no layout generator has been evaluated with
fault injection, metamorphic relations or planted instances; its limit is that seven fault types do not
span all defects and the kernel is taken as the reference. Against G3, diversity is measured as plan
topology classes under the eight plan symmetries and swaps of identical spaces; the classes ignore
dimensions that an architect may also read as different, and no architect has yet judged them. Against G4,
the benchmark is a scoreboard of triples, brief, candidate and verdict with named failures, on 14 briefs
and two planted families, in which failed candidates are kept; the hand-written briefs are the authors'
own and no external generator has yet been scored on it.

### 7.3 Synthesis with other literature

The results confirm the split between discrete relations and continuous sizes that Michalek and colleagues
introduced [34], and they show that the adjacency-as-equality formulation of Wu and colleagues
[10], written for an integer solver and started from a beam placement, returns verified options on a
51-space hospital and a 64-space three-level school within 20 s. They extend the cores-first rule
[26] from scene generation to exact cell complexes. They qualify the rectangular-dual line
[22, 51]: enumeration is complete for a triangulation and empty when the bands are
tight. They qualify Koenig and Knecht's finding that constructive methods are always valid
[53], since the treemap is valid as a tiling and met the brief on 1 of 240 planted briefs. And
they complement learned generation: reinforcement learning with verifiable rewards
[11, 65, 66] needs a verifier, and the one built here checks shared faces, bands and
routes, where a connectivity reward checks a graph. The representation joins the relational models
[9] to the non-manifold models [4], which is the join whose absence Section 1
identified.

### 7.4 Limitations and threats to validity

*Internal validity.* All runs used one machine, so reproducibility across hardware is untested. CP-SAT
with several workers is not deterministic; deterministic mode makes it repeatable and weaker, losing three
calls that default mode solved. The kernel showed an intermittent fault in long processes, in which a
build fails or a cell's name is read back malformed. It affected 14 generator calls, one option build and
some validation tasks, each of which passed when repeated in a fresh process, and the benchmark now uses
short-lived workers. One disagreement between the pre-verifier and the kernel is unexplained.

*Construct validity.* A contact is a shared face with door overlap, daylight is a proxy, and the ranking
weights are defaults chosen by the developers. The topology class labels rooms by size, so in a planted
brief recovering the planted class means recovering the planted plan. The proxies have not been compared
with simulated daylight, energy demand or egress time.

*External validity.* The briefs are synthetic, the geometry is orthogonal, and no architect has evaluated
the options. Retrodiction from built models, sampled briefs from the four programme families, an external
baseline through the same verifier and a designer study are designed in Table 10 and not run. The
declined-formulation results of Section 6.5 predate the freeze.

*The method analysis.* One coder scored the 41 entries and assigned them to classes, and the search log
has not been published with inclusion rules. The classification was applied after the selection, and the
15 works added later were classified from abstracts. Rule-based assembly is the one class excluded by
argument and not by measurement, so the claim that it cannot keep a named adjacency is untested here. The
analysis supports the selection; it does not support a claim about the field.

*Software.* topologicpy is licensed under LGPL-3.0, while the binary kernel it calls declares no licence
and its upstream source is AGPL-3.0, so a closed build must wait for another back end.

## 8. Conclusions

An architect can hand over a brief with tolerances, contacts and cores and receive several plans that
differ in which walls are shared, each a cell complex whose contacts, sizes, doors and vertical routes
have been read back from the geometry. The nine checks reject a room that is 1 mm away from a wall it was
required to share and a room that is 30 % too large, and they accept the same plan mirrored, rotated or
listed in another order. The practical rule for choosing a generator follows from the measurements. The
beam search answers in about two seconds or less up to 15 spaces and is the first thing to run. The
constraint model is the one to trust when the brief has many required contacts, a chained corridor or
several levels, and it should be started from the beam's result. The dual enumerator is for dense wish
graphs with generous tolerance. A tiling that ignores the brief is not a baseline worth showing to a
client.

For the discipline, the result is a standard of evidence and a place to apply it. A generator of building
layouts should state the test its outputs pass, and should show that the test fails when the brief is
violated. Separating proposal from verification lets any generator, from a beam search to a learned model,
be judged on the same scoreboard, and it gives learning methods a reward that measures whether a building
can be built and not whether it resembles a training set. Fault injection, metamorphic relations and
planted briefs supply the evidence at a cost of a few hours of computation, and they apply to any
generator whose output can be reduced to boxes and contacts. The same argument may extend to other
assembly problems with tolerances and required contacts, such as plant layout and the general arrangement
of ships. Public briefs for schools and clinics are written once and tested against many proposals, and
options that are checked against the brief before they are seen let that comparison start from buildable
arrangements of the requested spaces. [AUTHOR: one sentence on the value of checked early options for
public clients, if a source supports it.]

Five developments follow from the limits. Briefs need affinities, the wish that two spaces be apart or
near, so that the adjacencies now created by accident become something a generator can be held to and a
score can count. The beam search needs a study on planted corridor briefs to establish why it solves three
in ten, and the constraint model needs a budget that includes its warm start. A proposal model trained on
the verifier's verdicts, and not on another generator's scores, is the learning experiment that the failed
scorers point to. Retrodiction from built models would test whether the representation holds real plans,
and a frozen release of briefs, candidates and verdicts with a public scoreboard would let other groups
enter their own generators. A study with practising architects would establish whether the variety that
the topology classes measure is the variety a designer wants to choose from. With those in place, the
brief can become a specification that a building proposal is tested against from its first hour.

---

## CRediT authorship contribution statement

[AUTHOR: roles per author.]

## Declaration of competing interest

[AUTHOR: SpaceTope is dual-licensed by Adventurous Systems; state the author's relation to the company.]

## Data and software availability

The source code, the 14 briefs, the planted-brief generator, every placement and per-option record with
its verdict and failed checks, the analysis scripts and the figures are in the SpaceTope repository under
AGPL-3.0-or-later [AUTHOR: repository URL and archive DOI for the tagged release]. The kernel topologicpy
0.9.71 is LGPL-3.0-or-later; the binary topologic_core 8.0.0 it calls declares no licence and is AGPL-3.0
upstream.

## Declaration of generative AI in the writing process

[AUTHOR: statement in the form Elsevier requires.]

## Acknowledgements

[AUTHOR: funding and acknowledgements.]

## Appendix A. Classification of the surveyed methods

Table A1 lists the 41 entries of the survey of 2026-09-13 under the seven classes of Table 1, with the
coding on which Section 4 rests. Adjacency is coded as hard (a constraint or a fixed relation), cost (a
penalty, a force, a reward or a learned preference) or indirect (a by-product of the mechanism). Contact is
coded as exact, snap (exact only after a snapping or repair step) or none. Tolerance records how a size may
vary, and levels whether the method handles one level or several. The score, from 1 to 5, is suitability
for SpaceTope's need. An entry may bundle related works. Adjacency and contact for the entries marked †
were coded when the entries were reclassified on 2026-12-04; n.c. means not coded.

**Table A1.** The 41 surveyed entries by class.

| Class | Entry | Adjacency | Contact | Tolerance | Levels | Score |
|---|---|---|---|---|---|---|
| 1 | Orthogonal structures with linear-programme sizing [9, 47] | hard | exact | side bounds | one | 4 |
| 1 | Enumeration of rectangular dissections [18] | indirect | exact | sized afterwards | one | 3 |
| 1 | Adjacency graph to dimensioned plan through the dual [19] | hard | exact | sized afterwards | one | 4 |
| 1 | Rectangular duals and regular edge labellings [20, 22, 49, 50, 51] | hard | exact | side bounds | one | 5 |
| 1 | Squared rectangles by electrical-network duality | indirect | exact | rigid | one | 1 |
| 2 | Constrained growth from seeds on a grid [23] | hard | exact, on a grid | area | several | 3 |
| 2 | Cores-first multi-floor growth [26] | hard | exact | area | several | 4 |
| 2 | Rooms attached one by one to a corridor spine [24] | indirect | snap | none | one | 4 |
| 2 | Bin and strip packing heuristics | indirect | snap | none | one | 2 |
| 2 | Beam or tree search over partial assemblies † | cost | exact | side bounds | n.c. | 4 |
| 3 | Split grammars [29] | indirect | exact | relative splits | several | 3 |
| 3 | Squarified treemap plans [27, 28] | indirect | exact | area and aspect band | one | 4 |
| 3 | Slicing or k-d subdivision of a volume [30] | indirect | exact | soft leaves | several | 4 |
| 4 | Integer programme over deformable templates [32] | indirect | exact | deformation | one | 3 |
| 4 | Mixed-integer quadratic programme [10] | hard | exact | bounds and a penalty | one | 5 |
| 4 | Box placement with adjacency in CP-SAT [99] | hard | exact | integer bounds | one or several | 5 |
| 4 | Retrieved rooms fitted by an integer programme | hard | snap | deformation | one | 3 |
| 4 | Matching of wall faces by compatibility cost † | cost | none | n.c. | n.c. | 2 |
| 4 | Relational model over face pairings with interval consistency † | hard | exact | side bounds | n.c. | 5 |
| 4 | SAT and SMT enumeration [100] † | hard | exact | linear bounds | n.c. | 4 |
| 5 | Facility layout by quadratic assignment and pair exchange [2] | cost | none | area as a cell count | one | 2 |
| 5 | Portal graph between shape spaces of good layouts [58] | indirect | exact | continuous within a shape space | one | 3 |
| 5 | Evolutionary topology around gradient-based sizing [34] | hard | exact when active | bounds | one | 4 |
| 5 | Evolutionary strategy with stairs and lifts across floors [36] | cost | snap | penalty | several | 4 |
| 5 | Interactive genetic algorithm with spatial-quality metrics | cost | snap | metric | one | 3 |
| 5 | Annealing of a grid plan against a learned cost [37] | cost | exact, on a grid | area cost | several | 4 |
| 5 | Genetic search around constraint programming on a grid [57] | hard | exact, on a grid | area | one | 3 |
| 5 | Agent-based topology finding with evolutionary refinement [55] | cost | snap | none | several | 3 |
| 5 | Dense packing against subdivision under evolutionary search [53] | cost | snap or exact | cost | one | 4 |
| 5 | Layered 3D chip floorplanning [70] | cost | exact | soft modules | several | 4 |
| 5 | Slicing floorplans annealed as Polish expressions [38] | cost | exact | shape curves | one | 5 |
| 5 | Sequence pair, B*-tree and related encodings [39, 67, 68, 69] | cost | exact | soft modules | one | 5 |
| 6 | Shape grammars implemented on graphs [40] | indirect | exact | weak | one | 2 |
| 6 | Jigsaw assembly of templates with tolerant edges † | indirect | snap | deformation | n.c. | 3 |
| 6 | Tile synthesis by local adjacency rules [42] † | indirect | exact, on a grid | tile size | n.c. | 3 |
| 7 | Program graph to voxel graph [61, 62] | cost | exact, coarse | voxel size | several | 3 |
| 7 | Graph-conditioned residential plan models [6, 7, 8, 44, 60] | cost | snap | none | one | 2 |
| 7 | Policies trained with verifiable rewards [11, 46, 65, 66] | cost | snap | reward | one | 3 |
| n/a | topologicpy and non-manifold topology [4, 77, 78] | n/a | n/a | n/a | n/a | 5, as substrate |
| n/a | Structural reasoning from architectural topology | n/a | n/a | n/a | n/a | 2 |
| n/a | Cellular spatial models | n/a | n/a | n/a | n/a | 2 |

**Table A2.** Works added on 2026-12-03, after the selection. Each is classified by the rule of Section
2.1 from its abstract and publication record; none was scored.

| Class | Work | Basis for the class | Adjacency | Contact |
|---|---|---|---|---|
| 1 | Medjdoub and Yannou [21] | topological solutions enumerated by constraint programming, then sized | hard | exact |
| 1 | Schwarz, Berry and Shaviv [48] | constraint graphs per axis, then plans that meet them | hard | exact |
| 1 | Wang, Yang and Zhang [52] | transformation rules edit the dual graph; the plan is derived from it | hard | exact |
| 2 | Shi, Soman, Han and Whyte [25] | Monte Carlo tree search over placements in a rectangular plan | hard | exact |
| 4 | Baykan and Fox [31] | disjunctive constraint satisfaction over all rectangles | hard | exact |
| 4 | Klawitter, Klesen and Wolff [33] | integer programmes for floor assignment and for each floor | cost | n.c. |
| 5 | Arvin and House [35] | design objectives as forces that relax a complete plan | cost | snap |
| 5 | Nisztuk and Myszkowski [56] | evolutionary search with greedy steps | cost | n.c. |
| 6 | Klavins, Ghrist and Lipsky [41] | graph grammar over parts with connection sites | indirect | exact |
| 6 | Rossi and Tessmann [43] | aggregation of discrete parts through a connection graph | indirect | exact |
| 6 | Gan [59] | modules and connections as a graph derived from a building information model | n.c. | n.c. |
| 7 | Para, Guerrero, Kelly, Guibas and Wonka [45] | a trained model emits a constraint graph; optimisation produces the layout | cost | exact |
| 7 | Kakooee and Dillenburger [63] | a trained policy partitions the plan step by step | cost | n.c. |
| 7 | Tigas and Hosmer [64] | a trained policy applies tile assembly rules | cost | exact, on a grid |
| 2, 3, 5 | Veloso, Rhee and Krishnamurti, review [17] | agents that occupy, partition or move | n.c. | n.c. |

## References

Entries with a DOI were checked against the publisher or registry record on 2026-10-16 in the paper
scaffold's validation log. Entries marked [REF] have not been checked.

[1] C.M. Eastman, Automated space planning, Artificial Intelligence 4 (1) (1973) 41–64. https://doi.org/10.1016/0004-3702(73)90008-8

[2] R.S. Liggett, Automated facilities layout: past, present and future, Automation in Construction 9 (2) (2000) 197–215. https://doi.org/10.1016/S0926-5805(99)00005-9

[3] R.E. Weber, C. Mueller, C. Reinhart, Automated floorplan generation in architectural design: a review of methods and applications, Automation in Construction 140 (2022) 104385. https://doi.org/10.1016/j.autcon.2022.104385

[4] W. Jabi, Linking design and simulation using non-manifold topology, Architectural Science Review 59 (4) (2016) 323–334. https://doi.org/10.1080/00038628.2015.1117959

[5] W. Jabi, A. Chatzivasileiadi, Topologic: exploring spatial reasoning through geometry, topology, and semantics, in: Formal Methods in Architecture, Springer, 2021, pp. 277–285. https://doi.org/10.1007/978-3-030-57509-0_25

[6] W. Wu, X.-M. Fu, R. Tang, Y. Wang, Y.-H. Qi, L. Liu, Data-driven interior plan generation for residential buildings, ACM Transactions on Graphics 38 (6) (2019) 1–12. https://doi.org/10.1145/3355089.3356556

[7] R. Hu, Z. Huang, Y. Tang, O. van Kaick, H. Zhang, H. Huang, Graph2Plan: learning floorplan generation from layout graphs, ACM Transactions on Graphics 39 (4) (2020) 118. https://doi.org/10.1145/3386569.3392391

[8] M.A. Shabani, S. Hosseini, Y. Furukawa, HouseDiffusion: vector floorplan generation via a diffusion model with discrete and continuous denoising, in: CVPR 2023, pp. 5466–5475. https://doi.org/10.1109/CVPR52729.2023.00529

[9] U. Flemming, On the representation and generation of loosely packed arrangements of rectangles, Environment and Planning B 13 (2) (1986) 189–205. https://doi.org/10.1068/b130189

[10] W. Wu, L. Fan, L. Liu, P. Wonka, MIQP-based layout design for building interiors, Computer Graphics Forum 37 (2) (2018) 511–521. https://doi.org/10.1111/cgf.13380

[11] G. Luo, X. Zhou, L. Feng, J. Liu, P. Liu, Y. Liao, W. Shan, H. Qi, Controllable and flexible residential floor plan layout design based on multi-agent deep reinforcement learning with layout prior size and similar experience abandon, Advanced Engineering Informatics 68 (2025) 103702. https://doi.org/10.1016/j.aei.2025.103702

[12] I. Fitkau, T. Hartmann, Single-agent RL approach for path planning and floor plan design in dynamic environments, Advanced Engineering Informatics 74 (2026) 104461. https://doi.org/10.1016/j.aei.2026.104461

[13] M.-H. Chang, Y.-C. Lin, C.-L. Liu, Hybrid constraint programming and deep reinforcement learning for automated retail facility layout planning, Advanced Engineering Informatics 77 (2027) 105201. https://doi.org/10.1016/j.aei.2026.105201

[14] I. Brilakis, Structuring your research, lecture, Laing O'Rourke Centre for Construction Engineering and Technology, University of Cambridge, 2020. [AUTHOR: cite the lecture or omit]

[15] J. Liu, Y. Xue, H. Ni, R. Yu, Z. Zhou, S.X. Huang, Computer-aided layout generation for building design: a review, Computational Visual Media 11 (4) (2025) 677–707. https://doi.org/10.26599/CVM.2025.9450484

[16] C.G. Gurcan Bahadir, T. Tong, Computational approaches to space planning: a systematic review of enhancing architectural layouts, International Journal of Architectural Computing 24 (1) (2026) 141–180. https://doi.org/10.1177/14780771241310215

[17] P. Veloso, J. Rhee, R. Krishnamurti, Multi-agent space planning: a literature review (2008–2017), in: CAAD Futures 2019. [REF: proceedings details and pages to add]

[18] W.J. Mitchell, J.P. Steadman, R.S. Liggett, Synthesis and optimization of small rectangular floor plans, Environment and Planning B 3 (1) (1976) 37–70. https://doi.org/10.1068/b030037

[19] J. Roth, R. Hashimshony, A. Wachman, Turning a graph into a rectangular floor plan, Building and Environment 17 (3) (1982) 163–173. https://doi.org/10.1016/0360-1323(82)90037-3

[20] G. Kant, X. He, Regular edge labeling of 4-connected plane graphs and its applications in graph drawing problems, Theoretical Computer Science 172 (1–2) (1997) 175–193. https://doi.org/10.1016/S0304-3975(95)00257-X

[21] B. Medjdoub, B. Yannou, Separating topology and geometry in space planning, Computer-Aided Design 32 (1) (2000) 39–61. https://doi.org/10.1016/S0010-4485(99)00084-6

[22] K. Shekhawat, N. Upasani, S. Bisht, R.N. Jain, A tool for computer-generated dimensioned floorplans based on given adjacencies, Automation in Construction 127 (2021) 103718. https://doi.org/10.1016/j.autcon.2021.103718

[23] R. Lopes, T. Tutenel, R.M. Smelik, K.J. de Kraker, R. Bidarra, A constrained growth method for procedural floor plan generation, in: GAME-ON 2010, Leicester, 2010. [REF: page range unverified]

[24] E. Gavrilov, S. Schneider, M. Dennemark, R. Koenig, Computer-aided approach to public buildings floor plan generation. Magnetizing Floor Plan Generator, Procedia Manufacturing 44 (2020) 132–139. https://doi.org/10.1016/j.promfg.2020.02.214

[25] F. Shi, R.K. Soman, J. Han, J.K. Whyte, Addressing adjacency constraints in rectangular floor plans using Monte-Carlo Tree Search, Automation in Construction 115 (2020) 103187. https://doi.org/10.1016/j.autcon.2020.103187

[26] L. Che, S. Wen, S. Huang, C. Wang, Y. Yang, G. Dudek, X. Wang, J. Su, MANSION: multi-floor language-to-3D scene generation for long-horizon tasks, preprint, arXiv:2603.11554, 2026.

[27] M. Bruls, K. Huizing, J.J. van Wijk, Squarified treemaps, in: Data Visualization 2000, Eurographics, pp. 33–42. https://doi.org/10.2312/VisSym/VisSym00/033-042

[28] F. Marson, S.R. Musse, Automatic real-time generation of floor plans based on squarified treemaps algorithm, International Journal of Computer Games Technology 2010 (2010) 624817. https://doi.org/10.1155/2010/624817

[29] P. Müller, P. Wonka, S. Haegler, A. Ulmer, L. Van Gool, Procedural modeling of buildings, ACM Transactions on Graphics 25 (3) (2006) 614–623. https://doi.org/10.1145/1141911.1141931

[30] K. Knecht, R. König, Generating floor plan layouts with k-d trees and evolutionary algorithms, in: Generative Art 2010, pp. 238–253.

[31] C.A. Baykan, M.S. Fox, Spatial synthesis by disjunctive constraint satisfaction, Artificial Intelligence for Engineering Design, Analysis and Manufacturing 11 (4) (1997) 245–262. https://doi.org/10.1017/S0890060400003206

[32] C.-H. Peng, Y.-L. Yang, P. Wonka, Computing layouts with deformable templates, ACM Transactions on Graphics 33 (4) (2014) 99. https://doi.org/10.1145/2601097.2601164

[33] J. Klawitter, F. Klesen, A. Wolff, Algorithms for floor planning with proximity requirements, preprint, arXiv:2107.05036, 2021. [REF: check for a published version]

[34] J. Michalek, R. Choudhary, P. Papalambros, Architectural layout design optimization, Engineering Optimization 34 (5) (2002) 461–484. https://doi.org/10.1080/03052150214016

[35] S.A. Arvin, D.H. House, Modeling architectural design objectives in physically based space planning, Automation in Construction 11 (2) (2002) 213–225. https://doi.org/10.1016/S0926-5805(00)00099-6

[36] E. Rodrigues, A.R. Gaspar, Á. Gomes, An approach to the multi-level space allocation problem in architecture using a hybrid evolutionary technique, Automation in Construction 35 (2013) 482–498. https://doi.org/10.1016/j.autcon.2013.06.005

[37] P. Merrell, E. Schkufza, V. Koltun, Computer-generated residential building layouts, ACM Transactions on Graphics 29 (6) (2010) 181. [REF: not yet checked against the source]

[38] D.F. Wong, C.L. Liu, A new algorithm for floorplan design, in: DAC 1986, pp. 101–107. https://doi.org/10.1145/318013.318030

[39] H. Murata, K. Fujiyoshi, S. Nakatake, Y. Kajitani, VLSI module placement based on rectangle-packing by the sequence-pair, IEEE Transactions on Computer-Aided Design of Integrated Circuits and Systems 15 (12) (1996) 1518–1524. https://doi.org/10.1109/43.552084

[40] T. Grasl, A. Economou, From topologies to shapes: parametric shape grammars implemented by graphs, Environment and Planning B 40 (5) (2013) 905–922. https://doi.org/10.1068/b38156

[41] E. Klavins, R. Ghrist, D. Lipsky, Graph grammars for self assembling robotic systems, in: IEEE International Conference on Robotics and Automation (ICRA) 2004. https://doi.org/10.1109/ROBOT.2004.1302558 [REF: pages to add]

[42] P. Merrell, D. Manocha, Model synthesis: a general procedural modeling algorithm, IEEE Transactions on Visualization and Computer Graphics (2011). https://doi.org/10.1109/TVCG.2010.112 [REF: volume and pages to add]

[43] A. Rossi, O. Tessmann, From voxels to parts: hierarchical discrete modeling for design and assembly, in: ICGG 2018, Springer, 2019. https://doi.org/10.1007/978-3-319-95588-9_86 [REF: pages to add]

[44] N. Nauata, K.-H. Chang, C.-Y. Cheng, G. Mori, Y. Furukawa, House-GAN: relational generative adversarial networks for graph-constrained house layout generation, in: ECCV 2020, Springer, pp. 162–177. https://doi.org/10.1007/978-3-030-58452-8_10

[45] W. Para, P. Guerrero, T. Kelly, L.J. Guibas, P. Wonka, Generative layout modeling using constraint graphs, in: ICCV 2021, pp. 6690–6700. https://doi.org/10.1109/ICCV48922.2021.00662

[46] R. Kakooee, B. Dillenburger, Illuminating spaces: deep reinforcement learning and laser-wall partitioning for architectural layout generation, preprint, arXiv:2502.04407, 2025.

[47] U. Flemming, More on the representation and generation of loosely packed arrangements of rectangles, Environment and Planning B 16 (3) (1989) 327–359. https://doi.org/10.1068/b160327

[48] A. Schwarz, D.M. Berry, E. Shaviv, Representing and solving the automated building design problem, Computer-Aided Design 26 (9) (1994) 689–698. https://doi.org/10.1016/0010-4485(94)90019-1

[49] K. Koźmiński, E. Kinnen, Rectangular duals of planar graphs, Networks 15 (2) (1985) 145–157. https://doi.org/10.1002/net.3230150202

[50] J. Bhasker, S. Sahni, A linear algorithm to find a rectangular dual of a planar triangulated graph, Algorithmica 3 (1988) 247–278. https://doi.org/10.1007/BF01762117

[51] S. Bisht, K. Shekhawat, N. Upasani, R.N. Jain, R.J. Tiwaskar, C. Hebbar, Transforming an adjacency graph into dimensioned floorplan layouts, Computer Graphics Forum 41 (6) (2022) 5–22. https://doi.org/10.1111/cgf.14451

[52] X.-Y. Wang, Y. Yang, K. Zhang, Customization and generation of floor plans based on graph transformations, Automation in Construction 94 (2018). https://doi.org/10.1016/j.autcon.2018.07.017 [REF: pages to add]

[53] R. Koenig, K. Knecht, Comparing two evolutionary algorithm based methods for layout generation: dense packing versus subdivision, AI EDAM 28 (3) (2014) 285–299. https://doi.org/10.1017/S0890060414000237

[54] I.G. Dino, An evolutionary approach for 3D architectural space layout design exploration, Automation in Construction 69 (2016) 131–150. https://doi.org/10.1016/j.autcon.2016.05.020

[55] Z. Guo, B. Li, Evolutionary approach for spatial architecture layout design enhanced by an agent-based topology finding system, Frontiers of Architectural Research 6 (1) (2017) 53–62. https://doi.org/10.1016/j.foar.2016.11.003

[56] M. Nisztuk, P.B. Myszkowski, Hybrid evolutionary algorithm applied to automated floor plan generation, International Journal of Architectural Computing 17 (3) (2019) 260–283. https://doi.org/10.1177/1478077119832982

[57] G. Laignel, N. Pozin, X. Geffrier, L. Delevaux, F. Brun, B. Dolla, Floor plan generation through a mixed constraint programming-genetic optimization approach, Automation in Construction 123 (2021) 103491. https://doi.org/10.1016/j.autcon.2020.103491

[58] F. Bao, D.-M. Yan, N.J. Mitra, P. Wonka, Generating and exploring good building layouts, ACM Transactions on Graphics 32 (4) (2013) 122. [REF: DOI to add]

[59] V.J.L. Gan, BIM-based graph data model for automatic generative design of modular buildings, Automation in Construction 134 (2022) 104062. https://doi.org/10.1016/j.autcon.2021.104062

[60] N. Nauata, S. Hosseini, K.-H. Chang, H. Chu, C.-Y. Cheng, Y. Furukawa, House-GAN++: generative adversarial layout refinement network towards intelligent computational agent for professional architects, in: CVPR 2021, pp. 13632–13641. https://doi.org/10.1109/CVPR46437.2021.01342

[61] K.-H. Chang, C.-Y. Cheng, J. Luo, S. Murata, M. Nourbakhsh, Y. Tsuji, Building-GAN: graph-conditioned architectural volumetric design generation, in: ICCV 2021, pp. 11956–11965. https://doi.org/10.1109/ICCV48922.2021.01174

[62] J. Liang, X. Zhong, S. Zhao, P. Fricker, I. Koh, Building-graph-AI: graph neural networks learning and generating 3D detailed and layered building models, International Journal of Architectural Computing 23 (3) (2025) 640–654. https://doi.org/10.1177/14780771251352946

[63] R. Kakooee, B. Dillenburger, Reimagining space layout design through deep reinforcement learning, Journal of Computational Design and Engineering 11 (3) (2024). [REF: pages and DOI to add]

[64] P. Tigas, T. Hosmer, Spatial assembly: generative architecture with reinforcement learning, self play and tree search, preprint, arXiv:2101.07579, 2021.

[65] L. Lara, A. Milios, Z.H. Luo, A. Sharma, G.Y. Luo, C. Beckham, F. Golemo, C. Pal, Generative floor plan design with LLMs via reinforcement learning with verifiable rewards, preprint, arXiv:2605.14117, 2026.

[66] Z. Jiang, D. Zhang, Space syntax-guided post-training for residential floor plan generation, preprint, arXiv:2602.22507, 2026.

[67] Y.-C. Chang, Y.-W. Chang, G.-M. Wu, S.-W. Wu, B*-trees: a new representation for non-slicing floorplans, in: DAC 2000, pp. 458–463. https://doi.org/10.1145/337292.337541

[68] S.N. Adya, I.L. Markov, Fixed-outline floorplanning: enabling hierarchical design, IEEE Transactions on VLSI Systems 11 (6) (2003) 1120–1135. https://doi.org/10.1109/TVLSI.2003.817546

[69] F.Y. Young, C.C.N. Chu, W.S. Luk, Y.C. Wong, Handling soft modules in general nonslicing floorplan using Lagrangian relaxation, IEEE Transactions on Computer-Aided Design of Integrated Circuits and Systems 20 (5) (2001) 687–692. https://doi.org/10.1109/43.920707

[70] J. Cong, J. Wei, Y. Zhang, A thermal-driven floorplanning algorithm for 3D ICs, in: ICCAD 2004, pp. 306–313. https://doi.org/10.1109/ICCAD.2004.1382591

[71] K. Koźmiński, Benchmarks for layout synthesis: evolution and current status, in: DAC 1991, pp. 265–270. https://doi.org/10.1145/127601.127678

[72] A.E. Caldwell, I.L. Markov, A.B. Kahng, Toward CAD-IP reuse: a web bookshelf of fundamental algorithms, IEEE Design & Test of Computers 19 (3) (2002) 70–79. https://doi.org/10.1109/MDT.2002.1003801

[73] K.J. Weiler, Topological structures for geometric modeling, doctoral dissertation, Rensselaer Polytechnic Institute, 1986.

[74] H. Masuda, Topological operators and Boolean operations for complex-based nonmanifold geometric models, Computer-Aided Design 25 (2) (1993) 119–129. https://doi.org/10.1016/0010-4485(93)90097-8

[75] R. Aish, A. Pratap, Spatial information modeling of buildings using non-manifold topology with ASM and DesignScript, in: Advances in Architectural Geometry 2012, Springer, 2013, pp. 25–36. https://doi.org/10.1007/978-3-7091-1251-9_1

[76] W. Jabi, S. Soe, P. Theobald, R. Aish, S. Lannon, Enhancing parametric design through non-manifold topology, Design Studies 52 (2017) 96–114. https://doi.org/10.1016/j.destud.2017.04.003

[77] W. Jabi, R. Aish, S. Lannon, A. Chatzivasileiadi, N.M. Wardhana, Topologic: a toolkit for spatial and topological modelling, in: eCAADe 36, vol. 2, 2018, pp. 449–458.

[78] W. Jabi, TopologicPy: a syntopic integration of geometry, topology, and semantics in architectural design, in: Formal Methods in Architecture (FMA 2024), Springer, 2025, pp. 3–8. https://doi.org/10.1007/978-3-032-02782-5_1

[79] W. Jabi, A. Alymani, Graph machine learning using 3D topological models, in: SimAUD 2020, p. 34.

[80] A. Alymani, W. Jabi, P. Corcoran, Modelling the relationships between ground and buildings using 3D architectural topological models utilising graph machine learning, in: Formal Methods in Architecture (FMA 2022), Springer, 2023, pp. 287–305. https://doi.org/10.1007/978-981-99-2217-8_16

[81] T. Becker, C. Nagel, T.H. Kolbe, A multilayered space-event model for navigation in indoor spaces, in: 3D Geo-Information Sciences, Springer, 2009, pp. 61–77. https://doi.org/10.1007/978-3-540-87395-2_5

[82] Open Geospatial Consortium, OGC IndoorGML, Version 1.0, OGC 14-005r3, 2014.

[83] D. Marcinkeviciute, W. Jabi, Plausible layout generation using machine learning, evolutionary optimisation and parametric methods, in: Formal Methods in Architecture (FMA 2022), Springer, 2023, pp. 251–268. https://doi.org/10.1007/978-981-99-2217-8_14

[84] T. Dounas, W. Jabi, Towards bridging shape and graph grammars through topology, in: eCAADe 2025, vol. 1, pp. 663–672. https://doi.org/10.52842/conf.ecaade.2025.1.663

[85] E.T. Barr, M. Harman, P. McMinn, M. Shahbaz, S. Yoo, The oracle problem in software testing: a survey, IEEE Transactions on Software Engineering 41 (5) (2015) 507–525. https://doi.org/10.1109/TSE.2014.2372785

[86] Y. Jia, M. Harman, An analysis and survey of the development of mutation testing, IEEE Transactions on Software Engineering 37 (5) (2011) 649–678. https://doi.org/10.1109/TSE.2010.62

[87] T.Y. Chen, F.-C. Kuo, H. Liu, P.-L. Poon, D. Towey, T.H. Tse, Z.Q. Zhou, Metamorphic testing: a review of challenges and opportunities, ACM Computing Surveys 51 (1) (2018) 1–27. https://doi.org/10.1145/3143561

[88] W.M. McKeeman, Differential testing for software, Digital Technical Journal 10 (1) (1998) 100–107.

[89] D. Achlioptas, C. Gomes, H. Kautz, B. Selman, Generating satisfiable problem instances, in: AAAI-2000, AAAI Press, pp. 256–261.

[90] J.F. Allen, Maintaining knowledge about temporal intervals, Communications of the ACM 26 (11) (1983) 832–843. https://doi.org/10.1145/182.358434

[91] P. Balbiani, J.-F. Condotta, L. Fariñas del Cerro, A model for reasoning about bidimensional temporal relations, in: KR'98: Principles of Knowledge Representation and Reasoning, Morgan Kaufmann, 1998, pp. 124–130.

[92] International Organization for Standardization, ISO 16739-1:2024 Industry Foundation Classes (IFC) for data sharing in the construction and facility management industries, Part 1: Data schema, ISO, 2024.

[93] V. Bazjanac, Space boundary requirements for modeling of building geometry for energy and other performance simulation, in: CIB W78 2010: 27th International Conference, Cairo, paper w78-2010-127.

[94] B. Hillier, J. Hanson, The Social Logic of Space, Cambridge University Press, 1984. https://doi.org/10.1017/CBO9780511597237

[95] L.P. Cordella, P. Foggia, C. Sansone, M. Vento, A (sub)graph isomorphism algorithm for matching large graphs, IEEE Transactions on Pattern Analysis and Machine Intelligence 26 (10) (2004) 1367–1372. https://doi.org/10.1109/TPAMI.2004.75

[96] A.A. Hagberg, D.A. Schult, P.J. Swart, Exploring network structure, dynamics, and function using NetworkX, in: SciPy 2008, pp. 11–15. https://doi.org/10.25080/TCWV9851

[97] W. Jabi, topologicpy, software, version 0.9.71, Zenodo, 2024. https://doi.org/10.5281/zenodo.11555172

[98] T. Wortmann, Genetic evolution vs. function approximation: benchmarking algorithms for architectural design optimization, Journal of Computational Design and Engineering 6 (3) (2019) 414–428. https://doi.org/10.1016/j.jcde.2018.09.001

[99] L. Perron, F. Didier, CP-SAT, software, in: Google OR-Tools, version 9.15, Google, 2025. [AUTHOR: citation form as the OR-Tools documentation asks]

[100] L. de Moura, N. Bjørner, Z3: an efficient SMT solver, in: TACAS 2008, LNCS 4963, Springer, pp. 337–340. https://doi.org/10.1007/978-3-540-78800-3_24

[101] K. Pedersen, J. Emblemsvåg, R. Bailey, J.K. Allen, F. Mistree, Validating design methods and research: the validation square, in: ASME 2000 Design Engineering Technical Conferences, DETC2000/DTM-14579, pp. 379–390. https://doi.org/10.1115/DETC2000/DTM-14579

[102] R.G. Sargent, Verification and validation of simulation models, Journal of Simulation 7 (1) (2013) 12–24. https://doi.org/10.1057/jos.2012.20

[103] P. Cheeseman, B. Kanefsky, W.M. Taylor, Where the really hard problems are, in: IJCAI-91, vol. 1, pp. 331–337.

[104] E.B. Wilson, Probable inference, the law of succession, and statistical inference, Journal of the American Statistical Association 22 (158) (1927) 209–212. [REF: not yet checked against the source]

[105] F. Wilcoxon, Individual comparisons by ranking methods, Biometrics Bulletin 1 (6) (1945) 80–83. [REF: not yet checked against the source]

[106] X. Tang, R. Tian, D.F. Wong, Fast evaluation of sequence pair in block placement by longest common subsequence computation, in: DATE 2000, pp. 106–111. https://doi.org/10.1109/DATE.2000.840024

[107] S. Kirkpatrick, C.D. Gelatt, M.P. Vecchi, Optimization by simulated annealing, Science 220 (4598) (1983) 671–680. https://doi.org/10.1126/science.220.4598.671

[108] M. Schlichtkrull, T.N. Kipf, P. Bloem, R. van den Berg, I. Titov, M. Welling, Modeling relational data with graph convolutional networks, in: ESWC 2018, LNCS 10843, Springer, pp. 593–607. https://doi.org/10.1007/978-3-319-93417-4_38

---

## Figures to supply

| Figure | Section | Shows | Source material | State |
|---|---|---|---|---|
| Graphical abstract | front | brief, boxes with wall nodes, generators, checks, three options | Field Guide §2 and §3 | to draw |
| 1 | 3.3 | one space as box and star graph; horizontal and vertical contact | Field Guide §1, two diagrams | to redraw |
| 2 | 3.5 | pipeline with cheap and kernel stages, nine checks | Field Guide §2 | to redraw with nine checks |
| 3 | 3.9 | browser canvas: brief editor, option cards, 3D complex behind the wall-node graph | running canvas | screenshot |
| 4 | 4.2 | 38 generation entries on adjacency handling × contact exactness, coloured by class | Table A1; "The map" slide | to redraw by class |
| 5 | 5.1 | how each generator searches, on one brief | Field Guide §5, three diagrams | to redraw, add treemap |
| 6 | 5.2 | gallery of the 14 briefs and the programme families | GLB exports of saved options | to render |
| 7 | 5.3 | validation ladder: layers, oracles, experiments run and not run | scaffold ladder | to redraw with final status |
| 8 | 6.2 | three options per generator on one brief, shared walls and classes | Field Guide §3; saved placements | to render |
| 9 | 6.2 | a verified multi-level option with shafts, doors and routes | Field Guide §4; saved placements | to render |
| 10 | 6.2 | scaling of generation and realisation time | `bench/paper/figures/e3_scaling` | done |
| 11 | 6.3 | planted briefs solved against each parameter | `bench/paper/figures/e9_success` | done |
| 12 | 6.6 | score range per generator | `bench/paper/figures/e10_spread` | done |
