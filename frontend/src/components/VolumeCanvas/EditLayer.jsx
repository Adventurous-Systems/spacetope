import { useEffect, useMemo, useRef, useState } from 'react';
import * as THREE from 'three';
import { useThree } from '@react-three/fiber';
import { Html, Line } from '@react-three/drei';
import useVolumeStore from '../../stores/volumeStore';

const up = (x, y, z) => [x, z, -y];
const tenth = (v) => Math.round(v * 10) / 10;       // drags go in steps of 10 cm
const LIT = '#ffb300';

/** A stretch of floor plan that can be taken hold of: invisible until the pointer is on it. */
function Bar({ p, q, z, wide, color, always, onHold }) {
  const [over, setOver] = useState(false);
  const long = Math.hypot(q[0] - p[0], q[1] - p[1]);
  const seen = over || always;
  return (
    <mesh position={up((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, z)} rotation={[0, Math.atan2(q[1] - p[1], q[0] - p[0]), 0]}
          onPointerOver={(e) => { e.stopPropagation(); setOver(true); document.body.style.cursor = 'grab'; }}
          onPointerOut={() => { setOver(false); document.body.style.cursor = ''; }}
          onPointerDown={(e) => { e.stopPropagation(); onHold(e); }}>
      <boxGeometry args={[Math.max(long, 0.2), 0.02, wide]} />
      <meshBasicMaterial color={over ? LIT : color} transparent opacity={seen ? (over ? 0.8 : 0.35) : 0} depthWrite={false} />
    </mesh>
  );
}

/** Walls, and the middle lines of corridors, of the storey shown. A drag asks the server for the plan it makes, again and again while the pointer moves. */
export default function EditLayer() {
  const result = useVolumeStore((s) => s.result);
  const storey = useVolumeStore((s) => s.storey);
  const leg = useVolumeStore((s) => s.leg);
  // what is chosen in the bar is read when it is needed: a handler may be older than the last click
  const { tryEdit, endEdit, pickLeg } = useVolumeStore.getState();
  const { camera, gl, controls } = useThree();
  const [ghost, setGhost] = useState(null);         // where the pointer has taken it: two points
  const held = useRef(null);
  const top = (storey + 1) * result.level_height;
  const plane = useMemo(() => new THREE.Plane(new THREE.Vector3(0, 1, 0), -top), [top]);

  const plan = (clientX, clientY) => {
    const r = gl.domElement.getBoundingClientRect();
    const ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(((clientX - r.left) / r.width) * 2 - 1, 1 - ((clientY - r.top) / r.height) * 2), camera);
    const at = ray.ray.intersectPlane(plane, new THREE.Vector3());
    return at && [at.x, -at.z];
  };
  useEffect(() => {
    // for tests: where a point of the plan is on the screen
    window.__volumeAt = (x, y) => {
      const v = new THREE.Vector3(...up(x, y, top)).project(camera); const r = gl.domElement.getBoundingClientRect();
      return [r.left + ((v.x + 1) / 2) * r.width, r.top + ((1 - v.y) / 2) * r.height];
    };
    const move = (e) => {
      const h = held.current;
      const at = h && plan(e.clientX, e.clientY);
      if (!at) return;
      const d = [at[0] - h.from[0], at[1] - h.from[1]];
      const { edit, line } = h.make(d);
      const key = JSON.stringify(edit);
      setGhost(line);
      if (key !== h.last) { h.last = key; tryEdit(edit); }
    };
    const drop = () => {
      if (!held.current) return;
      held.current = null;
      setGhost(null);
      document.body.style.cursor = '';
      if (controls) controls.enabled = true;
      endEdit();
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', drop);
    window.addEventListener('pointercancel', drop);
    return () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', drop); window.removeEventListener('pointercancel', drop); drop(); delete window.__volumeAt; };
  }, [camera, gl, controls, plane]); // eslint-disable-line react-hooks/exhaustive-deps

  const hold = (make) => (e) => {
    const from = plan(e.nativeEvent.clientX, e.nativeEvent.clientY);
    if (!from || e.nativeEvent.button !== 0) return;
    held.current = { from, make: (d) => make(d, from), last: null };
    if (controls) controls.enabled = false;
  };
  const wall = (w) => (d) => {
    const long = Math.hypot(w.q[0] - w.p[0], w.q[1] - w.p[1]);
    const n = [(w.q[1] - w.p[1]) / long, (w.p[0] - w.q[0]) / long];     // from a to b
    const by = tenth(d[0] * n[0] + d[1] * n[1]);
    const to = (v) => [v[0] + n[0] * by, v[1] + n[1] * by];
    return { edit: { kind: 'wall', level: w.level, a: w.a, b: w.b, p: w.p, q: w.q, by, whole: useVolumeStore.getState().whole }, line: [to(w.p), to(w.q)] };
  };
  const node = (w, i) => (d) => {
    const by = d.map(tenth); const v = w.nodes[i];
    return { edit: { kind: 'way', space: w.space, node: i, by, style: useVolumeStore.getState().style }, line: [v, [v[0] + by[0], v[1] + by[1]]] };
  };
  const middle = (w, m) => (d, from) => {
    const by = d.map(tenth);
    return { edit: { kind: 'way', space: w.space, leg: m, at: from, by, style: useVolumeStore.getState().style }, line: [from, [from[0] + by[0], from[1] + by[1]]] };
  };
  const walls = result.walls.filter((w) => w.level === storey && !w.fixed && Math.hypot(w.q[0] - w.p[0], w.q[1] - w.p[1]) > 0.3);
  const ways = result.ways.filter((w) => w.level === storey);
  const names = result.cells.filter((c) => c.levels[0] <= storey && c.levels[1] >= storey);
  return (
    <group>
      {result.walls.filter((w) => w.level === storey).map((w) => <Line key={`l${w.a}|${w.b}|${w.p}|${w.q}`} points={[w.p, w.q].map((v) => up(v[0], v[1], top + 0.03))} color={w.fixed ? '#12313a' : '#3a2a20'} lineWidth={w.fixed ? 3 : 1.5} />)}
      {walls.map((w) => <Bar key={`${w.a}|${w.b}|${w.p}|${w.q}`} p={w.p} q={w.q} z={top + 0.05} wide={0.45} color="#ffffff" onHold={hold(wall(w))} />)}
      {ways.map((w) => w.legs.map(([i, j], m) => (
        <Bar key={`${w.space}-${m}`} p={w.nodes[i]} q={w.nodes[j]} z={top + 0.1} wide={0.35} color="#e94560" always={!ghost}
             onHold={(e) => { pickLeg({ space: w.space, leg: m }); hold(middle(w, m))(e); }} />
      )))}
      {ways.map((w) => w.nodes.map((v, i) => (
        <mesh key={`${w.space}-n${i}`} position={up(v[0], v[1], top + 0.2)} onPointerDown={(e) => { e.stopPropagation(); hold(node(w, i))(e); }}
              onPointerOver={(e) => { e.stopPropagation(); document.body.style.cursor = 'grab'; }} onPointerOut={() => { document.body.style.cursor = ''; }}>
          <sphereGeometry args={[0.32, 16, 12]} />
          <meshBasicMaterial color={leg?.space === w.space && w.legs[leg.leg]?.slice(0, 2).includes(i) ? LIT : '#e94560'} transparent opacity={ghost ? 0.25 : 1} />
        </mesh>
      )))}
      {ghost && <Line points={ghost.map((v) => up(v[0], v[1], top + 0.3))} color={LIT} lineWidth={3} />}
      {names.map((c) => {
        const at = middleOf(c.ring);
        const off = c.want && Math.abs(c.area - c.want) > 0.1 * c.want;
        return (
          <Html key={c.name} position={up(at[0], at[1], top)} center zIndexRange={[5, 0]} style={{ pointerEvents: 'none' }}>
            <div className={`volume__name${off ? ' volume__name--off' : ''}`}>{c.name.replace(/_/g, ' ')}<small>{c.area.toFixed(1)}{c.want ? ` of ${c.want.toFixed(0)}` : ''} m²</small></div>
          </Html>
        );
      })}
    </group>
  );
}

/** Where a name goes: the point of a coarse grid that lies deepest inside the outline. */
function middleOf(ring) {
  const xs = ring.map((v) => v[0]); const ys = ring.map((v) => v[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  let best = [(x0 + x1) / 2, (y0 + y1) / 2]; let deep = -1;
  for (let a = 1; a < 12; a += 1) {
    for (let b = 1; b < 12; b += 1) {
      const p = [x0 + ((x1 - x0) * a) / 12, y0 + ((y1 - y0) * b) / 12];
      let inside = false; let near = Infinity;
      ring.forEach((u, i) => {
        const v = ring[(i + 1) % ring.length];
        if ((u[1] > p[1]) !== (v[1] > p[1]) && p[0] < ((v[0] - u[0]) * (p[1] - u[1])) / (v[1] - u[1]) + u[0]) inside = !inside;
        const l2 = (v[0] - u[0]) ** 2 + (v[1] - u[1]) ** 2;
        const t = l2 ? Math.max(0, Math.min(1, ((p[0] - u[0]) * (v[0] - u[0]) + (p[1] - u[1]) * (v[1] - u[1])) / l2)) : 0;
        near = Math.min(near, Math.hypot(p[0] - u[0] - t * (v[0] - u[0]), p[1] - u[1] - t * (v[1] - u[1])));
      });
      if (inside && near > deep + 1e-6) { deep = near; best = p; }
    }
  }
  return best;
}
