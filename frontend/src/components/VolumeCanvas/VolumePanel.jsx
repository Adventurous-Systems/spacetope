import useVolumeStore from '../../stores/volumeStore';
import { ordered, tints } from './VolumeCanvas';
import './VolumeCanvas.css';

const SCORES = [['affinity', 'wishes met'], ['share_deviation', 'share off'], ['storey_balance', 'storey off'], ['compactness', 'compact'],
  ['exposure', 'outside wall'], ['regularity', 'regular rooms']];
const LOWER = new Set(['share_deviation', 'storey_balance', 'circulation_share']);

function Bar({ k, label, value }) {
  const v = Math.max(0, Math.min(1, value ?? 0));
  const good = LOWER.has(k) ? 1 - v : v;
  return (
    <div className="bar" data-testid={`vscore-${k}`}>
      <span className="bar__label">{label}</span>
      <span className="bar__track"><span className="bar__fill" style={{ width: `${v * 100}%`, background: good > 0.66 ? '#4ecdc4' : good > 0.33 ? '#fdae6b' : '#e94560' }} /></span>
      <span className="bar__value">{(value ?? 0).toFixed(2)}</span>
    </div>
  );
}

const GROUP_SCORES = [['circulation_share', 'corridors'], ['compactness', 'compact'], ['daylight', 'outside wall'], ['regularity', 'regular rooms']];

/** Right-hand side for a brief with departments: the checks, what hangs over, and the departments themselves. */
function GroupPanel({ result, selected, select }) {
  const tint = tints(result);
  const failed = Object.entries(result.checks).filter(([, c]) => !c.passed);
  return (
    <div className="gallery" data-testid="volume-panel">
      <h3>Readings</h3>
      <div className="card card--current">
        <div className="card__head"><span>departments · seed {result.seed}</span><span className="card__sig" data-testid="group-verdict">{result.ok ? 'passes' : 'fails a check'}</span></div>
        {GROUP_SCORES.map(([k, label]) => <Bar key={k} k={k} label={label} value={result.scores[k]} />)}
        {failed.map(([k, c]) => <div key={k} className="card__unmet">{k}: {c.detail}</div>)}
      </div>
      <h3>Departments</h3>
      {result.groups.filter((g) => !g.parent).map((g) => (
        <button key={g.name} className={`volume__group${g.name === selected ? ' primary' : ''}`} onClick={() => select(g.name === selected ? null : g.name)} data-testid="group-row">
          <span className="volume__swatch" style={{ background: tint[g.name] }} />{g.name.replace(/_/g, ' ')}
          <small>storey {g.level} · {g.rooms} rooms · {g.circulation === 'own' ? 'own corridor' : 'shared corridor'}</small>
        </button>
      ))}
      <h3>Overhang</h3>
      {result.overhang.filter((o) => o.area >= 0.1).map((o) => (
        <div key={o.level} className="card__analysis" data-testid="overhang-row">storey {o.level}: {o.area} m² over nothing, at most {o.reach} m out</div>
      ))}
      {!result.overhang.some((o) => o.area >= 0.1) && <div className="card__analysis">none</div>}
    </div>
  );
}

/** Right-hand side for a brief of sets: the checks, and every set with the bodies it makes. A space in several sets lights with each. */
function SetPanel({ result, origin, selected, select }) {
  const tint = tints(result);
  const failed = Object.entries(result.checks).filter(([, c]) => !c.passed);
  const shared = result.atoms.filter((a) => a.sets.length > 1);
  return (
    <div className="gallery" data-testid="volume-panel">
      <h3>Readings</h3>
      <div className="card card--current">
        <div className="card__head"><span>{result.opened ? 'as built in rooms' : `sets · seed ${result.seed}`}</span><span className="card__sig" data-testid="set-verdict">{result.ok ? 'passes' : 'fails a check'}</span></div>
        {GROUP_SCORES.map(([k, label]) => <Bar key={k} k={k} label={label} value={result.scores[k]} />)}
        {failed.map(([k, c]) => <div key={k} className="card__unmet">{k}: {c.detail}</div>)}
        {result.kept !== undefined && (
          <div className="card__analysis" data-testid="kept">{Math.round(100 * result.kept)} % of the rooms' floor is where the option had it · corridors {origin.scores.circulation_share.toFixed(2)} → {result.scores.circulation_share.toFixed(2)}</div>
        )}
        {result.warnings.map((w) => <div key={w.message} className="card__unmet">{w.message}</div>)}
      </div>
      <h3>Sets</h3>
      {ordered(result).map((q) => (
        <button key={q.name} className={`volume__group${q.name === selected ? ' primary' : ''}`} title={q.why} onClick={() => select(q.name === selected ? null : q.name)} data-testid="set-row">
          <span className="volume__swatch" style={{ background: tint[q.name] }} />{q.name.replace(/_/g, ' ')}
          <small>{q.cohesion} · {q.spaces.length} spaces · {q.pieces.length} {q.pieces.length === 1 ? 'body' : 'bodies'}{q.met === false ? ' · should be one' : ''}</small>
        </button>
      ))}
      {!result.sets.length && <div className="card__analysis">none: give spaces tags, or write a sets section</div>}
      <h3>In several sets</h3>
      {shared.map((a) => <div key={a.sets.join()} className="card__analysis" data-testid="atom-row">{a.sets.join(' ∩ ')}: {a.spaces.join(', ')}</div>)}
      {!shared.length && <div className="card__analysis">no space</div>}
    </div>
  );
}

/** Right-hand side in volume mode: the readings, the storeys, the selected body's size, and the sketch. */
export default function VolumePanel() {
  const result = useVolumeStore((s) => s.result);
  const origin = useVolumeStore((s) => s.origin?.result);
  const selected = useVolumeStore((s) => s.selected);
  const scales = useVolumeStore((s) => s.scales);
  const sketch = useVolumeStore((s) => s.sketch);
  const sketching = useVolumeStore((s) => s.sketching);
  const { select, inflate, shiftStorey, freeSketch } = useVolumeStore.getState();
  if (!result) return <div className="gallery" data-testid="volume-panel"><h3>Volume</h3></div>;
  if (result.kind === 'wings') return <GroupPanel result={result} selected={selected} select={select} />;
  if (result.kind === 'sets') return <SetPanel result={result} origin={origin} selected={selected} select={select} />;
  const body = result.bodies.find((b) => b.name === selected);
  const cell = result.cells.find((c) => c.name === selected);
  const failed = Object.entries(result.checks).filter(([, c]) => !c.passed);
  return (
    <div className="gallery" data-testid="volume-panel">
      <h3>Readings</h3>
      <div className="card card--current">
        <div className="card__head"><span>{result.kind} · seed {result.seed}</span><span className="card__sig">{result.ok ? 'passes' : 'fails a check'}</span></div>
        {SCORES.map(([k, label]) => <Bar key={k} k={k} label={label} value={result.scores[k]} />)}
        <div className="card__analysis">every room is ×{result.fill.toFixed(2)} its asked area, so the void is full</div>
        {failed.map(([k, c]) => <div key={k} className="card__unmet">{k}: {c.detail}</div>)}
      </div>
      <h3>Storeys</h3>
      {result.storeys.slice().reverse().map((s) => (
        <div key={s.level} className="card__analysis" data-testid="storey-row">level {s.level}: asked {s.asked} m² of {s.has} m²</div>
      ))}
      <h3>Body</h3>
      {body ? (
        <div className="card" data-testid="body-card">
          <div className="card__head"><span>{body.name.replace(/_/g, ' ')}</span><span className="card__sig">level {body.level}{body.storeys > 1 ? `–${body.level + body.storeys - 1}` : ''}</span></div>
          <div className="card__analysis" data-testid="body-area">{cell ? `${cell.area} m² (asked ${cell.want})` : 'no ground'}</div>
          <label className="volume__slider">size ×{(scales[body.name] || 1).toFixed(2)}
            <input type="range" min={0.5} max={2.5} step={0.05} defaultValue={scales[body.name] || 1} key={body.name}
                   onMouseUp={(e) => inflate(body.name, parseFloat(e.target.value))} onKeyUp={(e) => inflate(body.name, parseFloat(e.target.value))}
                   data-testid="body-size" />
          </label>
          <button onClick={() => shiftStorey(body.name, 1)} data-testid="body-up">storey up</button>{' '}
          <button onClick={() => shiftStorey(body.name, -1)} data-testid="body-down">storey down</button>
        </div>
      ) : <div className="card__analysis">click a body in the view, or a name below</div>}
      <div className="volume__names">
        {result.bodies.map((b) => (
          <button key={b.name} className={b.name === selected ? 'primary' : ''} onClick={() => select(b.name)} data-testid="body-name">{b.name.replace(/_/g, ' ')}</button>
        ))}
      </div>
      <h3>Sketch</h3>
      <button className="primary" disabled={sketching} onClick={freeSketch} data-testid="sketch-button">{sketching ? 'building in topologic…' : 'Free cells from these bodies'}</button>
      {sketch && (
        <div className="card__analysis" data-testid="sketch-info">
          {sketch.cells_built} cells for {sketch.rooms} rooms · volume off {sketch.volume_off} · faces: {sketch.faces.level} level, {sketch.faces.upright} upright, {sketch.faces.sloping} sloping.
          A sketch: sloping walls are not scored.
        </div>
      )}
    </div>
  );
}
