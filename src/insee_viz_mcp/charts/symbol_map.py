"""Proportional-symbol map in Insee house style.

Nine figures in the harvested corpus are `mapbubble` rather than choropleths: the territory is drawn
only as an outline and a bubble carries the value. It is the right form when the indicator is a
volume -- jobs, inhabitants, euros -- and a choropleth of a raw count would just redraw the map of
where people live.
"""

from __future__ import annotations

import math

from .. import geo
from ..models.figures import SymbolSpec
from ..style import DEFAULT_THEME, MARGIN, MUTED, NO_DATA, WIDTH, fr_num, ramp, text_width
from ..svgkit import document, header, notes, rect, text

MAP_H = 560.0
MIN_R = 3.0
MAX_R = 26.0


def render_symbol_map(spec: SymbolSpec, th=DEFAULT_THEME) -> str:
    meta = spec.meta
    values = [float(r.value) for r in spec.rows if r.value is not None]
    if not values:
        raise ValueError("no numeric values to map")
    hi = max(values)
    lo = min(values)

    head = header(meta)
    parts: list[str] = list(head.parts)
    top = head.height + 4

    x0, y0, x1, y1 = geo.bounds(spec.level)
    avail_w = WIDTH - 2 * MARGIN
    scale = min(avail_w / (x1 - x0), MAP_H / (y1 - y0))
    map_w, map_h = (x1 - x0) * scale, (y1 - y0) * scale
    offset_x = MARGIN + (avail_w - map_w) / 2
    offset_y = top

    def project(point: tuple[float, float]) -> tuple[float, float]:
        px, py = point
        return offset_x + (px - x0) * scale, offset_y + (y1 - py) * scale

    # -- outlines first, so a bubble never hides a border -------------------
    for _code, polygons in geo.paths(spec.level):
        d_parts = []
        for polygon in polygons:
            for ring in polygon:
                pts = [project(pt) for pt in ring]
                if len(pts) < 3:
                    continue
                d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}" + "".join(f"L{x:.1f},{y:.1f}" for x, y in pts[1:]) + "Z"
                d_parts.append(d)
        if d_parts:
            parts.append(f'<path d="{" ".join(d_parts)}" fill="#F2F4F7" stroke="#FFFFFF" stroke-width="0.7"/>')

    centres = geo.centroids(spec.level)
    names = geo.names(spec.level)
    palette = ramp(3, spec.hue, th)

    def radius(value: float) -> float:
        """Area-proportional: a doubled value doubles the surface, not the diameter."""
        if hi <= 0:
            return MIN_R
        return MIN_R + (MAX_R - MIN_R) * math.sqrt(max(value, 0.0) / hi)

    def colour(value: float) -> str:
        if hi == lo:
            return palette[1]
        third = (value - lo) / (hi - lo)
        return palette[0] if third < 1 / 3 else palette[1] if third < 2 / 3 else palette[2]

    for row in sorted(spec.rows, key=lambda r: (r.value is None, r.value or 0), reverse=False):
        point = centres.get(str(row.code).strip().upper())
        if point is None or row.value is None:
            continue
        px, py = project(point)
        r = radius(float(row.value))
        label = f"{row.name or names.get(str(row.code).strip(), row.code)} : {fr_num(float(row.value), spec.decimals)}"
        parts.append(
            f'<g><circle cx="{px:.1f}" cy="{py:.1f}" r="{r:.1f}" fill="{colour(float(row.value))}" '
            f'fill-opacity="0.78" stroke="#FFFFFF" stroke-width="1"><title>{label}{spec.value_suffix or ""}</title></circle></g>'
        )

    # -- legend: three size references, and the credit ----------------------
    legend_y = offset_y + map_h + 22
    refs = [hi, (hi + lo) / 2, lo]
    cursor = MARGIN
    parts.append(text(MARGIN, legend_y, "Effectif", size=10.5, fill=MUTED))
    cursor = MARGIN
    for ref in refs:
        r = radius(float(ref))
        cy = legend_y + 30
        label = f"{fr_num(float(ref), spec.decimals)}{spec.value_suffix or ''}"
        parts.append(
            f'<circle cx="{cursor + r:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{palette[1]}" fill-opacity="0.78" '
            f'stroke="#FFFFFF" stroke-width="1"/>'
        )
        parts.append(text(cursor + 2 * r + 8, cy + 4, label, size=10, fill=MUTED))
        # measured: a long suffix (" emplois") must not run into the next reference
        cursor += 2 * r + 8 + text_width(label, 10) + 26

    missing = sum(1 for row in spec.rows if row.value is None or str(row.code).strip().upper() not in centres)
    if missing:
        parts.append(rect(MARGIN, legend_y + 46, 14, 12, NO_DATA))
        parts.append(text(MARGIN + 20, legend_y + 56, f"{missing} territoire(s) sans valeur", size=10, fill=MUTED))

    credit = spec.credit or ("©IGN-Insee" if "insee" in meta.source.lower() else None)
    if credit:
        parts.append(text(WIDTH - MARGIN, legend_y - 4, credit, size=9.5, fill=MUTED, anchor="end"))

    note_svg, bottom = notes(meta, legend_y + 72)
    return document("".join(parts) + note_svg, bottom + 16, meta.title, desc=_description(meta))


def _description(meta) -> str:
    bits = [meta.title]
    if meta.unit:
        bits.append(meta.unit)
    if meta.lecture:
        bits.append(f"Lecture : {meta.lecture}")
    bits.append(f"Source : {meta.source}")
    return ". ".join(bits)
