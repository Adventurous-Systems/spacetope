import { create } from 'zustand';

const post = async (path, body) => {
  const res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data?.detail;
    throw new Error(typeof detail === 'string' ? detail : detail?.problems?.map((p) => p.message).join('; ') || detail?.message || `${res.status}`);
  }
  return data;
};

/** Volume mode: bodies on springs in a void. The server floats them and cuts storey cells; only the newest request counts. */
const plain = { editing: false, leg: null, past: [], drag: null, told: null };
let asking = false;       // one edit at a time goes to the server; of those that come meanwhile only the newest counts
let newest = null;
let letGo = false;        // the pointer was let go while an answer was still on its way

const useVolumeStore = create((set, get) => ({
  fixtures: [],
  brief: null,
  origin: null,           // an option of rooms opened here: { index, layout, result }; every new arrangement begins from it
  kind: 'power',
  seed: 0,
  result: null,
  pins: [],
  scales: {},
  selected: null,
  storey: null,           // sets and departments: one storey shown alone, or null for all
  show: { bodies: true, cells: true, springs: true },
  busy: false,
  queued: null,
  error: null,
  sketch: null,
  sketching: false,
  options: [],            // several buildings for this brief, see findOptions
  finding: false,
  editing: false,         // walls and corridors can be dragged; one storey, seen from above
  style: 'shift',         // what dragging a corridor's middle line does: shift | jog | bend
  adjust: true,           // the other walls make up for a drag
  whole: false,           // a dragged wall takes everything in its line along
  leg: null,              // the corridor leg picked last: { space, leg }
  past: [],               // plans before each edit, newest last
  drag: null,             // the plan a drag began from
  told: null,             // what became of the last edit

  loadFixtures: async () => {
    try { set({ fixtures: await (await fetch('/api/volume/fixtures')).json() }); } catch (e) { set({ error: e.message }); }
  },
  loadFixture: async (name) => {
    const brief = await (await fetch(`/api/volume/fixtures/${name}`)).json();
    set({ brief, origin: null, result: null, options: [], pins: [], scales: {}, selected: null, storey: null, sketch: null, error: null, ...plain });
    get().solve({ fresh: true });
  },
  /** An option of rooms, shown as it is. Resolves to false when it could not be opened. */
  openOption: async (jobId, index) => {
    try {
      const { brief, layout, result } = await post('/api/volume/from-option', { job_id: jobId, index });
      set({ brief: { ...brief, name: `${brief.name} #${index}` }, origin: { index, layout, result }, result, options: [], seed: 0, pins: [], scales: {}, selected: null, storey: null,
            sketch: null, error: null, ...plain });
      return true;
    } catch (e) { set({ error: e.message }); return false; }
  },
  backToOption: () => set({ result: get().origin.result, selected: null, storey: null, ...plain }),
  solve: async ({ fresh = false, positions = null, relax = true } = {}) => {
    const wish = { fresh, positions, relax };
    if (get().busy) { set({ queued: wish }); return; }
    const { brief, origin, kind, seed, result, pins, scales } = get();
    if (!brief) return;
    set({ busy: true, error: null });
    try {
      const start = fresh || !Object.keys(result?.positions || {}).length ? positions : positions || result.positions;
      const out = await post('/api/volume/solve', origin ? { brief, kind: 'sets', seed, layout: origin.layout } : { brief, kind, seed, relax, positions: start, pins: start ? pins : [], scales });
      if (get().brief === brief) set({ result: out, sketch: null, past: [], told: null, leg: null });      // another brief may have been opened meanwhile
    } catch (e) { set({ error: e.message }); }
    const queued = get().queued;
    set({ busy: false, queued: null });
    if (queued) get().solve(queued);
  },
  setKind: (kind) => { set({ kind, selected: null, storey: null }); get().solve(kind === 'sets' ? { fresh: true } : { relax: false }); },
  setSeed: (seed) => { set({ seed, pins: [] }); if (!get().origin) get().solve({ fresh: true }); },      // from an option, only when asked
  /** What form circulation should have; null leaves it open. A path the brief draws is let go. */
  setForm: (form) => {
    const { brief } = get(); const names = new Set(brief.spaces.map((q) => q.name));
    const { form: _, ...rest } = brief.circulation || {};
    const wide = brief.paths?.length ? { corridor: { w: Math.max(...brief.paths.map((q) => q.width || 0)), ...rest.corridor } } : {};
    const circulation = { ...rest, ...wide, ...(form ? { form } : {}) };
    set({ brief: { ...brief, circulation, paths: [], contacts: (brief.contacts || []).filter((c) => names.has(c[0]) && names.has(c[1])) }, kind: 'sets', selected: null, options: [], ...plain });
    get().solve({ fresh: true });
  },
  findOptions: async () => {
    const { brief, seed } = get();
    set({ finding: true, error: null });
    try {
      const { options } = await post('/api/volume/options', { brief, seed });
      if (get().brief === brief) { set({ options, kind: 'sets' }); get().showOption(0); }
    } catch (e) { set({ error: e.message }); }
    set({ finding: false });
  },
  showOption: (i) => set({ result: get().options[i], selected: null, storey: null, sketch: null, ...plain }),
  /** square, or follow: the walls take the directions of the site. */
  setWalls: (walls) => { set({ brief: { ...get().brief, walls }, selected: null }); get().solve({ fresh: true }); },
  select: (selected) => set({ selected }),
  setStorey: (storey) => set({ storey }),
  toggle: (what) => set({ show: { ...get().show, [what]: !get().show[what] } }),
  /** Inflate or deflate one body; the rest answer from where they are. */
  inflate: (name, factor) => { set({ scales: { ...get().scales, [name]: factor } }); get().solve(); },
  /** A body dropped somewhere: it is pinned there and the others settle round it. */
  moveBody: (name, xyz) => {
    const positions = { ...get().result.positions, [name]: xyz };
    set({ pins: [...new Set([...get().pins, name])] });
    get().solve({ positions });
  },
  shiftStorey: (name, by) => {
    const { result } = get();
    const b = result.bodies.find((x) => x.name === name);
    get().moveBody(name, [b.x, b.y, b.z + by * result.level_height]);
  },
  unpin: () => { set({ pins: [] }); get().solve(); },
  freeSketch: async () => {
    const { brief, seed, result, scales } = get();
    if (!result) return;
    set({ sketching: true, error: null });
    try { set({ sketch: await post('/api/volume/free', { brief, seed, positions: result.positions, scales }) }); } catch (e) { set({ error: e.message }); }
    set({ sketching: false });
  },
  setEditing: (editing) => set({ editing, leg: null, told: null, selected: null, storey: editing ? get().storey ?? 0 : get().storey }),
  setTool: (tool) => set(tool),
  pickLeg: (leg) => set({ leg }),
  /** While the pointer moves: the plan the drag began from, with this edit. */
  tryEdit: async (edit) => {
    if (!get().drag) { letGo = false; set({ drag: get().result, error: null }); }
    newest = edit;
    if (asking) return;
    asking = true;
    while (newest) {
      const now = newest; const base = get().drag;
      newest = null;
      try {
        const out = await post('/api/volume/edit', { brief: base.built, layout: base.layout, edit: now, adjust: get().adjust });
        if (get().drag === base) set({ result: { ...base, ...out, seed: base.seed, warnings: base.warnings, opened: false }, told: out.edited });
      } catch (e) { if (get().drag === base) set({ told: { stopped: e.message, went: 0 } }); }
    }
    asking = false;
    if (letGo) get().endEdit();
  },
  /** The pointer was let go: what is shown counts, once the last answer is in. */
  endEdit: () => {
    const { drag, result, past } = get();
    if (!drag) return;
    if (asking) { letGo = true; return; }
    letGo = false;
    set({ drag: null, past: result === drag ? past : [...past, drag].slice(-50) });
  },
  editOnce: async (edit) => { await get().tryEdit(edit); get().endEdit(); },
  undo: () => { const { past, drag } = get(); if (past.length && !drag) set({ result: past[past.length - 1], past: past.slice(0, -1), told: null, leg: null }); },
  closeSketch: () => set({ sketch: null }),
}));

export default useVolumeStore;
