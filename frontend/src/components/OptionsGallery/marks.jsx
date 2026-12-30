import { letterOf, letterTitle } from './affinityText';
import './OptionsGallery.css';

/** Small marks the option cards and the brief editor share. */
export function NorthArrow({ deg }) {
  return (
    <svg className="card__north" width="18" height="18" viewBox="-10 -10 20 20" role="img" data-testid="north-arrow" aria-label={`North, ${deg}° from up`}>
      <title>{`North, ${deg}° from up`}</title>
      <g transform={`rotate(${deg})`}>
        <path d="M0 -8 L3.5 5 L0 2.5 L-3.5 5 Z" fill="#4ecdc4" />
      </g>
    </svg>
  );
}

export function Letter({ it }) {
  return <span className={`wish__letter wish__letter--${letterOf(it)}`} title={letterTitle(it)} data-testid="wish-letter">{letterOf(it)}</span>;
}
