import { useState } from 'react';
import useAppStore from '../../stores/appStore';
import useVolumeStore from '../../stores/volumeStore';
import { COMMITMENT, commitmentCounts, commitmentOf, isHard, ledger, missed, sentence, turnedText,
  unmeasuredNames, wishKey, wishSpaces, wishText } from './affinityText';
import { Letter, NorthArrow } from './marks';
import WishGrid from './WishGrid';
import './OptionsGallery.css';

const MAX_MISSED = 6;

// 1 when the option meets the wish with this key, 0.5 when it cannot tell, 0 when it misses it; a stable sort keeps the rank order
const rank = (o, key) => {
  const it = o.analysis?.affinity?.items?.find((x) => wishKey(x) === key);
  return it ? (it.met === true ? 1 : it.met === false ? 0 : 0.5) : 0.25;
};

const METRICS = ['adjacency', 'deviation', 'compactness', 'circulation', 'stacking', 'vertical', 'daylight'];
const LOWER_IS_BETTER = new Set(['deviation', 'circulation']);

function Bar({ metric, value, separate }) {
  const v = Math.max(0, Math.min(1, value ?? 0));
  const good = LOWER_IS_BETTER.has(metric) ? 1 - v : v;
  return (
    <div className={`bar ${separate ? 'bar--separate' : ''}`} title={`${metric}: ${value}`}>
      <span className="bar__label">{metric}</span>
      <span className="bar__track"><span className="bar__fill" style={{ width: `${v * 100}%`, background: good > 0.66 ? '#4ecdc4' : good > 0.33 ? '#fdae6b' : '#e94560' }} /></span>
      <span className="bar__value">{(value ?? 0).toFixed(2)}</span>
    </div>
  );
}

function Mark({ it }) {
  const c = commitmentOf(it);
  return c ? <span className={`wish__mark wish__mark--${c}`} title={COMMITMENT[c]} data-testid="wish-mark">{c}</span> : null;
}

// All wishes of the open option, by space: click one to light its spaces in the 3D view.
function Ledger({ aff }) {
  const detail = useAppStore((s) => s.detail);
  const setHighlight = useAppStore((s) => s.setHighlight);
  const lightUp = (it) => {
    const names = new Set(wishSpaces(it));
    setHighlight({ cells: (detail?.cells || []).filter((c) => names.has(c.name)).map((c) => c.index) });
  };
  return (
    <details className="ledger" data-testid="wish-ledger" onClick={(e) => e.stopPropagation()}>
      <summary>All wishes ({aff.items.length})</summary>
      {ledger(aff).map((g) => (
        <div key={g.space} className="ledger__group" data-testid="ledger-group">
          <div className="ledger__space">{g.space}</div>
          {g.items.map((it, k) => (
            <button key={k} type="button" className={`ledger__row ledger__row--${it.met === true ? 'met' : it.met === false ? 'missed' : 'unknown'}`}
                    onClick={() => lightUp(it)} data-testid="ledger-row">
              <Letter it={it} />
              <span className="ledger__text">{wishText(it, aff.site).slice(it.a.length + 1)}</span>
              <span className="ledger__state">{it.met === true ? 'met' : it.met === false ? 'missed' : 'not measured'}</span>
              <Mark it={it} />
            </button>
          ))}
        </div>
      ))}
    </details>
  );
}

function Affinity({ aff, orientation, open }) {
  const miss = missed(aff);
  const turned = turnedText(orientation);
  const hardMiss = aff.hard.met < aff.hard.total;
  const counts = commitmentCounts(aff);
  const any = counts.required + counts.pursued + counts.reported > 0;
  return (
    <div data-testid="affinity">
      <Bar metric="affinity" value={aff.score} separate />
      {aff.site && typeof aff.site.north === 'number' && <NorthArrow deg={aff.site.north} />}
      {turned && <div className="card__analysis" data-testid="orientation-turned">{turned}</div>}
      <div className="card__analysis" data-testid="affinity-summary">
        soft wishes met {aff.soft.met} / {aff.soft.total}
        {' · '}
        <span className={hardMiss ? 'card__unmet' : ''}>hard wishes met {aff.hard.met} / {aff.hard.total}</span>
        {aff.unmeasured > 0 ? ` · ${aff.unmeasured} not measured yet` : ''}
      </div>
      {any && (
        <div className="card__analysis" data-testid="commitment-summary"
             title="Checked wishes are enforced; searched wishes steered the generator; reported wishes were only measured afterwards">
          {counts.required} checked · {counts.pursued} searched on · {counts.reported} measured afterwards only
        </div>
      )}
      {aff.unmeasured > 0 && <div className="card__wish" data-testid="unmeasured-names">not measured: {unmeasuredNames(aff)}</div>}
      {miss.slice(0, MAX_MISSED).map((it, k) => (
        <div key={k} className="card__wishrow">
          <Letter it={it} />
          <span className={`card__wish ${isHard(it) ? 'card__unmet' : ''}`} data-testid="affinity-missed">{sentence(it, aff.site)}</span>
          <Mark it={it} />
        </div>
      ))}
      {miss.length > MAX_MISSED && <div className="card__wish" data-testid="affinity-more">+ {miss.length - MAX_MISSED} more</div>}
      {open && <Ledger aff={aff} />}
    </div>
  );
}

export default function OptionsGallery({ onOpened }) {
  const rawOptions = useAppStore((s) => s.options);
  const wishSort = useAppStore((s) => s.wishSort);
  const options = wishSort ? [...rawOptions].sort((a, b) => rank(b, wishSort) - rank(a, wishSort)) : rawOptions;
  const expanded = useAppStore((s) => s.expanded);
  const unmet = (o) => {
    const have = new Set(o.signature.map((sg) => [sg[0], sg[2]].sort().join('|')));
    const required = o.contacts || expanded?.contacts || [];   // an option of `forms` has its own corridor pieces
    return required.map((c) => [c[0], c[1]].sort().join('|')).filter((r) => !have.has(r));
  };
  const current = useAppStore((s) => s.current);
  const viewOption = useAppStore((s) => s.viewOption);
  const selectAndExport = useAppStore((s) => s.selectAndExport);
  const exported = useAppStore((s) => s.exported);
  const job = useAppStore((s) => s.job);
  const [notOpened, setNotOpened] = useState(null);
  const openInVolume = async () => {
    setNotOpened(null);
    if (await useVolumeStore.getState().openOption(job.job_id, current)) onOpened();
    else setNotOpened(useVolumeStore.getState().error);
  };
  return (
    <div className="gallery" data-testid="options-gallery">
      <h3>Options ({options.length})</h3>
      <WishGrid />
      {options.map((o) => (
        <div key={o.index} className={`card ${o.index === current ? 'card--current' : ''} ${o.ok ? '' : 'card--failed'}`}
             onClick={() => viewOption(o.index)} data-testid="option-card">
          <div className="card__head">
            <span>#{o.index} {o.ok ? '' : '✗ unverified'}</span>
            <span className="card__sig">
              {o.topology_class !== undefined && o.topology_class !== null && (
                <span className="card__class" data-testid="topology-class" title="Options with the same letter are the same plan up to rotation, mirroring and swaps of identical rooms">plan {String.fromCharCode(65 + (o.topology_class % 26))} · </span>
              )}
              {o.signature.length} contacts{o.doors ? ` · ${o.doors} doors` : ''}
            </span>
          </div>
          {o.ok && o.analysis?.forms && (
            <div className="card__analysis" data-testid="option-form">
              circulation: {[...new Set(Object.values(o.analysis.forms))].join(', ') || 'rooms only'} · {Math.round(100 * o.analysis.coherence.share)} % of the floor
            </div>
          )}
          {o.ok && METRICS.map((m) => <Bar key={m} metric={m} value={o.scores[m]} />)}
          {o.ok && o.analysis && o.analysis.affinity && <Affinity aff={o.analysis.affinity} orientation={o.analysis.orientation} open={o.index === current} />}
          {o.ok && o.analysis && o.analysis.busiest && (
            <div className="card__analysis" data-testid="walk-analysis">
              busiest: {o.analysis.busiest}
              {o.analysis.cut_spaces && o.analysis.cut_spaces.length > 0 ? ` · everything passes through: ${o.analysis.cut_spaces.join(', ')}` : ''}
              {o.analysis.diameter !== undefined ? ` · ${o.analysis.diameter} doors end to end` : ''}
            </div>
          )}
          {o.ok && unmet(o).length > 0 && (
            <div className="card__unmet" data-testid="unmet-contacts">unmet: {unmet(o).map((r) => r.replace('|', ' – ')).join(', ')}</div>
          )}
          {!o.ok && <div className="card__fail">{Object.entries(o.verify.checks).filter(([, c]) => !c.passed).map(([k, c]) => `${k}: ${c.detail}`).join('; ')}</div>}
        </div>
      ))}
      {current != null && options[current]?.ok && (
        <button className="primary gallery__select" onClick={selectAndExport} data-testid="select-button">
          Select option #{current} and export
        </button>
      )}
      {current != null && options[current]?.ok && (
        <button className="gallery__select" onClick={openInVolume} data-testid="open-in-volume">Open option #{current} in volume</button>
      )}
      {notOpened && <div className="card__unmet">{notOpened}</div>}
      {exported && (
        <div className="gallery__exported" data-testid="exported">
          Exported: {Object.values(exported.selected).map((p) => <div key={p}>{p}</div>)}
        </div>
      )}
    </div>
  );
}
