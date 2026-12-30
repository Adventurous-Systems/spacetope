import { useEffect, useMemo, useRef, useState } from 'react';
import useAppStore from '../../stores/appStore';
import { CLUSTER_MIN, DEFAULT_PARAM, kindLabel, letterOf, letterText, ruleText, sideLabel, wishText } from '../OptionsGallery/affinityText';
import { Letter, NorthArrow } from '../OptionsGallery/marks';
import { LETTERS, PAIR_KINDS, PARAM, RULES, RULE_KIND, SIDES, SITE_KINDS, allTags, asItem, entryAt, hasWishes, isPair, legacyExterior,
  oddWeight, parseTags, putWish, removeWish, setSite, setTags, siteOf, wishRows, withLetter } from './wishModel';
import './Wishes.css';

const PARAM_LABEL = { min: 'at least (m)', depth: 'within (doors)', overlap: 'overlap (share)' };
const PARAM_STEP = { min: 0.1, depth: 1, overlap: 0.1 };
const SITE_SHOWN = ['north', 'hemisphere'];

const say = (draft, site) => (draft.group ? ruleText(draft) : wishText(asItem(draft), site));
const withCurrent = (list, value) => (value === undefined || list.includes(value) ? list : [value, ...list]);   // a name that is gone stays visible

function Field({ label, wide, children }) {
  return <label className={`wishes__field ${wide ? 'wishes__field--wide' : ''}`}><span>{label}</span>{children}</label>;
}

function Pick({ label, wide, value, onChange, options, testid, inputRef }) {
  return (
    <Field label={label} wide={wide}>
      <select ref={inputRef} value={value ?? ''} onChange={(e) => onChange(e.target.value)} data-testid={testid}>
        {options.map((o) => { const [v, text] = Array.isArray(o) ? o : [o, o]; return <option key={v} value={v}>{text}</option>; })}
      </select>
    </Field>
  );
}

function Problems({ items }) {
  return items.map((p, i) => (
    <div key={i} className={`brief__problem brief__problem--${p.severity || 'error'}`} data-testid="wish-problem">{p.message}</div>
  ));
}

/** The row builder: subject, strength, kind, partner or tag group and the parameter, read back as a sentence. */
function WishForm({ start, editing, spaces, names, tags, site, onSave, onCancel }) {
  const [d, setD] = useState(start);
  const first = useRef(null);
  useEffect(() => { first.current?.focus(); }, []);
  const set = (p) => setD((cur) => ({ ...cur, ...p }));

  const setKind = (kind) => set({ kind, param: undefined, other: isPair(kind) ? d.other ?? names.find((n) => n !== d.a) : undefined,
    side: kind === 'facade' ? d.side ?? 'sun' : undefined });
  const setRule = (key) => {
    const [rule, count] = key.split(':');
    set({ rule, param: undefined, tag2: count === '2' ? d.tag2 ?? tags.find((t) => t !== d.tag) ?? d.tag : null });
  };
  // only a space of the brief can carry a site wish; a generated corridor or shaft relates to other spaces only
  const setSubject = (a) => (spaces.includes(a) || isPair(d.kind) ? set({ a })
    : set({ a, kind: 'near', param: undefined, side: undefined, other: names.find((n) => n !== a) }));
  const setGroup = (group) => {
    const { strength, weight, none } = d;
    setD({ ...(group ? newRule(tags) : newWish(names)), strength, weight, none });
  };

  const kind = d.group ? RULE_KIND[d.rule] : d.kind;
  const param = PARAM[kind] && !(d.group && kind === 'apart') ? PARAM[kind] : null;
  const usual = d.group && d.rule === 'cluster' ? CLUSTER_MIN : DEFAULT_PARAM[kind];
  const kinds = [...PAIR_KINDS, ...(spaces.includes(d.a) || !isPair(d.kind) ? SITE_KINDS : [])].map((k) => [k, kindLabel(k)]);
  const ruleOptions = RULES.map(([rule, n]) => [`${rule}:${n}`,
    `${kindLabel(RULE_KIND[rule])} ${rule === 'same_level' ? 'the first of the group' : n === 2 ? 'another group' : 'others of the group'}`]);
  const ready = d.group ? !!d.tag : !isPair(d.kind) || !!d.other;

  return (
    <form className="wishes__form" data-testid="wish-form" noValidate aria-label={editing ? 'Edit wish' : 'New wish'}
          onSubmit={(e) => { e.preventDefault(); if (ready && (editing || !d.none)) onSave(d); }}
          onKeyDown={(e) => { if (e.key === 'Escape') onCancel(); }}>
      <Pick label="about" inputRef={first} value={d.group ? 'group' : 'space'} onChange={(v) => setGroup(v === 'group')} testid="wish-about"
            options={[['space', 'one space'], ['group', 'every space with a tag']]} />
      {d.group
        ? <Pick label="tag" value={d.tag} onChange={(tag) => set({ tag })} testid="wish-tag" options={withCurrent(tags, d.tag)} />
        : <Pick label="space" value={d.a} onChange={setSubject} testid="wish-a" options={withCurrent(names, d.a)} />}
      <Pick wide label="strength" value={d.none ? 'U' : letterOf(d)} onChange={(l) => setD(withLetter(d, l))} testid="wish-strength"
            options={LETTERS.map((l) => [l, letterText(l)])} />
      {d.group
        ? <Pick wide label="wish" value={`${d.rule}:${d.tag2 === null ? 1 : 2}`} onChange={setRule} testid="wish-rule" options={ruleOptions} />
        : <Pick wide label="wish" value={d.kind} onChange={setKind} testid="wish-kind" options={kinds} />}
      {d.group && d.tag2 !== null && <Pick label="other tag" value={d.tag2} onChange={(tag2) => set({ tag2 })} testid="wish-tag2" options={withCurrent(tags, d.tag2)} />}
      {!d.group && isPair(d.kind) && <Pick label="other space" value={d.other} onChange={(other) => set({ other })} testid="wish-other" options={withCurrent(names, d.other)} />}
      {!d.group && d.kind === 'facade' && <Pick label="side" value={d.side} onChange={(side) => set({ side })} testid="wish-side" options={SIDES.map((s) => [s, sideLabel(s)])} />}
      {param && (
        <Field label={PARAM_LABEL[param]}>
          <input type="number" step={PARAM_STEP[param]} value={d.param ?? ''} placeholder={usual === CLUSTER_MIN ? 'any' : String(usual)} data-testid="wish-param"
                 onChange={(e) => set({ param: e.target.value === '' ? undefined : parseFloat(e.target.value) })} />
        </Field>
      )}
      {d.side === 'sun' && !d.group && <p className="wishes__note">The sun side is the one that faces the equator. It is orientation only, not hours of sun.</p>}
      <p className="wishes__preview" data-testid="wish-preview">
        {!ready ? (d.group ? 'Put a tag on a space first.' : 'This wish needs a second space.')
          : d.none ? (editing ? 'U is no wish: saving takes this one out.' : 'U is no wish: there is nothing to add.') : say(d, site)}
      </p>
      <div className="brief__row">
        <button type="submit" className="primary" disabled={!ready || (d.none && !editing)} data-testid="wish-save">{editing ? 'Save wish' : 'Add wish'}</button>
        <button type="button" onClick={onCancel} data-testid="wish-cancel">Cancel</button>
      </div>
    </form>
  );
}

const newWish = (names) => ({ a: names[0], kind: 'near', other: names[1], strength: 'should', weight: undefined, param: undefined });
const newRule = (tags) => ({ group: true, rule: 'cluster', tag: tags[0], tag2: null, strength: 'should', weight: undefined, param: undefined });

/** Tags of one space as text. The text is kept as typed ("wet, ") while the brief gets the tags it means. */
function TagInput({ name, tags, onChange }) {
  const [text, setText] = useState(tags.join(', '));
  const plain = tags.every((t) => t && !t.includes(',') && t === t.trim());
  useEffect(() => { setText((cur) => (parseTags(cur).join() === tags.join() ? cur : tags.join(', '))); }, [tags]);
  return (
    <Field label={name}>
      <input value={text} disabled={!plain} placeholder="no tags" title={plain ? 'tags, separated by commas' : 'these tags hold commas or spaces at the ends: kept as written'}
             onChange={(e) => { setText(e.target.value); onChange(parseTags(e.target.value)); }} data-testid="tag-input" />
    </Field>
  );
}

function Site({ brief, setBrief, problems }) {
  const site = brief.site;
  const { north, hemisphere } = site || {};
  const kept = Object.keys(site || {}).filter((k) => !SITE_SHOWN.includes(k));
  const readable = north === undefined || typeof north === 'number';
  return (
    <div data-testid="site-control">
      <div className="brief__sub">Site</div>
      <div className="wishes__site">
        <Field label="north (° clockwise)">
          <input type="number" step="5" title="degrees clockwise from the top of the plan" value={readable ? north ?? '' : ''} placeholder="0" data-testid="site-north"
                 onChange={(e) => setBrief(setSite(brief, 'north', e.target.value === '' ? undefined : parseFloat(e.target.value)))} />
        </Field>
        <Pick label="hemisphere" value={hemisphere ?? ''} testid="site-hemisphere"
              onChange={(v) => setBrief(setSite(brief, 'hemisphere', v || undefined))}
              options={withCurrent(['', 'N', 'S'], hemisphere).map((h) => [h, { '': 'not given (northern)', N: 'northern', S: 'southern' }[h] ?? String(h)])} />
        {site && <NorthArrow deg={siteOf(brief).north} />}
      </div>
      {!readable && <p className="wishes__note" data-testid="site-kept">north is written as {JSON.stringify(north)}: kept as written until you type a number</p>}
      {kept.length > 0 && <p className="wishes__note" data-testid="site-kept">The site also has {kept.join(', ')}: not shown here, kept as written.</p>}
      <Problems items={problems} />
    </div>
  );
}

const CHECKED = { checking: 'checking…', ok: 'checked: the engine can read every wish', problems: 'the engine has a problem with this brief' };

/** Wishes by sentence (F4): tags, wishes, group rules and the site. Closed and empty until the brief has any. */
export default function Wishes({ names: given }) {
  const brief = useAppStore((s) => s.brief);
  const setBrief = useAppStore((s) => s.setBrief);
  const problems = useAppStore((s) => s.problems);
  const warnings = useAppStore((s) => s.warnings);
  const check = useAppStore((s) => s.check);
  const [open, setOpen] = useState(hasWishes(brief));
  const [form, setForm] = useState(null);   // { loc, entry, draft }; loc null for a new wish
  const addButton = useRef(null);

  // a chained corridor is several spaces; a wish has to name one of them
  const names = useMemo(() => {
    const n = brief.circulation?.corridor?.segments || 1;
    return n > 1 ? given.flatMap((x) => (/^corridor_\d+$/.test(x) && !brief.spaces.some((s) => s.name === x)
      ? Array.from({ length: n }, (_, i) => `${x}_${i + 1}`) : [x])) : given;
  }, [brief, given]);
  const rows = useMemo(() => wishRows(brief), [brief]);
  const tags = allTags(brief);
  const site = siteOf(brief);
  const legacy = legacyExterior(brief);
  const located = [...problems, ...warnings].filter((p) => p.where);
  const about = (loc) => located.filter((p) => p.where.some((w) => !w.site && w.space === loc.space && w.index === loc.index));
  const editing = form && form.loc && entryAt(brief, form.loc) === form.entry ? form.loc : null;   // the wish may have gone meanwhile
  const showForm = form && (form.loc === null || editing);

  const close = () => { setForm(null); setTimeout(() => addButton.current?.focus(), 0); };
  const save = (draft) => { setBrief(draft.none ? removeWish(brief, form.loc) : putWish(brief, form.loc, draft)); close(); };
  const formView = showForm && (
    <WishForm key={form.loc ? `${form.loc.space}:${form.loc.index}` : 'new'} start={form.draft} editing={!!form.loc} spaces={brief.spaces.map((s) => s.name)}
              names={names} tags={tags} site={site} onSave={save} onCancel={close} />
  );

  return (
    <details className="wishes" open={open} onToggle={(e) => setOpen(e.currentTarget.open)} data-testid="wishes">
      <summary><h3>Wishes and site ({rows.length})</h3></summary>

      <details className="wishes__tags" onToggle={(e) => e.stopPropagation()} data-testid="tags">
        <summary>Tags on spaces{tags.length ? `: ${tags.map((t) => `${t} (${brief.spaces.filter((s) => s.tags?.includes(t)).length})`).join(', ')}` : ''}</summary>
        <p className="wishes__note">Free words, separated by commas. A group rule speaks to every space with a tag.</p>
        {brief.spaces.map((s, i) => <TagInput key={i} name={s.name} tags={s.tags || []} onChange={(t) => setBrief(setTags(brief, i, t))} />)}
      </details>

      <ul className="wishes__list" data-testid="wish-list">
        {rows.map((r) => {
          const key = `${r.loc.space}:${r.loc.index}`;
          const text = r.draft ? say(r.draft, site) : null;
          const odd = r.draft && oddWeight(r.draft);
          return (
            <li key={key} className="wishes__row" data-testid="wish-row">
              {editing && editing.space === r.loc.space && editing.index === r.loc.index ? formView : (
                <div className="wishes__line">
                  {r.draft ? <Letter it={r.draft} /> : <span className="wish__letter" aria-hidden="true">?</span>}
                  <span className="wishes__text">
                    {r.draft ? <span data-testid="wish-sentence">{text}</span>
                      : <span data-testid="wish-kept">{r.owner ? `${r.owner}: ` : ''}<code>{JSON.stringify(r.entry)}</code> cannot be shown here: kept as written</span>}
                    {r.draft && <span className="wishes__word">{letterText(letterOf(r.draft)).split(' · ')[1]}{odd !== null ? `, weight ${odd}` : ''}</span>}
                  </span>
                  {r.draft && <button type="button" aria-label={`Edit: ${text}`} onClick={() => setForm({ loc: r.loc, entry: r.entry, draft: r.draft })} data-testid="wish-edit">edit</button>}
                  <button type="button" aria-label={`Remove: ${text ?? JSON.stringify(r.entry)}`} title="remove" data-testid="wish-remove"
                          onClick={() => { setBrief(removeWish(brief, r.loc)); close(); }}>×</button>
                </div>
              )}
              <Problems items={about(r.loc)} />
            </li>
          );
        })}
      </ul>
      {legacy.length > 0 && (
        <p className="wishes__note" data-testid="wish-legacy">
          Also asked, as wishes.exterior in the brief (kept as written): {legacy.join(', ')} should have an outside wall.
        </p>
      )}
      {showForm && !editing && formView}
      <button type="button" ref={addButton} onClick={() => setForm({ loc: null, draft: newWish(names) })} disabled={names.length === 0} data-testid="add-wish">+ wish</button>

      <Site brief={brief} setBrief={setBrief} problems={located.filter((p) => p.where.some((w) => w.site))} />
      <div className="wishes__check" role="status" data-testid="wish-check">{check ? CHECKED[check] || check : ''}</div>
    </details>
  );
}
