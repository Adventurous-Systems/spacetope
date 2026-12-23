import { useState } from 'react';
import useAppStore from '../../stores/appStore';
import { isHard, letterOf, letterTitle, wishKey, wishText } from './affinityText';

// One row per wish, one column per option: which wish each option traded. A row header sorts the cards by that wish.
export function gridRows(options) {
  const rows = new Map();
  for (const o of options) {
    const items = (o.ok && o.analysis?.affinity?.items) || [];
    for (const it of items) {
      const key = wishKey(it);
      if (!rows.has(key)) rows.set(key, { key, item: it, site: o.analysis.affinity.site, cells: new Map() });
      rows.get(key).cells.set(o.index, it.met);
    }
  }
  return [...rows.values()];
}

export const differs = (row, indexes) => new Set(indexes.map((i) => (row.cells.has(i) ? String(row.cells.get(i)) : 'none'))).size > 1;

export default function WishGrid() {
  const options = useAppStore((s) => s.options);
  const wishSort = useAppStore((s) => s.wishSort);
  const setWishSort = useAppStore((s) => s.setWishSort);
  const [open, setOpen] = useState(false);
  const [onlyDiffer, setOnlyDiffer] = useState(true);
  const withReport = options.filter((o) => o.ok && o.analysis?.affinity);
  if (withReport.length < 2) return null;
  const cols = withReport.map((o) => o.index);
  const all = gridRows(withReport).sort((a, b) => Number(!isHard(a.item)) - Number(!isHard(b.item)) || a.item.a.localeCompare(b.item.a));
  const rows = onlyDiffer ? all.filter((r) => differs(r, cols)) : all;
  const mark = (v) => (v === true ? '✓' : v === false ? '✗' : v === null ? '–' : '');
  return (
    <div className="wishgrid" data-testid="wish-grid">
      <button type="button" className="wishgrid__toggle" onClick={() => setOpen(!open)} data-testid="wish-grid-toggle">
        {open ? 'Hide' : 'Compare'} wishes across {withReport.length} options
      </button>
      {open && (
        <>
          <label className="wishgrid__only">
            <input type="checkbox" checked={onlyDiffer} onChange={(e) => setOnlyDiffer(e.target.checked)} data-testid="wish-grid-differ" />
            only wishes the options treat differently ({all.filter((r) => differs(r, cols)).length} of {all.length})
          </label>
          {wishSort && <button type="button" className="wishgrid__clear" onClick={() => setWishSort(null)} data-testid="wish-sort-clear">back to ranked order</button>}
          <table className="wishgrid__table">
            <thead><tr><th>wish</th>{cols.map((i) => <th key={i}>#{i}</th>)}</tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.key} data-testid="wish-grid-row" className={wishSort === r.key ? 'wishgrid__row--sorted' : ''}>
                  <th scope="row">
                    <button type="button" onClick={() => setWishSort(wishSort === r.key ? null : r.key)} title="Show the options that meet this wish first" data-testid="wish-grid-sort">
                      <span className={`wish__letter wish__letter--${letterOf(r.item)}`} title={letterTitle(r.item)}>{letterOf(r.item)}</span>{' '}
                      {wishText(r.item, r.site)}
                    </button>
                  </th>
                  {cols.map((i) => <td key={i} className={`wishgrid__cell wishgrid__cell--${String(r.cells.get(i))}`} data-testid="wish-grid-cell">{mark(r.cells.get(i))}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length === 0 && <div className="card__wish">every option treats every wish the same way</div>}
        </>
      )}
    </div>
  );
}
