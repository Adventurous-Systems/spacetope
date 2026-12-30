"""Plan drawings of a volume solve as SVG: one column per solve, one row per level. No dependencies."""
from __future__ import annotations

from pathlib import Path

FILL = {"room": "#c8703f", "corridor": "#74c2cc", "stair": "#3d8f9a", "elevator": "#756bb1", "void": "#bdbdbd"}


def svg(solves: list[dict], scale: float = 8.0, pad: float = 16.0) -> str:
    """`solves` are `volume.solve` results (or dicts with ground, cells, positions, levels, kind, scores)."""
    xs = [p[0] for r in solves for p in r["ground"]]
    ys = [p[1] for r in solves for p in r["ground"]]
    x0, y0 = min(xs), min(ys)
    w, h = (max(xs) - x0) * scale + 2 * pad, (max(ys) - y0) * scale + 2 * pad + 18
    rows = max(r["levels"] for r in solves)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{len(solves) * w:.0f}" height="{rows * h:.0f}" '
           f'font-family="Helvetica, Arial, sans-serif" font-size="9"><rect width="100%" height="100%" fill="#ece5da"/>']
    for ci, r in enumerate(solves):
        for k in range(r["levels"]):
            ox, oy = ci * w + pad, (rows - k) * h - pad
            pt = lambda p: f"{ox + (p[0] - x0) * scale:.1f},{oy - (p[1] - y0) * scale:.1f}"  # noqa: E731
            out.append(f'<polygon points="{" ".join(pt(p) for p in r["ground"])}" fill="none" stroke="#222"/>')
            for c in r["cells"]:
                if c["levels"][0] <= k <= c["levels"][1]:
                    out.append(f'<polygon points="{" ".join(pt(p) for p in c["ring"])}" fill="{FILL.get(c["program"], "#999")}" '
                               f'stroke="#3a2a20" stroke-width="0.8"/>')
            for c in r["cells"]:
                if c["program"] == "room" and c["level"] == k and c["name"] in r.get("positions", {}):
                    x, y = pt(r["positions"][c["name"]]).split(",")
                    out.append(f'<circle cx="{x}" cy="{y}" r="1.6"/><text x="{float(x) + 3:.1f}" y="{float(y) + 3:.1f}">{c["name"]}</text>')
            sc = r.get("scores", {})
            note = " · ".join(f"{label} {sc[k_]:.2f}" for k_, label in (("affinity", "wishes"), ("area_deviation", "area off"), ("regularity", "regular")) if k_ in sc)
            out.append(f'<text x="{ox:.0f}" y="{(rows - k - 1) * h + 14:.0f}" font-size="10">{r.get("kind", "")} · level {k} · {note}</text>')
    out.append("</svg>")
    return "\n".join(out)


TINT = ("#e2a07a", "#8fb996", "#d8c26a", "#9fb4d9", "#d79ab5", "#b7a58c", "#93c9c4", "#c3a6dd", "#c9d08a", "#e6b8a2", "#8aa6a3", "#b58ea0")


def tints(groups: list[str]) -> dict[str, str]:
    return {g: TINT[i % len(TINT)] for i, g in enumerate(dict.fromkeys(groups))}


def _mix(a: str, b: str, t: float) -> str:
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t):02x}" for i in (1, 3, 5))


def group_svg(r: dict, scale: float = 14.0, pad: float = 24.0) -> str:
    """A `wings.solve` result, one plan per storey, the ground floor lowest: every department in one colour, its corridor paler, the outline
    of the storey below dashed, so that what hangs over can be seen."""
    pts = [q for c in r["cells"] for q in c["ring"]]
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    w = (max(p[0] for p in pts) - x0) * scale + 2 * pad
    h = (max(p[1] for p in pts) - y0) * scale + 2 * pad + 20
    n = r["levels"]
    tops = [g["name"] for g in r["groups"] if not g["parent"]]
    colour = tints(tops)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{n * h:.0f}" font-family="Helvetica, Arial, sans-serif">'
           '<rect width="100%" height="100%" fill="#faf7f2"/>']
    for k in range(n):
        oy = (n - k) * h - pad
        at = lambda p: f"{pad + (p[0] - x0) * scale:.1f} {oy - (p[1] - y0) * scale:.1f}"  # noqa: E731
        path = lambda c: " ".join("M" + " L".join(at(p) for p in ring) + "Z" for ring in [c["ring"], *c.get("holes", [])])  # noqa: E731
        on = [c for c in r["cells"] if c["levels"][0] <= k <= c["levels"][1]]
        for c in on:
            top = (c.get("group") or "").split("/")[0]
            fill = FILL[c["program"]] if c["program"] in ("stair", "elevator") else colour.get(top, "#e8e4dc")
            if c["program"] == "corridor":
                fill = _mix(fill, "#ffffff", 0.62) if top else "#cfe6ea"
            out.append(f'<path d="{path(c)}" fill="{fill}" fill-rule="evenodd" stroke="#2f2a26" stroke-width="1.2"/>')
        for c in r["cells"]:
            if k and c["levels"][0] <= k - 1 <= c["levels"][1]:
                out.append(f'<path d="{path(c)}" fill="none" stroke="#b03a2e" stroke-width="0.5" stroke-dasharray="3 4" opacity="0.5"/>')
        for c in on:
            if c["program"] == "corridor":
                continue
            from shapely.geometry import Polygon
            q = Polygon(c["ring"], c.get("holes")).buffer(-0.35)
            q = max(getattr(q, "geoms", [q]), key=lambda g: g.area).representative_point() if not q.is_empty else Polygon(c["ring"]).representative_point()
            x, y = at((q.x, q.y)).split()
            name = c["name"]
            grp = (c.get("group") or "").replace("/", "_")
            name = name[len(grp) + 1:] if grp and name.startswith(grp + "_") else name
            words = name.replace("_", " ").split(" ")
            lines = [" ".join(words[:2]), " ".join(words[2:])] if len(name) > 11 and len(words) > 2 else words if len(name) > 9 else [" ".join(words)]
            for i, line in enumerate([ln for ln in lines if ln]):
                out.append(f'<text x="{x}" y="{float(y) + 7.5 * i:.1f}" font-size="7" text-anchor="middle" fill="#1d1a17">{line}</text>')
        over = next((o for o in r.get("overhang", []) if o["level"] == k), None)
        note = f' · {over["area"]:g} m² over nothing, at most {over["reach"]:g} m out' if over and over["area"] >= 0.1 else ""
        out.append(f'<text x="{pad}" y="{(n - k - 1) * h + 16:.0f}" font-size="13" fill="#1d1a17">storey {k}{note}</text>')
    out.append("</svg>")
    return "\n".join(out)


def set_svg(r: dict, scale: float = 22.0, pad: float = 24.0) -> str:
    """A `gather.solve` result, one plan per storey, the ground floor lowest. A space is filled with the colour of the first set it is in, whole
    sets before loose ones, and carries a dot for every set, so one in several can be told. Walls inside a whole set are thin."""
    from shapely.geometry import Polygon
    x0, y0 = min(p[0] for s in r["storeys"] for p in s["ground"]), min(p[1] for s in r["storeys"] for p in s["ground"])
    w = (max(p[0] for s in r["storeys"] for p in s["ground"]) - x0) * scale + 2 * pad
    h = (max(p[1] for s in r["storeys"] for p in s["ground"]) - y0) * scale + 2 * pad + 20
    n = r["levels"]
    order = sorted(r["sets"], key=lambda s: (s["cohesion"] != "whole", -s["written"]))
    colour = tints([s["name"] for s in order])
    w = max(w, 560.0)
    foot = 22 + 16 * len(order)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{n * h + foot:.0f}" font-family="Helvetica, Arial, sans-serif">'
           '<rect width="100%" height="100%" fill="#faf7f2"/>']
    for k in range(n):
        oy = (n - k) * h - pad
        at = lambda p: f"{pad + (p[0] - x0) * scale:.1f} {oy - (p[1] - y0) * scale:.1f}"  # noqa: E731
        path = lambda c: " ".join("M" + " L".join(at(p) for p in ring) + "Z" for ring in [c["ring"], *c.get("holes", [])])  # noqa: E731
        ground = next(s["ground"] for s in r["storeys"] if s["level"] == k)
        out.append(f'<path d="M{" L".join(at(p) for p in ground)}Z" fill="none" stroke="#b9b1a5" stroke-width="1" stroke-dasharray="5 4"/>')
        for c in (c for c in r["cells"] if c["levels"][0] <= k <= c["levels"][1]):
            mine = [s["name"] for s in order if s["name"] in c["sets"]]
            fill = "#f3efe8" if c["program"] == "corridor" else FILL[c["program"]] if c["program"] != "room" else colour[mine[0]] if mine else "#dedad2"
            out.append(f'<path d="{path(c)}" fill="{fill}" fill-rule="evenodd" stroke="#2f2a26" stroke-width="1.4"/>')
            if c["program"] == "corridor":
                continue
            q = Polygon(c["ring"], c.get("holes"))
            deep = q.buffer(-0.7)
            q = (max(getattr(deep, "geoms", [deep]), key=lambda g: g.area) if not deep.is_empty else q).representative_point()
            x, y = (float(v) for v in at((q.x, q.y)).split())
            for i, line in enumerate(c["name"].split("_")):
                out.append(f'<text x="{x:.1f}" y="{y + 9 * i:.1f}" font-size="9" text-anchor="middle" fill="#1d1a17">{line}</text>')
            for i, name in enumerate(mine):
                out.append(f'<circle cx="{x + 9 * (i - (len(mine) - 1) / 2):.1f}" cy="{y - 13:.1f}" r="3.4" fill="{colour[name]}" stroke="#2f2a26" stroke-width="0.8"/>')
        out.append(f'<text x="{pad}" y="{(n - k - 1) * h + 16:.0f}" font-size="13" fill="#1d1a17">storey {k}</text>')
    for i, s in enumerate(order):
        y = n * h + 14 + 16 * i
        many = len(s["pieces"])
        says = f'{s["name"]}: {len(s["spaces"])} spaces, {s["cohesion"]}, {many} {"body" if many == 1 else "bodies"}' + (", broken" if s["met"] is False else "")
        out.append(f'<circle cx="{pad + 5}" cy="{y - 4:.0f}" r="5" fill="{colour[s["name"]]}" stroke="#2f2a26" stroke-width="0.8"/>'
                   f'<text x="{pad + 16}" y="{y:.0f}" font-size="12" fill="#1d1a17">{says}</text>')
    out.append("</svg>")
    return "\n".join(out)


def write_svg(solves: list[dict], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    drawn = {"wings": group_svg, "sets": set_svg}.get(solves[0].get("kind"))
    path.write_text(drawn(solves[0]) if drawn else svg(solves))
    return path
