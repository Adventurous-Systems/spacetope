# The contract with programs that read spacetope

A program that uses spacetope can rely on two things: the command line, and the files `generate --save` writes. Both
belong to one contract, version **1**. Additive changes (a new key, a new optional argument) keep the number. A change
that breaks a reader raises it.

`spacetope --version` prints both versions as JSON: `{"spacetope": "0.0.1", "contract": 1}`.

## Output

Every command prints one JSON document on stdout. Everything else goes to stderr.

`spacetope generate BRIEF --out DIR --save` writes:

| File | Schema in `spacetope/schemas/` |
|---|---|
| `options.json`, every option, best first, with `"contract": 1` | `options.schema.json` |
| `option_00.brief.json`, the brief with its circulation written out as spaces | `brief.schema.json` |
| `option_00.placement.json`, one box per space in integer millimetres | `placement.schema.json` |
| `option_00.doors.json`, only for a brief with a `circulation` section | `doors.schema.json` |
| `option_00.brep`, `.selectors.json`, `.graph.json` | not in the contract yet |

- The schemas are JSON Schema draft 2020-12. `spacetope.contract.schema("options")` returns one.
- They allow keys they do not name, so a reader must ignore a key it does not know.
- **An option with `ok: false` must not be shown to an architect.** It is listed so that a reader can say why.
- `--options N` returns the best N of the options found. `N` above 8 also makes the generator look for more.

`spacetope export --per-space FILE.obj` writes one closed box per space, named after the space and grouped by its program
and tags. `--obj` still writes the merged complex, where a shared wall is one face.

## Added within version 1

| Where | Key | Meaning |
|---|---|---|
| brief, a space | `serves: [first, last]` | The levels the space stands on, for any program but `corridor`. It becomes one cell, its height follows from the levels, and its door is on the first one. Only `cpsat` places a space over more than one level. |
| brief, a space | `height_mode: minimum` | The height is one to clear, not a request the level height may override. When it needs more levels than the space stands on, the brief is refused until `serves` says which. |
| brief, a space | `h`, at least 2.2 | **Stricter since 2026-12-30:** a lower height is refused with `invalid_brief`. |
| brief, a space | `covered: false` | An open court or terrace, which does not count as covered ground. |
| brief, `site` | `coverage_max` | The ground in m² that the covered spaces of all levels together may lie over. |
| brief, `circulation` | `access: graph`, `entry` | Doors follow the contacts, and people come in where `entry` says. Only the beam takes such a brief. |
| brief, a contact | `{door: false}` | With `access: graph`, a shared wall without a door. |
| brief, a space | `through` | With `access: graph`, people may pass through this space to reach another. |
| brief | `grow`, `order_variants` | How the beam grows a plan, and how many ways it tries. |
| options, an option | `access`, `grow`, `order` | The access rule; for the beam also how the option was grown and the order of its spaces, one list per level. |
| brief, `circulation` | `network` | With `access: graph`, the circulation as passages and links: `kind` (`tree`, `ring`, `hubs`, `enfilade`, `courtyard`, `open`), `nodes`, `links`, and `round` or `court` for the middle of a ring or a courtyard. The passages are made as `corridor` spaces, the court as a `void`. |
| brief, `circulation.doors` | `open` | The width and height of an opening without a door leaf, between two linked passages. |
| options, `checks` | `required_contacts`, `bands` | Every contact the brief requires is a shared face; every space is inside its size band and clears the height rules. An option that fails one has `ok: false`. |
| options, `checks` | `network` | Only when the brief has a network: every link is there and of the right kind, and a ring or a courtyard is closed. |
| options, a door | `kind: open` | An opening without a leaf. |
| options, `analysis` | `network` | With `access: graph`: rings, branching, and the shares of corridor and of rooms people pass through. It does not take part in the ranking. |
| options, `scores` | `coverage_m2` | The exact figure, only when the brief has a limit. It does not take part in the ranking. |

An option over `coverage_max` fails the `constraints` check, so it has `ok: false`. `cpsat` keeps to the limit with a safe
bound, so it can miss a layout that is just under the limit, and an `infeasible` answer then holds for that bound.

The command `spacetope field` was removed on 2026-12-30. It wrote none of the files above and no known reader used it, so
the number stays. `site.boundary` and `site.setback`, which only that command read, are still accepted.

`sets` in a brief (2026-12-30) is additive in the same way as `groups`: read by `spacetope volume`, refused by `generate` with a sentence.

`circulation: {form: ...}` in a brief (2026-12-31) is additive: `spacetope volume` and `generate --generator forms` read it; the other generators lay the brief out as before and say so in a
warning.

`generate --generator forms` (2027-01-01) is additive: options whose circulation differs. Every option has corridor pieces of its own, so read its own `option_NN.brief.json`, not that of
another option. An option's `generator` is the one that placed its rooms, `beam` or `cpsat`; `analysis.forms` names the form on each level and `analysis.coherence` how it was ranked. The
order is the most coherent of every form first, then others.

`contact_wall: 1.1` in a brief (2027-01-01) is additive: two spaces with a named contact share at least that much wall, in metres, or a floor. Without it a shared face of any width
counts, as before. `forms` sets it to a door and its two jambs when the brief does not.

`walls: follow` in a brief (2026-12-31) is additive: only `spacetope volume` reads it.

`groups` in a brief (2026-12-30) is an additive section: a brief without it reads as before. `spacetope volume` reads it; `generate` refuses such a brief as
invalid. A brief made only of groups needs no `spaces`.

## Errors

A run that gives no result an architect can use has an `error` object and an exit code of its own:

```json
{"error": {"kind": "invalid_brief", "messages": ["level 1 is not served by any stair"]}}
```

| Exit code | `kind` | Meaning |
|---|---|---|
| 0 | | Done. |
| 1 | | `realise`: the placement does not verify. Any command: a crash, with a traceback on stderr and no JSON. |
| 2 | | The command line itself cannot be read. No JSON. |
| 3 | `invalid_brief` | The brief cannot be read, or does not validate. `problems` then adds a code and a severity to each message. |
| 4 | `unsupported` | The request cannot be carried out as asked: a generator that cannot take this brief, a bad placement file or argument. |
| 5 | `infeasible` | Proven: no layout exists. For `cpsat` the proof covers the levels it gave to spaces that name none, and its safe bound when the brief limits coverage. |
| 6 | `not_found` | The search ended without an option that passes every check. One may exist. |
| 7 | `timeout` | `cpsat` ran out of time before it found a layout or proved there is none. |

`generate` and `floors` print their usual summary beside the `error` for kinds 5 to 7.

Before contract 1 a brief that did not validate gave `{"invalid_brief": [...]}` or `{"error": "text"}` with exit code 2,
a brief that did not load gave a traceback, and a search without a result gave exit code 1.

## Repeatable runs

`beam`, `treemap` and `dual` give the same options for the same brief and seed. `cpsat` does not, unless it is run with
`--deterministic`. It then uses one worker and measures its budget in work done, not in seconds.

Measured on 2026-12-29 with OR-Tools 9.15 on an Apple Silicon Mac, `time_limit` 20, seed 0. "Same" compares three runs,
one alone and two at once:

| Fixture | Default, 8 workers | `--deterministic` | Same |
|---|---|---|---|
| `eight_rooms_corridor` | 7.8 s, 8 options | 16.9 s, 8 options | yes |
| `two_levels_stair` | 4.6 s, 8 | 6.2 s, 8 | yes |
| `gallery_rich` | 13.1 s, 8 | 18.6 s, 7 | yes |
| `house_ground` | 1.7 s, 8 | 2.8 s, 8 | yes |
| `school_l_corridor` | 21.7 s, 7 | 13.5 s, 3 | yes |
| `clinic` | 6.1 s, 8 | 17.4 s, 8 | yes |

The best option scored within 0.14 of the default run's on every fixture (the scores are near 29). There is no
wall-clock limit in this mode, so a busy machine takes longer rather than returning something else. Results are not
promised to be the same on another processor or with another OR-Tools version.

## Goldens

`tests/golden/contract_1/` holds the files of four fixtures, written by spacetope and checked by
`tests/gates/test_m18a.py`. A consumer can copy them and test its reader against them. They leave out the BREP,
selector and graph files that `saved` names.
