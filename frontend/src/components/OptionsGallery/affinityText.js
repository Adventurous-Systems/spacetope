// The one sentence grammar for affinities (see PLAN 4.10): the option cards read report items with it, the brief editor
// reads what the architect wrote.
const WISH = {
  touch: (o) => `share a wall with ${o}`,
  near: (o, it) => `be within ${it.target} door${it.target === 1 ? '' : 's'} of ${o}`,
  apart: (o) => `stay apart from ${o}`,
  stack: (o) => `stack over or under ${o}`,
  same_level: (o) => `be on the same level as ${o}`,
  exterior: () => 'have an outside wall',
  ground: () => 'be on the ground level',
  top: () => 'be on the top level',
};
const SAY = { must: 'must', should: 'should', never: 'must not', avoid: 'should not' };
const SHOW = {
  m: (v) => `${v.toFixed(1)} m of wall`, m2: (v) => `${v.toFixed(1)} m² of wall`, share: (v) => `${v.toFixed(2)} overlap`,
  doors: (v) => `${v} doors`, levels: (v) => `${v} levels apart`, level: (v) => `level ${v}`,
};
const show = (it, v) => (v === null || v === undefined ? null : (SHOW[it.unit] || String)(v));

export const isHard = (it) => it.strength === 'must' || it.strength === 'never';

const SIDE = { N: 'north', E: 'east', S: 'south', W: 'west' };
const EQUATOR = { N: 'south', S: 'north' };

// What a facade wish asks for, in words. `sun` is orientation (the equator-facing side), not hours of sun.
export function facadeWish(it, site) {
  const m = (it.source || '').match(/facade ([NESW])$/);
  const side = it.side || (m ? m[1] : null);
  if (side === 'sun') {
    const eq = site && EQUATOR[site.hemisphere];
    return `face the sun side${eq ? ` (${eq})` : ''}`;
  }
  return `have a wall facing ${side ? (SIDE[side] || side) : 'a given side'}`;
}

// What the engine asks for when the brief gives no parameter (spacetope/affinity.py, DEFAULTS and RULE_PARAMS).
export const DEFAULT_PARAM = { touch: 0.9, near: 2, stack: 0.5, facade: 1, exterior: 1 };
export const CLUSTER_MIN = 0.001;   // a `cluster` rule asks for any shared wall at all

// A parameter is said only when it is not the default; `near` always says its doors in the wish itself.
function atLeast(it) {
  const t = it.target;
  if (t === null || t === undefined || it.kind === 'near' || !(it.kind in DEFAULT_PARAM)) return '';
  if (t === DEFAULT_PARAM[it.kind] || (it.kind === 'touch' && t === CLUSTER_MIN)) return '';
  return it.kind === 'stack' ? ` (at least ${t} overlap)` : ` (at least ${t} m)`;
}

// The wish alone, in words, with no result: "office_a should face the sun side".
export function wishText(it, site) {
  const other = it.others.length > 1 ? `any of ${it.others.join(', ')}` : it.others[0];
  const wish = it.kind === 'facade' ? facadeWish(it, site) : WISH[it.kind](other, it);
  return `${it.a} ${SAY[it.strength]} ${wish}${atLeast(it)}`;
}

// A group rule by tag, in the same words: "every wet space should share a wall with another wet space".
const RULE = {
  cluster: (r) => ['touch', `another ${r.tag} space`],
  stack: (r) => ['stack', `another ${r.tag} space`],
  same_level: (r) => ['same_level', `the first ${r.tag} space`],
  apart: (r) => ['apart', `every ${r.tag2 === null || r.tag2 === r.tag ? 'other ' : ''}${r.tag2 ?? r.tag} space`],
  near: (r) => ['near', `any ${r.tag2 === r.tag ? 'other ' : ''}${r.tag2} space`],
};
export function ruleText(r) {
  const [kind, other] = RULE[r.rule](r);
  const target = r.param ?? (r.rule === 'cluster' ? CLUSTER_MIN : DEFAULT_PARAM[kind]);
  return wishText({ kind, a: `every ${r.tag} space`, others: [other], strength: r.strength, target });
}

// The wish as a choice in the editor, before it has a partner.
const CHOICE = { near: 'be near (in doors)', facade: 'have a wall facing' };
export const kindLabel = (kind) => CHOICE[kind] || WISH[kind]('').trim();
export const sideLabel = (side) => (side === 'sun' ? 'the sun side (orientation only)' : SIDE[side]);

export function sentence(it, site) {
  // a miss of 'apart' (or a hit of never/avoid) is something that exists, so report what was found
  const found = it.kind === 'apart' || it.strength === 'never' || it.strength === 'avoid';
  const got = show(it, it.value);
  let detail = '';
  if (found) detail = got ? ` — found ${got}${it.by ? ` (${it.by})` : ''}` : '';
  else if (got) detail = ` — best ${got}, needs ${show(it, it.target)}${it.by ? ` (${it.by})` : ''}`;
  else if (it.unit) detail = ' — no route';
  return `${wishText(it, site)}${detail}`;
}

export const missed = (aff) => aff.items.filter((it) => it.met === false)
  .sort((x, y) => Number(isHard(y)) - Number(isHard(x)));

// The symmetry `orient.best` chose (id, r90, r180, r270, mx, mx_r90, ...), in plain words; nothing for the
// identity, and an unknown name is shown as it is.
export function turnedText(orientation) {
  const name = orientation && orientation.symmetry;
  if (!name || name === 'id' || name === 'identity') return null;
  const m = String(name).match(/^(mx)?_?(?:r(90|180|270))?$/);
  const how = m ? [m[1] && 'mirrored', m[2] && `turned ${m[2]}°`].filter(Boolean).join(' and ') : name;
  return `Turned to face the site: ${how}`;
}

// ---- SLP letters (Muther): the letter first, the plain word beside it (PLAN M19 maps A, E, I, O, X; XX is `never`)
const LETTER_WORD = {
  A: 'absolutely necessary (must)', E: 'especially important (should)', I: 'important (should)',
  O: 'ordinary (should)', U: 'unimportant (no wish)', X: 'undesirable (should not)', XX: 'prohibited (must not)',
};
// Weights of the letters that share the strength `should`; a wish without a weight counts 1.
export const STANDARD_WEIGHT = { E: 4, I: 2, O: 1 };
export const letterText = (letter) => `${letter} · ${LETTER_WORD[letter]}`;
export const letterOf = (it) => {
  if (it.strength === 'must') return 'A';
  if (it.strength === 'never') return 'XX';
  if (it.strength === 'avoid') return 'X';
  const w = it.weight ?? 1;
  return w >= 3 ? 'E' : w >= 2 ? 'I' : 'O';
};
export const letterTitle = (it) => letterText(letterOf(it));

// What the generator did with a wish: required (the verifier rejects a miss), pursued (searched on), reported (measured after).
export const COMMITMENT = {
  required: 'checked: an option that breaks it is rejected',
  pursued: 'searched on by this generator',
  reported: 'measured after the search only',
};
export const commitmentOf = (it) => it.commitment || null;
export const commitmentCounts = (aff) => {
  const out = { required: 0, pursued: 0, reported: 0 };
  for (const it of aff.items) if (out[it.commitment] !== undefined) out[it.commitment] += 1;
  return out;
};

// The items that could not be judged, by name, so "k not measured yet" says which.
export const unmeasuredItems = (aff) => aff.items.filter((it) => it.met === null || it.met === undefined);
export const unmeasuredNames = (aff) => unmeasuredItems(aff).map((it) => `${it.a} ${it.kind}`).join(', ');

// Every wish of an option, grouped by the space it belongs to; hard first inside a group, misses before hits.
export function ledger(aff) {
  const rank = (it) => Number(!isHard(it)) * 2 + Number(it.met !== false);
  const by = new Map();
  for (const it of aff.items) { if (!by.has(it.a)) by.set(it.a, []); by.get(it.a).push(it); }
  return [...by.entries()].sort(([x], [y]) => x.localeCompare(y))
    .map(([space, items]) => ({ space, items: [...items].sort((p, q) => rank(p) - rank(q)) }));
}

export const wishSpaces = (it) => [it.a, ...it.others];
export const wishKey = (it) => [it.kind, it.a, [...it.others].sort().join('+'), it.strength, it.side || ''].join('|');
