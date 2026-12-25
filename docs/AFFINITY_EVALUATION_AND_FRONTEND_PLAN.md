# Unfinished branch work, an evaluation of the affinity work, and a plan for the front end

Written 2026-12-24. Sources: the branches `plan-affinity-curves-bridge`, `plan-diagrams-complex-buildings` and
`origin/programmes-hospital-hotel` compared with `main` (`c2a0f0f`); `docs/PLAN.md` §4.10 and its 2026-11-15
decision rows; `spacetope/affinity.py`; `frontend/src/components/OptionsGallery/`; `e2e/tests/affinity.spec.js`.

## 1. What is unfinished in the three branches

| Branch | Content not on `main` | State | Recommendation |
|---|---|---|---|
| `plan-affinity-curves-bridge` and `plan-diagrams-complex-buildings` | Identical: both point at `a8da0e7`, three commits from 2026-10-26 | See rows below | Keep one, delete the other |
| ↳ commit `77ae16d` | `STATUS.md` §2: the programme planned on 2026-10-24 (affinity M19–M21, curves M22–M24, the consumer contract M18a/M18b, a PythonOCC variant plan) and a trimmed licensing row and M5 gate in `PLAN.md` | Plan text only. Affinity has since been built on `main`; curves and the contract are not | Port the curves, contract and PythonOCC sections to a tracked doc. Do not cherry-pick: `docs/PLAN.md` conflicts (3 lines) |
| ↳ commits `bd552f8`, `a8da0e7` | Code: `spacetope/kernel.py` (names the active kernel and its pin), one JSON writer for the CLI with library noise sent to stderr, `options.json` records the kernel, and `realise()` fails a build whose cells are not one connected group | Complete, tested on both kernels, **applies to `main` without conflict** (checked in a scratch worktree) | Merge. The connected-group check matters: on `main`, if PythonOCC is installed, a failed merge returns every cell with no shared face and passes unnoticed |
| `docs/2026-11-02_DIAGRAMS_AND_COMPLEX_BUILDINGS_PLAN.md` | The plan for the diagram editor (BriefGraph, sidecar, import in three stages), zones by clustering, circulation networks, graph post-processor | **Exists only on this machine.** The pattern `docs/2026-*_*.md` in `.gitignore` excludes it; no branch holds it | Copy to a tracked name today. Its milestone numbers M25–M29 are taken (field programme on `main`) |
| `origin/programmes-hospital-hotel` | `programmes/hospital.yaml`, `programmes/hotel.yaml`, two lines of `docs/PROGRAMMES.md` | Complete. 20 of 20 sampled briefs validate for each programme (42 to 59 and 28 to 50 spaces), and the beam verified 8 of 8 options on each of seeds 0 to 2 for both (24 of 24 each), at 3 to 11 s | Merge. `docs/M31.md` Part G treats `hospital` and `hotel` as existing programmes, and they exist only here |

The old diagram numbering needs a decision: M25 (editor), M26 (zones), M27 (import), M28 (circulation
networks), M29 (graph post-processor) collide with the field programme. M28 is now M31 (networks, doors and
openings) and should be dropped from this plan. M29 is a research item. The three that remain are the editor,
zones and import, which I propose to number **M39 DiagramEditor, M40 Zones, M41 Diagram import** after the
integrated plan's M30 to M38.

## 2. The affinity work (M19 to M21) on `main`

**What was built.** A vocabulary of eight wish kinds (`touch`, `near`, `apart`, `stack`, `same_level`, `facade`,
`exterior`, `ground`/`top`) with four strengths (`must`, `never` hard; `should`, `avoid` soft). Wishes expand
from space tags and group rules into pair and site wishes (`spacetope/affinity.py`, 516 lines, pure Python).
Hard wishes are an eighth verifier check. Soft wishes enter the beam as a move term and CP-SAT as an objective
block. A `site` block (north, hemisphere) resolves `facade: sun` to the equator-facing side, and a post-search
pass chooses the best of the eight plan symmetries for the site.

**What the evidence shows.** The gates were met against margins fixed before the build. The affinity score
rose from 0.795 to 0.989 on `school_three_levels` and from 0.724 to 1.000 on `small_hospital`, with verified
counts unchanged on 12 fixtures. A brief written to be hard (`eight_rooms_hard`) went from 5 of 24 verified
under the old beam to 24 of 24 with both hard rules met. The sun pass raised the facade score on the school
from 0.194 to 0.806 and on the hospital from 0.439 to 0.596.

**What it does not yet show.**

1. *The gain is narrow.* The decision row says the whole improvement is wet stacking and clustering. Exterior
   and quiet/noisy wishes were met before M19 "by accident", so they carry no evidence of working.
2. *The sun result is mostly a fix for a bias.* The school's as-generated score equals its worst symmetry on
   all 24 options. The pass undoes a fixed side bias in the beam, and the chosen turns are nearly all half turns.
   Single seeds fall under the gate floors (school seed 0: 0.794 against 0.80).
3. *Several wishes are measured but not pursued.* CP-SAT does not model `near`, `exterior` or `facade`;
   `treemap` and `dual` do not search on affinities; wet stacking means plan overlap, not a shared riser;
   `stack` in CP-SAT is sufficient and not exact. The score therefore mixes wishes the generator worked toward
   with wishes it only reported.
4. *The fixtures were written to fit.* The wishes are the project architect's own; no brief from other practices
   has been used, and no second architect has judged whether the wishes met are the ones that matter.
5. *Two time lines have thin headroom* (hospital beam 4.0 s against a 5.4 s limit).

**Assessment.** The engineering is sound and honest, and the affinity work is ready to be shown. What the front
end must not do is imply more than the engine did. The central design problem is that a single "wishes met"
figure hides three different commitments: a wish the verifier **enforces**, a wish the generator **pursued**,
and a wish that was only **measured afterwards**.

## 3. The front end today

Reading is built. An option card shows an `affinity` bar, a summary ("soft wishes met 2 / 10 · hard wishes met
n / m · k not measured yet"), the missed wishes as plain sentences, hard misses first and at most a few at a time,
a north arrow, and a line saying how the plan was turned for the site. The Field and Volume panels carry a
"wishes met" score. An end-to-end test covers the card.

Writing is not built. `BriefEditor` edits name, levels, envelope, circulation, spaces (size, level) and required
contacts. It has no tags, no wishes, no strengths and no site. A brief with affinities loads and keeps them, but
the architect can only change them in YAML.

## 4. Bringing it to the front end with nuance

**Principles.**

1. **Say which commitment a wish carries.** Every wish shows one of three marks: *required* (the verifier
   rejects options that break it), *pursued* (the generator searched on it), *reported* (measured only). The
   mark depends on the wish kind and the generator, and the engine already knows both. This is the single most
   important honesty feature.
2. **Say which wish was traded, not only how many.** The plan's own sentence for the card is "which wish was
   traded, not just a number". Keep the number as a bar and give the ledger equal weight.
3. **Use the architect's language.** Strengths appear as words ("must", "should", "should not", "must not"),
   with the SLP letters (A, E, I, O, U, X) offered as an alternative chart view, mapped as in M19. `near` is in
   doors, not metres. `sun` is "the sun side" and is labelled orientation only.
4. **Author by sentence, then by diagram.** The same grammar that writes the missed-wish sentences should read
   them back in an editor: "[space] should be near [space]". That is a small, testable change and it comes
   before any diagram.
5. **Never change behaviour silently.** Defaults stay as today; every new control is off or empty until used.

**Staged build** (each stage ships alone and keeps the earlier end-to-end tests green).

| Stage | What the architect gets | Engine work needed |
|---|---|---|
| F1 | **Commitment marks** on every wish in the card, and the "not measured yet" count replaced by a named list | Expose per wish kind and generator the three-way status from existing code |
| F2 | **Wish ledger**: all wishes of an option, grouped by space, hard first; click a missed wish and the two cells highlight in the 3D view with a dashed line between them; a north arrow in the viewer (M21 note 7) | None; the report already carries the data |
| F3 | **Compare wishes across options**: a grid of wishes by options, met or missed, so the trade made by each option is visible and the options can be sorted by the wish the architect cares about | A small API shape for the grid; option signatures exist |
| F4 | **Wish authoring by sentence** in the brief editor: tags on spaces, group rules, a wish row builder, strength picker, and a site dial (north, hemisphere) | Reuse `POST /api/brief` for live validation; messages already plain |
| F5 | **Act on a result**: from a missed wish, "make this a must" or "relax it" and regenerate; a locked wish goes to the next run | A parameter on `/api/generate` to override one strength |
| F6 | **The diagram lens**: the brief's spaces and wishes drawn as a graph, with met edges solid and missed edges dashed with the shortfall, per option. This is the first half of the old M25 and is read-only | None; layout from networkx, seeded; positions in a sidecar |
| F7 | **The diagram editor** (M39): draw and edit the same graph; import (M41) afterwards | The BriefGraph and sidecar of the diagrams plan |

F1 to F3 are display work on data the engine already returns and could be done in about two weeks. F4 and F5
need small API changes. F6 and F7 are the larger build, and F7 should wait until F4 shows how architects use
sentences.

**How this meets the circulation work.** The Circulation panel of the integrated plan (§11: devices required,
allowed or no; `vary` rooms or circulation) and the wishes panel are two halves of one brief side. They should
share one tab ("Wishes and circulation"), and option cards grouped by circulation recipe should show the wish
ledger inside each recipe. A wish like "near a lobby" depends on the recipe, so the ledger must name the
recipe it was measured in.

**Gates for the front end.**

1. Every wish kind shows one of the three marks, and a test fixes the mark per kind and generator.
2. A card with a missed hard wish never shows it below soft ones.
3. Authoring a wish in the editor and generating gives the same options as the same wish written in YAML.
4. A brief with no wishes renders exactly as today (existing end-to-end tests unchanged).
5. The mocked and real-backend Playwright flows cover F1 to F5.

## 5. Decisions needed

1. Merge the kernel and CLI commits (`bd552f8`, `a8da0e7`) and the hospital and hotel programmes into `main` now?
2. Copy the diagrams plan to a tracked name, and accept M39 to M41 for the editor, zones and import?
3. Which wish kinds should be pursued by CP-SAT before the front end calls them "pursued" (`near`, `exterior`,
   `facade`)? Until then they are shown as *reported*.
4. Should authoring (F4) come before the compare grid (F3), if you want to put briefs in front of architects
   first?
5. Strength vocabulary. **Decided 2026-12-24: the SLP letters are the main vocabulary** (A, E, I, O, U, X, with XX for
   `never`), shown with their words on hover and in the editor. See §6.

## 6. Decisions taken on 2026-12-24

1. Merge the kernel, CLI and connected-group commits and the hospital and hotel programmes: yes (branch `kernel-and-programmes`).
2. Track the diagrams plan under a non-ignored name and number the editor, zones and import M39, M40, M41: yes.
3. CP-SAT pursues `near`, `exterior` and `facade`: yes, as M42 (more varied options expected; to be measured).
4. The compare grid (F3) comes before wish authoring (F4): yes.
5. The SLP letters are the main vocabulary: yes. Muther's scale is A absolutely necessary, E especially important, I important,
   O ordinary, U unimportant, X undesirable, XX prohibited. They map to `must`, `should` (weights 4, 2, 1), no wish, `avoid`
   and `never`. The card, the ledger and the editor show the letter first and the plain sentence beside it.
