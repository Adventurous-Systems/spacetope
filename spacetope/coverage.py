"""Site coverage (PLAN M43): the ground that lies under the spaces of a placement, against `site: {coverage_max: m2}`.
A space with `covered: false` (an open court, a terrace) does not count. Exact, on integer boxes; no kernel."""
from __future__ import annotations

from .brief import Brief
from .placement import Placement


def limit_mm2(brief: Brief) -> int | None:
    """The brief's limit in mm2, or None when it states none."""
    site = brief.site if isinstance(brief.site, dict) else {}
    return None if site.get("coverage_max") is None else int(round(float(site["coverage_max"]) * 1e6))


def coverage_mm2(brief: Brief, placement: Placement) -> int:
    """Plan area of the union of the covered spaces on all levels. A scan line in x: between two neighbouring wall
    planes the covered length in y does not change."""
    boxes = [b for n, b in placement.items() if brief.space(n).covered]
    xs = sorted({b.x for b in boxes} | {b.x1 for b in boxes})
    total = 0
    for x0, x1 in zip(xs, xs[1:]):
        length, reach = 0, None
        for y0, y1 in sorted((b.y, b.y1) for b in boxes if b.x <= x0 and b.x1 >= x1):
            if reach is None or y1 > reach:
                length += y1 - (y0 if reach is None else max(y0, reach))
                reach = y1
        total += (x1 - x0) * length
    return total


def coverage_check(brief: Brief, placement: Placement) -> tuple[bool, str] | None:
    """(within the limit, the figure in words), or None when the brief states no limit."""
    limit = limit_mm2(brief)
    if limit is None:
        return None
    area = coverage_mm2(brief, placement)
    return area <= limit, f"covers {area / 1e6:.2f} m² of the site, limit {limit / 1e6:g} m²"
