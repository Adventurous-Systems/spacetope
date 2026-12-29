// Written affinities <-> the rows and the form of the brief editor. No sentences here: those are in affinityText.js.
// The brief stays the only state. An entry this module cannot read in full is left exactly as it was written.
import { DEFAULT_PARAM, STANDARD_WEIGHT, letterOf } from '../OptionsGallery/affinityText';

export const PAIR_KINDS = ['near', 'touch', 'apart', 'stack', 'same_level'];
export const SITE_KINDS = ['facade', 'exterior', 'ground', 'top'];
export const SIDES = ['N', 'E', 'S', 'W', 'sun'];
export const LETTERS = ['A', 'E', 'I', 'O', 'U', 'X', 'XX'];
// a rule of the engine and whether it relates one tag group or two; `apart` can do both
export const RULES = [['cluster', 1], ['stack', 1], ['same_level', 1], ['apart', 1], ['apart', 2], ['near', 2]];
export const RULE_KIND = { cluster: 'touch', stack: 'stack', same_level: 'same_level', apart: 'apart', near: 'near' };
export const PARAM = { touch: 'min', near: 'depth', stack: 'overlap', facade: 'min', exterior: 'min' };
const STRENGTHS = ['must', 'should', 'avoid', 'never'];
const SLP = { A: ['must'], E: ['should', 4], I: ['should', 2], O: ['should'], X: ['avoid'], XX: ['never'] };

export const isPair = (kind) => PAIR_KINDS.includes(kind);
const isObject = (e) => e !== null && typeof e === 'object' && !Array.isArray(e);
const isNumber = (v) => typeof v === 'number' && Number.isFinite(v);

/** Strength, weight and parameter of an entry whose other keys are `own`; null when any part cannot be shown. */
function common(entry, own, param) {
  if (Object.keys(entry).some((k) => !own.includes(k) && k !== 'strength' && k !== 'weight' && k !== param)) return null;
  const strength = entry.strength ?? 'should';
  if (!STRENGTHS.includes(strength)) return null;
  if ('weight' in entry && !(isNumber(entry.weight) && entry.weight > 0)) return null;
  if (param && param in entry && !isNumber(entry[param])) return null;
  return { strength, weight: entry.weight, param: param ? entry[param] : undefined };
}

function readSpaceEntry(owner, entry) {
  if (!isObject(entry)) return null;
  const kinds = [...PAIR_KINDS, ...SITE_KINDS].filter((k) => k in entry);
  if (kinds.length !== 1) return null;
  const kind = kinds[0];
  const v = entry[kind];
  if (isPair(kind) ? typeof v !== 'string' : kind === 'facade' ? !SIDES.includes(v) : v !== true) return null;
  const rest = common(entry, [kind], PARAM[kind]);
  return rest && { a: owner, kind, ...(isPair(kind) ? { other: v } : {}), ...(kind === 'facade' ? { side: v } : {}), ...rest };
}

const isTexts = (v, n) => Array.isArray(v) && v.length === n && v.every((t) => typeof t === 'string');

function readTopEntry(entry) {
  if (!isObject(entry)) return null;
  if ('rule' in entry) {
    const { rule } = entry;
    if (!Object.hasOwn(RULE_KIND, rule)) return null;
    const two = rule === 'near' || (rule === 'apart' && 'tags' in entry);
    if (two ? !isTexts(entry.tags, 2) : typeof entry.tag !== 'string') return null;
    const rest = common(entry, ['rule', two ? 'tags' : 'tag'], rule === 'apart' || rule === 'same_level' ? undefined : PARAM[RULE_KIND[rule]]);
    return rest && { group: true, rule, tag: two ? entry.tags[0] : entry.tag, tag2: two ? entry.tags[1] : null, ...rest };
  }
  if (!isTexts(entry.between, 2) || !isPair(entry.kind)) return null;
  const rest = common(entry, ['between', 'kind'], PARAM[entry.kind]);
  return rest && { a: entry.between[0], kind: entry.kind, other: entry.between[1], ...rest };
}

/** Every written wish in the order the engine reads them. `loc` says where it is: a space index (null for the brief) and
 *  a position in that list. `draft` is null for an entry the editor cannot show. */
export function wishRows(brief) {
  const row = (space, index, entry, draft, owner) => ({ loc: { space, index }, entry, draft, owner });
  return [
    ...brief.spaces.flatMap((s, i) => (s.affinities || []).map((e, k) => row(i, k, e, readSpaceEntry(s.name, e), s.name))),
    ...(brief.affinities || []).map((e, k) => row(null, k, e, readTopEntry(e), null)),
  ];
}

export const hasWishes = (brief) => !!brief && (brief.site != null || (brief.affinities || []).length > 0
  || brief.spaces.some((s) => (s.tags || []).length > 0 || (s.affinities || []).length > 0));

/** Spaces that ask for an outside wall in the older form, `wishes.exterior`; the engine reads it as an O wish. */
export const legacyExterior = (brief) => brief.spaces
  .filter((s) => s.wishes?.exterior && !(s.affinities || []).some((e) => isObject(e) && 'exterior' in e)).map((s) => s.name);

export const allTags = (brief) => [...new Set(brief.spaces.flatMap((s) => s.tags || []))].sort();

/** Strength and weight of a letter. A letter that is already the draft's changes nothing, so an unusual weight survives. */
export function withLetter(draft, letter) {
  if (letter === 'U') return { ...draft, none: true };
  const { none, ...rest } = draft;
  if (letterOf(rest) === letter) return rest;
  const [strength, weight] = SLP[letter];
  return { ...rest, strength, weight };
}

export const oddWeight = (draft) => (draft.weight !== undefined && draft.weight !== (STANDARD_WEIGHT[letterOf(draft)] ?? 1) ? draft.weight : null);

/** The draft as a report item, which is what the sentence grammar reads. */
export const asItem = (d) => ({ kind: d.kind, a: d.a, others: d.other === undefined ? [] : [d.other], strength: d.strength,
  weight: d.weight, side: d.side, target: d.param ?? DEFAULT_PARAM[d.kind] ?? null });

function writeEntry(d, between) {
  const rest = { strength: d.strength, ...(d.weight !== undefined ? { weight: d.weight } : {}) };
  const kind = d.group ? RULE_KIND[d.rule] : d.kind;
  if (d.param !== undefined && PARAM[kind]) rest[PARAM[kind]] = d.param;
  if (d.group) return { ...(d.tag2 !== null ? { tags: [d.tag, d.tag2] } : { tag: d.tag }), rule: d.rule, ...rest };
  if (between) return { between: [d.a, d.other], kind: d.kind, ...rest };
  return { [d.kind]: isPair(d.kind) ? d.other : d.kind === 'facade' ? d.side : true, ...rest };
}

const listAt = (brief, space) => (space === null ? brief.affinities : brief.spaces[space]?.affinities) || [];
export const entryAt = (brief, loc) => listAt(brief, loc.space)[loc.index];

/** An object with `key` set, or without it when there is nothing to say: a brief without wishes stays as it was. */
const withList = (obj, key, list) => {
  const { [key]: _old, ...rest } = obj;
  return list.length ? { ...obj, [key]: list } : rest;
};
const setList = (brief, space, list) => (space === null ? withList(brief, 'affinities', list)
  : { ...brief, spaces: brief.spaces.map((s, i) => (i === space ? withList(s, 'affinities', list) : s)) });

export const removeWish = (brief, loc) => setList(brief, loc.space, listAt(brief, loc.space).filter((_, k) => k !== loc.index));

/** Adds a wish (`loc` null) or replaces the one at `loc`, which stays in its place unless its new subject lives elsewhere.
 *  A wish about a space is written on the space; one about a generated corridor or shaft can only be a `between`. */
export function putWish(brief, loc, draft) {
  const owner = draft.group ? -1 : brief.spaces.findIndex((s) => s.name === draft.a);
  const top = owner < 0 || (loc !== null && loc.space === null && isPair(draft.kind));
  const space = top ? null : owner;
  const entry = writeEntry(draft, top);
  if (loc && loc.space === space) return setList(brief, space, listAt(brief, space).map((e, k) => (k === loc.index ? entry : e)));
  const base = loc ? removeWish(brief, loc) : brief;
  return setList(base, space, [...listAt(base, space), entry]);
}

const names = (e) => (isObject(e) ? [...PAIR_KINDS.map((k) => e[k]), ...(Array.isArray(e.between) ? e.between : [])] : []);

/** The brief without the wishes that name a space which is going away, as its contacts go. */
export function pruneWishes(brief, name) {
  const keep = (list) => list.filter((e) => !names(e).includes(name));
  const trim = (obj) => (obj.affinities ? withList(obj, 'affinities', keep(obj.affinities)) : obj);
  return trim({ ...brief, spaces: brief.spaces.map(trim) });
}

export const parseTags = (text) => [...new Set(text.split(',').map((t) => t.trim()).filter(Boolean))];
export const setTags = (brief, i, tags) => ({ ...brief, spaces: brief.spaces.map((s, j) => (j === i ? withList(s, 'tags', tags) : s)) });

/** One value of the site block; `undefined` takes it out, and an empty block goes too. Other keys are not touched. */
export function setSite(brief, key, value) {
  const { [key]: _old, ...others } = brief.site || {};
  const site = value === undefined ? others : { ...(brief.site || {}), [key]: value };
  const { site: _site, ...rest } = brief;
  return Object.keys(site).length ? { ...brief, site } : rest;
}

/** North and hemisphere as the engine reads them, for the sentences; nothing when the brief has no site. */
export const siteOf = (brief) => (brief.site ? { north: isNumber(brief.site.north) ? brief.site.north : 0, hemisphere: brief.site.hemisphere === 'S' ? 'S' : 'N' } : undefined);
