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

  loadFixtures: async () => {
    try { set({ fixtures: await (await fetch('/api/volume/fixtures')).json() }); } catch (e) { set({ error: e.message }); }
  },
  loadFixture: async (name) => {
    const brief = await (await fetch(`/api/volume/fixtures/${name}`)).json();
    set({ brief, origin: null, result: null, pins: [], scales: {}, selected: null, storey: null, sketch: null, error: null });
    get().solve({ fresh: true });
  },
  /** An option of rooms, shown as it is. Resolves to false when it could not be opened. */
  openOption: async (jobId, index) => {
    try {
      const { brief, layout, result } = await post('/api/volume/from-option', { job_id: jobId, index });
      set({ brief: { ...brief, name: `${brief.name} #${index}` }, origin: { index, layout, result }, result, seed: 0, pins: [], scales: {}, selected: null, storey: null,
            sketch: null, error: null });
      return true;
    } catch (e) { set({ error: e.message }); return false; }
  },
  backToOption: () => set({ result: get().origin.result, selected: null, storey: null }),
  solve: async ({ fresh = false, positions = null, relax = true } = {}) => {
    const wish = { fresh, positions, relax };
    if (get().busy) { set({ queued: wish }); return; }
    const { brief, origin, kind, seed, result, pins, scales } = get();
    if (!brief) return;
    set({ busy: true, error: null });
    try {
      const start = fresh || !Object.keys(result?.positions || {}).length ? positions : positions || result.positions;
      const out = await post('/api/volume/solve', origin ? { brief, kind: 'sets', seed, layout: origin.layout } : { brief, kind, seed, relax, positions: start, pins: start ? pins : [], scales });
      if (get().brief === brief) set({ result: out, sketch: null });      // another brief may have been opened meanwhile
    } catch (e) { set({ error: e.message }); }
    const queued = get().queued;
    set({ busy: false, queued: null });
    if (queued) get().solve(queued);
  },
  setKind: (kind) => { set({ kind, selected: null, storey: null }); get().solve(kind === 'sets' ? { fresh: true } : { relax: false }); },
  setSeed: (seed) => { set({ seed, pins: [] }); if (!get().origin) get().solve({ fresh: true }); },      // from an option, only when asked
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
  closeSketch: () => set({ sketch: null }),
}));

export default useVolumeStore;
