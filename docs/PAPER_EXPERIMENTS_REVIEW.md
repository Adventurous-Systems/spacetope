# Review of the SpaceTope paper experiments (branch `paper-experiments`)

Written 2026-12-23 after a first reading of the whole branch. Part A is for a reader who does not work with
solvers or building geometry. Part B is the detailed report, in the register of the group's journal papers.
The decision behind this review: the core experiment set (E1, E1b, E1d, E2, E3, E5, E8, E9, E10, E14) is
enough for a first submission to Advanced Engineering Informatics.

---

## Part A. A review in plain words

**What was tested.** SpaceTope turns a list of rooms (sizes, which rooms must touch, where the stairs go) into
several 3D building layouts. Every layout is then rebuilt in a geometry program and put through nine checks
before anyone sees it. The paper asks three things. Does the checking really catch mistakes? Which of the four
ways of producing layouts works best? Do the scores printed beside each layout help a person choose?

**What the experiments found.**

1. *The checker catches what it was built to catch.* The team deliberately broke 424 good layouts in seven
   ways (a room pushed into its neighbour, a room 30 % too big, a room moved 1 mm off a wall it must share).
   The checker rejected all 2,517 broken versions and none of 321 harmless changes. Before two new checks were
   added, the earlier checker caught only 4 of 21 "brief" mistakes. Finding that gap, and closing it, is the
   most convincing part of the work.
2. *The exact method is the dependable one; the fast method is faster but misses.* For a layout problem built
   so that a solution is known to exist, the exact method (CP-SAT) found a valid layout in all 520 cases. The
   fast method (a beam search) found one in 262 of 520. Its worst case is a corridor with rooms on both sides:
   it found 69 of 280.
3. *Three of the eight scores do not help.* Adjacency and the vertical score are identical on every checked
   layout, and daylight differs in only 4 of 143 comparisons. So they cannot help anyone choose.
4. *Layouts contain many shared walls nobody asked for.* On the 64-room school, about 105 room-to-room
   contacts per layout were not requested, against 75 that were.

**How far to trust it.** The numbers add up: I recomputed the main tables from the raw files and they match.
The honest caveats are these.

- The test of the checker is a little like marking your own homework. Each deliberate mistake is defined by the
  same rule the check applies, so a 100 % catch rate shows that the code does what it says. It does not show
  that the checker would catch a mistake nobody thought of.
- The "beam search solves about half" headline mixes two kinds of problem. On the room-tiling problems it
  solves 80 %; on the corridor problems about 25 %. The corridor problems differ from the hand-written
  ones in one way I could identify: they never say which rooms must touch the corridor. A spot check of 10
  such problems (68 failed layouts) showed every failure was "this room does not touch the corridor". So the
  weakness may lie in how the test problems were written and not in the beam search.
- The fast method is not always faster. On the larger corridor problems (24 to 64 rooms) CP-SAT finished in
  about half the beam's time.
- Everything ran on one laptop, once, and nobody outside the team has yet judged whether the layouts are good
  buildings. The paper says so.

**Bottom line.** The work is solid enough for a first submission if the claims are worded to match the
evidence: a checker validated against seeded faults, an exact solver that is complete on problems with a known
answer, and a measured warning that several scores carry no information. The three claims that need rewording
first are listed in B.6.

---

## Part B. Detailed report

### B.1 Scope and method of this review

This review covers the branch `paper-experiments` at `ad45a4a`, the results file `bench/paper/RESULTS.md`, the
raw CSV files behind it, the harness (`bench/validate.py`, `bench/planted_run.py`, `spacetope/planted.py`), the
experiment brief, and the sections of `paper/spacetope_aei.md` that report or interpret the results (abstract,
Table 2, Sections 5.3 to 5.5, 6.1 to 6.6, 7.4 and 8). It does not cover the related-work survey (Section 2 and
Appendix A) or Sections 3 and 4.

Three checks were made independently of the authors' scripts. First, the headline numbers of E1, E2, E9 and
the paired tests of E2 were recomputed from the raw CSV files (Table R1). Second, the seven fault counts and
their Wilson intervals were recomputed. Third, the failure of the beam search on planted corridor briefs was
examined on 10 briefs regenerated at the frozen code (8 and 16 rooms, seeds 0 to 4), because the paper leaves
its cause open. No experiment was rerun in full, and the kernel results were not reproduced.

**Table R1.** Numbers recomputed from the raw files.

| Quantity | Reported | Recomputed | Source file |
|---|---|---|---|
| Faults rejected, geometry and hard constraint | 950 of 950 | 950 of 950 | `e1_faults_v2.csv` |
| Faults rejected, brief | 1,567 of 1,567 | 1,567 of 1,567 | `e1_faults_v2.csv` |
| Controls rejected | 0 of 321 | 0 of 321 | `e1_faults_v2.csv` |
| Verified options, beam / CP-SAT / dual / treemap | 502 of 560, 498 of 499, 57 of 57, 0 of 40 | identical | `scoreboard_e2.csv` |
| Beam against CP-SAT, verified share, 70 paired cells | 1 / 11 / 58, p = 0.004 | 1 / 11 / 58, p = 0.0044 | `scoreboard_e2.csv` |
| Beam against CP-SAT, deviation | 28 / 10 / 32, p = 0.002 | 28 / 10 / 32, p = 0.002 | `scoreboard_e2.csv` |
| Planted briefs solved, CP-SAT | 520 of 520 | 520 of 520 | `e9_planted.csv` |
| Planted briefs solved, beam, family A and B | 193 of 240, 69 of 280 | 193 of 240, 69 of 280 | `e9_planted.csv` |
| Planted briefs solved, treemap, `dual` | 1 of 240; 143 of 143 accepted | identical | `e9_planted.csv` |

All of them agree. The analysis pipeline is trustworthy as a transcription of the data. The questions below are
about what the data can support, not about arithmetic.

### B.2 The κλεψύδρα of the experimental programme

The paper's own map, read from the abstract and Table 2, is as follows.

- **Bulb A.** Generators of building layouts return plans and scores but do not test each plan against the
  brief, and the test is never validated.
- **Neck 1.** RQ1: does the verifier reject every violating placement and accept every other? RQ2: which
  generators return verified options for briefs with a known solution? RQ3: do the scores separate options?
- **Bulb B.** A box-and-wall-node representation, nine checks, four generators; fault injection and metamorphic
  testing on 424 placements; 14 hand-written briefs; 1,800 runs on planted briefs; ablations; a reproducibility
  run.
- **Neck 2.** The verifier rejected 2,517 of 2,517 faults and 0 of 321 controls. CP-SAT solved 520 of 520
  planted briefs, the beam 262 and the treemap 1 of 240. Three of eight scores did not separate options.
- **Bulb C.** A generator should state the test its outputs pass and show that the test fails when the brief is
  violated.

The two necks are in the same terms, which is the main structural strength of the paper. The water pools in one
place: Neck 2 states results as pooled counts (2,517; 520; 262), and Bulb C draws a general standard of evidence
from them. The sections below show that two of those pooled counts hide a difference that the data support
reporting.

### B.3 RQ1: the verifier

**The fault-injection result supports a claim about implementation correctness, and not yet a claim about
detection power.** Each of the seven faults is defined by the predicate that one of the nine checks applies.
`grow_out_of_band` makes a room more than 30 % larger, and `bands` tests whether a room lies in its band;
`door_slide` shortens a shared wall below a door width plus jambs, and `doors` tests that threshold; `gap_required`
opens a required contact, and `required_contacts` tests that pair. A rejection rate of 100 % is therefore what a
correct implementation must give. The experiment shows that the kernel readback, the box-level pre-verifier and
the check logic agree with the definitions (424 of 424 and 1,567 of 1,567), which is a useful regression test at
scale. It cannot show that an unforeseen violation would be caught, because no fault outside the checks'
definitions was injected.

**The design was adaptive, and the authors report it.** The pilot of 2026-10-16 found that the seven-check
verifier rejected 4 of 21 brief faults. Two checks (`required_contacts`, `bands`) were then written for exactly
those faults, and the main run reports 1,567 of 1,567. The control was redefined after the first run rejected
81 of 364 (18.3 to 26.8 %), and the `swap_identical` relation was redefined after 87 of 359 swaps failed. The
authors keep both runs and explain each rejection, which is good practice. It does mean that the headline
"0 of 321 controls rejected" and "6 of 6 relations hold" describe definitions chosen after the data
were seen, and the paper should say so in Section 6.1 and not only in the data folder.

**The intervals treat dependent trials as independent.** The Wilson interval for 424 of 424 (99.1 to 100 %) assumes
independent placements. The 424 placements come from 14 briefs, five generator settings and two seeds, and every
fault is applied to the same placements, so the effective sample is smaller. For a rate that reaches 100 % the
lower bound matters, and a cluster bootstrap over briefs would give a wider and more honest one. `three_rooms`
and `eight_rooms_corridor` supply 81 of the 424 placements, and `school_l_corridor` only 12.

**The pre-verifier agreement is less informative than its count suggests.** The E1d table reports 6,237
placements and two disagreements, but 5,081 of the 6,237 rows are mutants and transformed copies of 424
placements, and in nearly all of them both verdicts are determined by construction. The informative rows are the
1,156 generated options: two disagreements, one of them the intermittent kernel fault. The pre-verifier and
the verifier share an author and a reading of the brief, so agreement shows consistency between two
implementations of one specification. It does not validate the specification.

**The metamorphic result is robust.** Verdict, topology class and scores were unchanged under six relations on
109 to 424 placements each. Invariance under symmetry is a property that the authors could not have tuned toward,
apart from the redefinition of identical spaces.

**Recommended wording and one added experiment.** State RQ1 as "the verifier is implemented as specified and is
invariant under plan symmetries", and keep "rejects every violating placement" for the faults that were
tested. To support the stronger claim, add an independent oracle: perturb a random side of a random room by
sizes that straddle each threshold (±1 mm around the door width, the band edge and the contact), classify each
perturbed placement with a separate geometric routine, and report false accepts and false rejects. This is
cheap, because it reads saved placements, and it is the one addition that changes what RQ1 can claim.

### B.4 RQ2: the generators

**The planted-brief result establishes completeness for CP-SAT on the planted families.** CP-SAT returned a verified
option on 520 of 520 briefs, with 20 seeds at each of 26 sweep points and Wilson lower bounds of 84 %. That
result stands as written, including for 64 rooms on three levels. Its reach is the two families: rectangles cut by
guillotine or pinwheel, and rooms on a straight or L-shaped corridor.

**The pooled figure for the beam search is a feature of the sweep design.** The paper reports 262 of 520
("half"). The sweep varies one factor at a time around a base, so the pool counts 12 family A points and 14
family B points with equal weight, and moving a point changes the total. By family the beam solved 193 of 240
(80 %) and 69 of 280 (25 %). A pooled proportion has no population behind it, and the two families should be
reported separately in the abstract and the highlights.

**The corridor failure of the beam is probably an artefact of how family B briefs are written.** The beam
returned 8 options on every one of the 280 family B briefs and verified 1.3 on average. In a regeneration of 10
briefs at the frozen code (8 and 16 rooms, seeds 0 to 4), 68 of 68 failed options failed the `doors` check alone,
with the message that a room "touches no corridor on level 0". Every hand-written fixture I opened (seven,
from 6 to 46 rooms) lists the `[corridor, room]` contact of each room. `plant_b` writes no `contacts` at all, so
access depends on the brief's default door rule. Why CP-SAT satisfies that rule and the beam does not was not
established here. This is a diagnosis from a sample of 10 briefs and one failure message, and it is consistent
with the open item in Section 11 of the results file. It should be confirmed by adding a family B variant that
names the corridor contact of every room (a one-hour beam-only run). Until then, "the beam solves three in
ten of corridor-served planted briefs" is a statement about briefs that name no corridor contacts, and the
conclusion that the beam is unreliable on corridors should not be drawn.

**The speed comparison depends on what CP-SAT's time means.** CP-SAT's generation time is its budget (about
20 s from nine spaces up), and the paired test (65 of 70 cells faster for the beam, p < 0.001) compares a
fixed budget with a search that stops. The statement "3 to 50 times faster" holds on the hand-written briefs
of up to 51 spaces. It reverses on two other sets: on `school_three_levels` the beam took 24.0 s and CP-SAT
20.6 s, and on planted corridor briefs from 24 rooms up CP-SAT was the faster (11.6 s against 17.7 s at 24 rooms, and 144 s
against 284 s at 64 rooms). The practical rule in Section 8 ("the beam search is the first thing to run") should
be conditioned on size and on the corridor type.

**`dual` is evaluated on the briefs it accepts.** It solved 143 of 143 accepted family A briefs and declined 97
of 240, and all of family B. A success rate over accepted briefs measures the acceptance rule as much as the
generator. The paper reports both numbers, which is correct, and the abstract should not carry "143 of 143"
without "of 240".

**The treemap is a baseline that cannot pass.** It produced 0 verified options of 40 on the hand-written briefs
and 1 of 240 on planted briefs. It returns one tiling per call and ignores required contacts and bands, so
failing the nine checks is by design. It shows that the checks bite. It is not an informative comparison, and
Section 8's sentence that "a tiling that ignores the brief is not a baseline worth showing" concedes this. A fairer
baseline would be a treemap followed by a repair step, or the brief's own random-restart packer.

**The ablations separate two effects.** Without the beam warm start CP-SAT verified 1 and 2 options in total on
`small_hospital` and `school_three_levels` against 29 and 29. That effect is large and clear. Without the warm start
`office_30` and `school_l_corridor` returned more options (35 against 25 and 35 against 30). The repeat runs of E14
give run-to-run counts for CP-SAT on `office_30` of 5, 6 and 6 per seed, so the increase to 7 per seed is probably
real, but the ablation has no repeats of its own. The pooled Wilcoxon test (p = 0.046) mixes the two effects, as the
authors state, and should not be quoted.

**Deterministic mode lowers coverage as well as variance.** It repeats exactly on 25 of 25 cells with options.
It also returned fewer options than the default mode on several cells (`school_three_levels`: 1 against 6;
`clinic` seed 0: 5 against 7), and none on three. Section 7.4 mentions the three lost cells. It should also
report the reduction in options.

### B.5 RQ3: the scores

**The claim that three scores never separate options is correct for two scores and approximate for the third.**
Adjacency and the vertical score were constant on all verified options of every call (0 of 143 calls). Daylight varied
in 4 of 69 CP-SAT calls, with a largest range of 0.17. The abstract and highlights say "never", and Fig. 12's
caption says daylight has "none". Both should read "two scores never varied and a third varied in 4 of 143 calls".

**Adjacency is constant by construction, so the finding is about redundancy and not about uselessness.** After
`required_contacts` became a check, every verified option meets every required contact, and the adjacency score,
which counts the share of required contacts met, is 1. The score was informative before the check existed (it
saw all 7 lost contacts in the pilot). The sentence "a score carries no information among verified options"
is true. The inference that the score is poorly designed is not warranted, and the paper should present the
result as a consequence of promoting a score to a check.

**The unrequested-contact count is the most useful new measurement.** About 10 unrequested room-to-room contacts
occur per required one (10,739 against 1,056 for the beam, 8,107 against 967 for CP-SAT). No check or score
counts them, and the count motivates affinities. Its limit is that "unrequested" means "not listed", and a
brief that omits an obvious adjacency counts the shared wall as a surplus. The paper should say that the figure
is an upper bound on contacts the architect would object to.

### B.6 Claims, by strength of evidence

| Claim in the draft | Evidence | Verdict | Suggested wording |
|---|---|---|---|
| Nine checks rejected 2,517 of 2,517 injected faults and no control | E1, 424 placements, 7 faults | Supported as implementation correctness; not as detection power | "The nine checks rejected all 2,517 faults that the checks were designed to detect (n = 424 placements) and none of 321 controls." |
| The verdict, class and scores are invariant under six relations | E1b, 109 to 424 placements each | Supported | Keep, adding that the identical-space relation was redefined after the first run |
| The pre-verifier never accepts what the kernel rejects | E1d, 1,156 options, 2 disagreements | Supported, with 2 exceptions that go the other way | Report the 1,156 options, and the 2 cases |
| CP-SAT solved 520 of 520 planted briefs | E9 | Supported on two families | Keep |
| The beam search solved 262 of 520 | E9 | Pooled count misleading | "193 of 240 on family A and 69 of 280 on family B, whose briefs name no corridor contact" |
| The beam search ran 3 to 50 times faster | E2, E3 | Supported to 51 spaces; reversed on larger corridor briefs | State the range of sizes |
| Without the warm start CP-SAT verified 3 options instead of 58 | E8 | Supported | Keep |
| Three of eight scores never separate options | E10 | True for two; the third varied in 4 of 143 calls | "Two scores never varied and a third varied in 4 of 143 calls" |
| Reproducibility is exact in the beam and in deterministic CP-SAT | E14, one machine | Supported on one machine | State "on one machine" in the abstract |

### B.7 Threats to validity, in the order they matter

1. **Construct validity of the fault set.** B.3 above. It affects the headline of RQ1.
2. **Brief form of planted family B.** B.4 above. It affects the headline of RQ2 and the future-work claim.
3. **Dependence between trials.** Wilson intervals and Wilcoxon tests count mutants of one placement and seeds of
   one brief as independent. The paired test counts 70 cells from 14 briefs, and seeds do not vary the briefs.
   Report cluster-robust intervals or state the unit as "briefs" (n = 14).
4. **Non-deterministic reference.** CP-SAT in default mode shares under 10 % of its options between two runs
   (Jaccard 0.08), so every CP-SAT comparison is a comparison over a distribution that was sampled five times. This is
   disclosed. Per-cell option counts did repeat (E14), which supports the verified-share results.
5. **Budget asymmetry.** CP-SAT used 8 workers for 20 s and the beam search ran with a width of 16. The thread
   count of the beam is not stated. [AUTHOR: state the beam's thread count and the CPU time of each generator.]
6. **Single machine and run.** All timing is from one M3 Pro under macOS 14.1. The second machine of E14 was not
   run. The intermittent kernel fault touched 14 generator calls and one option build, each repaired by a rerun, so
   a fraction of calls were repeated. The paper should give the exact numbers of repeated calls per experiment.
7. **Freeze hygiene.** The validator changed after `paper-v1` and has no tag; E2 ran at `33f3856`, E8 and E14 at
   `2922bcc`. The authors have documented this. A `paper-v2` tag on the committed final validator removes the
   objection. The gates were last run at the freeze, and the M2 treemap gate fails and is left failing.
8. **Breadth of the exact cross-check.** E5 compares CP-SAT and Z3 on briefs of 3 and 4 spaces (16 and 64
   assignments). The statement that the relational model "neither loses nor invents arrangements" is shown for
   n ≤ 4. The optional E9b would extend it.
9. **External validity.** Briefs are synthetic or written by the authors, orthogonal, and unrated by architects.
   The paper states this in Section 7.4. The optional experiments E4 (programme families), E7 (external
   baseline) and E1c (second kernel) are the usual first reviewer requests, and the draft is explicit that they
   were not run.

### B.8 Priority actions before submission

| # | Action | Effect on a claim | Effort |
|---|---|---|---|
| 1 | Reword RQ1 and the abstract (B.3, B.6): "implemented as specified", "all faults the checks were designed to detect" | Removes the strongest objection | Text only |
| 2 | Add a family B variant that names every corridor contact; rerun beam on 20 seeds at 5 points | Resolves or confirms the beam's corridor failure | About 1 h of beam time |
| 3 | Report family A and B separately; drop the pooled 262 of 520 from abstract and highlights | Removes a misleading pooled figure | Text only |
| 4 | Fix "three scores never" (daylight, 4 of 143), including Fig. 12's caption | Corrects a stated fact | Text only |
| 5 | State size limits on "3 to 50 times faster", and condition the practical rule on size and corridor type | Aligns Section 8 with Tables 19 and 6.3 | Text only |
| 6 | Add the independent-oracle perturbation test of B.3 | Gives RQ1 a detection-power result | About 1 day |
| 7 | Add cluster-robust intervals for E1 and E9 (bootstrap over briefs) | Replaces optimistic intervals | Hours |
| 8 | Tag `paper-v2`, commit the final validator, rerun the gates once | Closes the freeze gap | Hours |
| 9 | Report deterministic CP-SAT's lost options, and the counts of reruns after the kernel fault | Completes the disclosure | Text only |
| 10 | State the thread count and CPU time of each generator | Makes the speed claim testable | Hours |

Actions 1 to 5 and 9 to 10 change only wording and reporting. Actions 2 and 6 change what the paper can claim
and cost about one working day together.

### B.9 What the branch does well

The branch is unusually transparent. Both versions of each corrected experiment are kept (`e1_faults.csv` beside
`e1_faults_v2.csv`), every row carries its commit and machine, failures are listed in the results file, and the
experiment brief fixes statistics, resume rules and stopping rules before the runs. The planted-brief design
is a real contribution: it gives a generator a test with a known answer, which the surveyed literature
mostly lacks. The pilot that exposed the verifier's blindness to brief faults is the strongest piece of
evidence in the paper, and the 17 of 21 miss rate should appear in the abstract.

### B.10 Limits of this review

I read the results file, the raw CSVs and the harness in full, and the paper sections named in B.1. I did not
reproduce a kernel run, did not read the related-work sections, and did not audit the saved placements
individually. The diagnosis in B.4 rests on 10 regenerated briefs and one failure message per failed option.
Everything in B.3 to B.7 that depends on how the authors intended a fault or a check to be read should be checked
against their intent.
