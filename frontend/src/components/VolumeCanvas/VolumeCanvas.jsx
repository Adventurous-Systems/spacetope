import { Suspense, useEffect, useMemo, useRef } from 'react';
import * as THREE from 'three';
import { Canvas } from '@react-three/fiber';
import { Line, OrbitControls, TransformControls } from '@react-three/drei';
import useVolumeStore from '../../stores/volumeStore';
import EditLayer from './EditLayer';
import ComplexScene from '../Viewer3D/ComplexScene';
import './VolumeCanvas.css';

// data is z-up in metres; three is y-up: (x, y, z) -> (x, z, -y), the same turn the GLB export makes
const up = (x, y, z) => [x, z, -y];
const FILL = { room: '#c8703f', corridor: '#74c2cc', stair: '#3d8f9a', elevator: '#756bb1' };
export const TINT = ['#e2a07a', '#8fb996', '#d8c26a', '#9fb4d9', '#d79ab5', '#b7a58c', '#93c9c4', '#c3a6dd', '#c9d08a', '#e6b8a2', '#8aa6a3', '#b58ea0'];
/** set or department -> colour: whole sets first, then in the order the brief lists them */
export const ordered = (result) => [...(result.sets || [])].sort((a, b) => (a.cohesion !== 'whole') - (b.cohesion !== 'whole'));
export const tints = (result) => Object.fromEntries((result.kind === 'sets' ? ordered(result) : (result.groups || []).filter((g) => !g.parent)).map((g, i) => [g.name, TINT[i % TINT.length]]));

function Cell({ cell, H, dim, color, lit }) {
  const geometry = useMemo(() => {
    const shape = new THREE.Shape(cell.ring.map((p) => new THREE.Vector2(p[0], p[1])));
    (cell.holes || []).forEach((h) => shape.holes.push(new THREE.Path(h.map((p) => new THREE.Vector2(p[0], p[1])))));
    return new THREE.ExtrudeGeometry(shape, { depth: (cell.levels[1] - cell.levels[0] + 1) * H, bevelEnabled: false });
  }, [cell, H]);
  const edges = useMemo(() => new THREE.EdgesGeometry(geometry), [geometry]);
  return (
    <group position={[0, cell.levels[0] * H, 0]} rotation={[-Math.PI / 2, 0, 0]}>
      <mesh geometry={geometry}><meshStandardMaterial color={lit ? '#ffe066' : color || FILL[cell.program] || '#999'} transparent opacity={dim ? 0.28 : 0.85} depthWrite={!dim} /></mesh>
      <lineSegments geometry={edges}><lineBasicMaterial color="#3a2a20" /></lineSegments>
    </group>
  );
}

function Body({ body, selected, pinned, onPick, onDrop }) {
  const mesh = useRef(null);
  const ball = (
    <mesh ref={mesh} position={up(body.x, body.y, body.z)} scale={[body.radius, body.half_height, body.radius]}
          onClick={(e) => { e.stopPropagation(); onPick(body.name); }}>
      <sphereGeometry args={[1, 24, 16]} />
      <meshStandardMaterial color={selected ? '#ffe066' : pinned ? '#e94560' : '#f3d9c4'} transparent opacity={0.55} depthWrite={false} />
    </mesh>
  );
  if (!selected) return ball;
  return (
    <>
      {ball}
      {mesh.current && (
        <TransformControls object={mesh.current} mode="translate" size={0.7}
                           onMouseUp={() => { const p = mesh.current.position; onDrop(body.name, [p.x, -p.z, p.y]); }} />
      )}
    </>
  );
}

/** One option as a small plan of its ground floor. */
function Thumb({ option }) {
  const xs = option.ground.map((q) => q[0]); const ys = option.ground.map((q) => q[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const d = (c) => [c.ring, ...(c.holes || [])].map((r) => `M${r.map((q) => `${q[0]} ${y0 + y1 - q[1]}`).join('L')}Z`).join('');
  return (
    <svg viewBox={`${x0 - 0.3} ${y0 - 0.3} ${x1 - x0 + 0.6} ${y1 - y0 + 0.6}`} width="112" height="76">
      {option.cells.filter((c) => c.levels[0] === 0).map((c) => <path key={c.name} d={d(c)} fillRule="evenodd" fill={c.program === 'room' ? '#efe8dc' : FILL[c.program]} stroke="#3a2a20" strokeWidth="0.14" />)}
    </svg>
  );
}

function Scene() {
  const result = useVolumeStore((s) => s.result);
  const show = useVolumeStore((s) => s.show);
  const selected = useVolumeStore((s) => s.selected);
  const pins = useVolumeStore((s) => s.pins);
  const { select, moveBody } = useVolumeStore.getState();
  const H = result.level_height;
  const tint = tints(result);
  const rank = result.kind === 'sets' ? ordered(result).map((q) => q.name) : [];
  const storey = useVolumeStore((s) => s.storey);
  const editing = useVolumeStore((s) => s.editing);
  const shown = result.cells.filter((c) => storey === null || (c.levels[0] <= storey && c.levels[1] >= storey));
  const at = Object.fromEntries(result.bodies.map((b) => [b.name, up(b.x, b.y, b.z)]));
  return (
    <group>
      {result.storeys.map((s) => [0, 1].map((t) => (
        <Line key={`${s.level}-${t}`} points={[...s.ground, s.ground[0]].map((p) => up(p[0], p[1], (s.level + t) * H))} color="#8a8378" lineWidth={1} />
      )))}
      {show.cells && shown.map((c) => {
        if (result.kind === 'sets') {
          const mine = rank.filter((q) => c.sets.includes(q));
          return <Cell key={c.name} cell={c} H={H} dim={selected !== null && !mine.includes(selected)}
                       color={c.program !== 'room' ? (c.program === 'corridor' ? '#f4efe6' : undefined) : mine.includes(selected) ? tint[selected] : tint[mine[0]] || '#dedad2'} />;
        }
        const top = (c.group || '').split('/')[0];
        return <Cell key={c.name} cell={c} H={H} dim={show.bodies && result.bodies.length > 0} color={c.program === 'corridor' && top ? '#f4efe6' : tint[top]}
                     lit={selected !== null && (c.group === selected || top === selected)} />;
      })}
      {show.springs && result.springs.filter(([a, b]) => at[a] && at[b]).map(([a, b]) => (
        <Line key={`${a}|${b}`} points={[at[a], at[b]]} color="#0d5c66" lineWidth={1.5} />
      ))}
      {show.bodies && result.bodies.map((b) => (
        <Body key={b.name} body={b} selected={b.name === selected} pinned={pins.includes(b.name)} onPick={select} onDrop={moveBody} />
      ))}
      {editing && <EditLayer />}
    </group>
  );
}

/** Has the void a side that runs neither along x nor along y? Only then is there a direction for the walls to follow. */
const oblique = (brief) => (brief?.void?.blocks || []).some(({ boundary: b }) => b.some((p, i) => {
  const q = b[(i + 1) % b.length];
  return Math.abs(p[0] - q[0]) > 1e-6 && Math.abs(p[1] - q[1]) > 1e-6;
}));

/** The clear width of the corridor leg that was picked last. */
function LegWidth() {
  const { leg, result, editOnce } = useVolumeStore.getState();
  const width = result.ways.find((w) => w.space === leg.space)?.legs[leg.leg]?.[2];
  const send = (e) => { const v = parseFloat(e.target.value); if (v > 0 && Math.abs(v - width) > 0.005) editOnce({ kind: 'way', space: leg.space, leg: leg.leg, width: v }); };
  if (!width) return null;
  return <label>width <input type="number" step={0.1} min={0.9} max={8} defaultValue={width.toFixed(2)} style={{ width: 58 }} onBlur={send} onKeyDown={(e) => e.key === 'Enter' && e.target.blur()} data-testid="leg-width" /> m</label>;
}

export default function VolumeCanvas() {
  const s = useVolumeStore();
  const grouped = s.result?.kind === 'wings' || s.result?.kind === 'sets';
  const fixed = !!s.origin || s.brief?.groups?.length > 0 || s.brief?.sets?.length > 0;      // the brief itself says how it is laid out
  useEffect(() => { s.loadFixtures(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { window.__volume = { bodies: s.result?.bodies?.length || 0, cells: s.result?.cells?.length || 0, groups: s.result?.groups?.length || 0, sets: s.result?.sets?.length || 0 }; window.__volumePlan = () => s.result; }, [s.result]);
  // look at the middle of the void; nothing in the scene is moved, so a body's handle sits on the body
  const target = useMemo(() => {
    const g = grouped ? s.result.cells.flatMap((c) => c.ring) : s.result?.ground;     // a building of sets or departments leaves much of its void empty
    if (!g) return [0, 0, 0];
    const xs = g.map((q) => q[0]); const ys = g.map((q) => q[1]);
    return [(Math.min(...xs) + Math.max(...xs)) / 2, (s.result.levels * s.result.level_height) / 2, -(Math.min(...ys) + Math.max(...ys)) / 2];
  }, [s.result?.ground, s.result?.levels, s.result?.level_height]); // eslint-disable-line react-hooks/exhaustive-deps
  const back = useMemo(() => {        // how far to stand off: 1 for the void briefs, more for a large building
    if (!grouped) return 1;
    const xs = s.result.cells.flatMap((c) => c.ring.map((q) => q[0])); const ys = s.result.cells.flatMap((c) => c.ring.map((q) => q[1]));
    return Math.max(1, Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) / 48);
  }, [grouped, s.result?.ground]); // eslint-disable-line react-hooks/exhaustive-deps
  const editable = s.result?.kind === 'sets' && !!s.result.layout;
  const eye = s.editing       // from straight above, the whole void in view; a hair to the south, so that north is up
    ? (() => {
      const xs = s.result.ground.map((q) => q[0]); const ys = s.result.ground.map((q) => q[1]);
      const x = (Math.min(...xs) + Math.max(...xs)) / 2; const y = (Math.min(...ys) + Math.max(...ys)) / 2; const top = (s.storey + 1) * s.result.level_height;
      return { at: [x, top, -y], from: [x, top + 1.6 * Math.max(Math.max(...xs) - Math.min(...xs), 1.25 * (Math.max(...ys) - Math.min(...ys))), -y + 0.02] };
    })()
    : { at: target, from: [target[0] + 50 * back, target[1] + 42 * back, target[2] + 55 * back] };
  return (
    <div className="volume volume--dark" data-testid="volume-canvas">
      <div className="volume__bar">
        <select value={s.brief?.name || ''} onChange={(e) => e.target.value && e.target.value !== s.brief?.name && s.loadFixture(e.target.value)} data-testid="volume-fixture">
          <option value="">void brief…</option>
          {s.origin && <option value={s.brief.name}>from rooms: {s.brief.name}</option>}
          {s.fixtures.map((f) => <option key={f.name} value={f.name}>{f.name} ({f.spaces} rooms)</option>)}
        </select>
        {!fixed && ['voronoi', 'power', 'slice', 'grid', 'hex', 'sets'].map((k) => (
          <button key={k} className={k === s.kind ? 'primary' : ''} disabled={!s.brief} onClick={() => s.setKind(k)} data-testid={`vkind-${k}`}>{k}</button>
        ))}
        <label>seed <input type="number" value={s.seed} min={0} style={{ width: 48 }} onChange={(e) => s.setSeed(parseInt(e.target.value, 10) || 0)} /></label>
        {s.result?.kind === 'sets' && oblique(s.brief) && ['square', 'follow'].map((w) => (
          <button key={w} className={(s.brief.walls || 'square') === w ? 'primary' : ''} disabled={s.busy} onClick={() => s.setWalls(w)} data-testid={`walls-${w}`}>{w === 'square' ? 'square walls' : 'walls follow the site'}</button>
        ))}
        {s.brief && !s.origin && !s.brief.groups?.length && (
          <label title="the form the circulation of every storey should have">circulation{' '}
            <select value={s.brief.circulation?.form || ''} disabled={s.busy || s.finding} onChange={(e) => s.setForm(e.target.value || null)} data-testid="form">
              <option value="">any form</option>
              {['straight', 'L', 'U', 'T', 'cross', 'tree', 'ring'].map((f) => <option key={f} value={f}>{f}</option>)}
            </select>
          </label>
        )}
        {s.brief && !s.origin && !s.brief.groups?.length && <button disabled={s.busy || s.finding} onClick={s.findOptions} data-testid="find-options">{s.finding ? 'looking for options…' : 'find options'}</button>}
        {s.origin && <button className="primary" disabled={s.busy} onClick={() => s.solve({ fresh: true })} data-testid="arrange-again">{s.busy ? 'arranging…' : 'arrange again'}</button>}
        {s.origin && !s.result?.opened && <button disabled={s.busy} onClick={s.backToOption} data-testid="back-to-option">back to option #{s.origin.index}</button>}
        {editable && <button className={s.editing ? 'primary' : ''} disabled={s.busy} onClick={() => s.setEditing(!s.editing)} data-testid="edit-walls">{s.editing ? 'done editing' : 'edit walls and corridors'}</button>}
        {grouped && [null, ...s.result.storeys.map((q) => q.level)].map((k) => (
          <button key={`${k}`} className={s.storey === k ? 'primary' : ''} disabled={s.editing && k === null} onClick={() => s.setStorey(k)} data-testid={`storey-${k ?? 'all'}`}>{k === null ? 'all storeys' : `storey ${k}`}</button>
        ))}
        {!grouped && ['bodies', 'cells', 'springs'].map((w) => (
          <button key={w} className={s.show[w] ? 'primary' : ''} onClick={() => s.toggle(w)} data-testid={`show-${w}`}>{w}</button>
        ))}
        {s.pins.length > 0 && <button onClick={s.unpin}>release {s.pins.length} pinned</button>}
        {s.sketch && <button onClick={s.closeSketch} data-testid="sketch-close">back to storeys</button>}
        <span className="volume__ms" data-testid="volume-ms">{s.busy ? '…' : s.result ? `${s.result.ms.relax + s.result.ms.tessellate + s.result.ms.measure} ms` : ''}</span>
      </div>
      {s.editing && (
        <div className="volume__bar" data-testid="edit-bar">
          <label>corridor</label>
          {[['shift', 'shift', 'the whole leg goes sideways'], ['jog', 'jog', 'a third of the leg goes sideways, at right angles'], ['bend', 'bend', 'the corridor gets a corner where you hold it']].map(([k, label, why]) => (
            <button key={k} title={why} className={s.style === k ? 'primary' : ''} onClick={() => s.setTool({ style: k })} data-testid={`style-${k}`}>{label}</button>
          ))}
          <label title="a dragged wall takes everything that stands in one line with it along"><input type="checkbox" checked={s.whole} onChange={(e) => s.setTool({ whole: e.target.checked })} data-testid="edit-whole" /> whole wall line</label>
          <label title="after a drag the other walls move until the rooms have their areas again"><input type="checkbox" checked={s.adjust} onChange={(e) => s.setTool({ adjust: e.target.checked })} data-testid="edit-adjust" /> other rooms adjust</label>
          {s.leg && <LegWidth key={`${s.leg.space}-${s.leg.leg}-${s.past.length}`} />}
          <button disabled={!s.past.length} onClick={s.undo} data-testid="edit-undo">undo{s.past.length ? ` (${s.past.length})` : ''}</button>
          <span className="volume__told" data-testid="edit-told">{s.told?.stopped ? `stopped: ${s.told.stopped}` : 'drag a wall, a corridor\u2019s red line, or a red point'}</span>
        </div>
      )}
      {s.options.length > 0 && !s.editing && (
        <div className="volume__options" data-testid="options">
          {s.options.map((o, i) => (
            <button key={i} className={s.result?.option === i ? 'primary' : ''} onClick={() => s.showOption(i)} data-testid={`option-${i}`}>
              <Thumb option={o} />
              <span title={o.behind?.length ? `entered through the room beside it: ${o.behind.join(', ')}` : undefined}>
                {[...new Set(Object.values(o.forms))].join(' / ')} · {Math.round(100 * o.coherence.share)} %{o.behind?.length ? ` · ${o.behind.length} behind another` : ''}{o.ok ? '' : ' · fails a check'}
              </span>
            </button>
          ))}
        </div>
      )}
      {s.error && <div className="volume__error" data-testid="volume-error">{s.error}</div>}
      {s.result ? (
        <div className="volume__model">
          <Canvas key={`${s.brief?.name}${s.editing ? `-edit-${s.storey}` : ''}`} camera={{ position: eye.from, fov: 32 }} onPointerMissed={() => s.select(null)}>
            <ambientLight intensity={0.7} />
            <directionalLight position={[6, 10, 5]} intensity={1.2} />
            {s.sketch ? <Suspense fallback={null}><ComplexScene glbUrl={s.sketch.glb_url} opacity={0.9} /></Suspense> : <Scene />}
            <OrbitControls makeDefault target={eye.at} enableRotate={!s.editing} />
          </Canvas>
        </div>
      ) : <div className="volume__empty">Choose a void brief. Click a body to select it, drag its arrows to move it, and inflate it on the right.</div>}
    </div>
  );
}
