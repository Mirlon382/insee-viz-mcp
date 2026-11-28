"""Combo figures: columns with a line on a second axis, and stacked areas.

Insee's economic figures are built this way: contributions to growth as columns, the growth rate
itself as a line read on the right-hand axis (18 of 232 figures), and the same shape with a scatter
overlay for a third series (9 more). Three figures are stacked areas.

One engine covers the four marks because the geometry is shared: a category axis, one or two value
axes, and a band per category. What differs is how a series fills its band.
"""

from __future__ import annotations

from ..models.figures import ComboSpec
from ..style import (
    AXIS,
    DEFAULT_THEME,
    GRID,
    MARGIN,
    MUTED,
    WIDTH,
    axis_num,
    fr_num,
    nice_ticks,
    series_colors,
    text_width,
    wrap,
)
from ..svgkit import baseline, document, header, legend, line, notes, text

PLOT_H = 300.0
RIGHT_AXIS_ROOM = 56.0
BAND_FILL = 0.62


def render_combo(spec: ComboSpec, th=DEFAULT_THEME) -> str:
    meta = spec.meta
    names = [s.name for s in spec.series]
    marks = {s.name: s.mark for s in spec.series}
    axes = {s.name: s.axis for s in spec.series}
    colors = series_colors(len(names), th)
    color_of = {name: colors[i] for i, name in enumerate(names)}

    labels = list(dict.fromkeys(r.label for r in spec.rows))
    values = {(r.label, r.series): r.value for r in spec.rows}

    # -- stacking, computed once per category ---------------------------------
    left_names = [n for n in names if axes[n] == "left"]
    right_names = [n for n in names if axes[n] == "right"]
    stack_names = [n for n in left_names if marks[n] in {"column", "area"}]

    def stack_bottom(label: str, name: str) -> tuple[float, float]:
        """Start and end of a segment on the plotted axis.

        A line or a scatter does not stack -- it floats at its own value -- and an area with no
        stacking fills from zero. Only column and area series inside a stack accumulate, which is
        why the early return has to look at the mark and not only at the spec's stacking mode.
        """
        value = values.get((label, name), 0.0)
        if spec.stacking == "none" or name not in stack_names:
            return 0.0, value
        total_abs = sum(abs(values.get((label, n), 0.0)) for n in stack_names)
        pos = neg = 0.0
        for n in stack_names:
            v = values.get((label, n), 0.0)
            if spec.stacking == "percent" and total_abs:
                v = v / total_abs * 100.0
            if n == name:
                return (pos, pos + v) if v >= 0 else (neg, neg + v)
            if v >= 0:
                pos += v
            else:
                neg += v
        return 0.0, 0.0

    # -- domains --------------------------------------------------------------
    def domain(names_: list[str], ymin: float | None, ymax: float | None) -> tuple[float, float, list[float]]:
        collected: list[float] = []
        for label in labels:
            for name in names_:
                lo, hi = stack_bottom(label, name)
                collected += [lo, hi]
        lo = min([0.0, *collected]) if spec.y_zero else min(collected or [0.0])
        hi = max([0.0, *collected]) if spec.y_zero else max(collected or [1.0])
        if ymin is not None:
            lo = ymin
        if ymax is not None:
            hi = ymax
        if hi == lo:
            hi = lo + 1
        ticks = nice_ticks(lo, hi, 6)
        return ticks[0], ticks[-1], ticks

    l_lo, l_hi, l_ticks = domain(left_names, spec.y_min, spec.y_max)
    r_lo = r_hi = 0.0
    r_ticks: list[float] = []
    if right_names:
        r_lo, r_hi, r_ticks = domain(right_names, spec.y2_min, spec.y2_max)

    # -- frame ----------------------------------------------------------------
    head = header(meta)
    parts: list[str] = list(head.parts)
    top = head.height + 10

    block = legend([(name, color_of[name]) for name in names], MARGIN, top + 10, WIDTH - 2 * MARGIN, th=th)
    parts.extend(block.parts)
    top += block.height + 6

    plot_x0 = MARGIN + 52
    plot_x1 = WIDTH - (RIGHT_AXIS_ROOM if right_names else MARGIN)
    if spec.y_title:
        parts.append(text(plot_x0, top, spec.y_title, size=11, fill=MUTED))
    if spec.y2_title and right_names:
        parts.append(text(plot_x1, top, spec.y2_title, size=11, fill=MUTED, anchor="end"))
    plot_top = top + 14
    plot_bottom = plot_top + PLOT_H

    def sy(value: float) -> float:
        return plot_bottom - (value - l_lo) / (l_hi - l_lo) * (plot_bottom - plot_top)

    def sy2(value: float) -> float:
        if not right_names or r_hi == r_lo:
            return plot_bottom
        return plot_bottom - (value - r_lo) / (r_hi - r_lo) * (plot_bottom - plot_top)

    for tick in l_ticks:
        y = sy(tick)
        parts.append(line(plot_x0, y, plot_x1, y, color=GRID))
        parts.append(text(plot_x0 - 10, y + 4, axis_num(tick, spec.decimals), size=11, fill=MUTED, anchor="end"))
    if right_names:
        r_dec = spec.y2_decimals if spec.y2_decimals is not None else spec.decimals
        for tick in r_ticks:
            y = sy2(tick)
            parts.append(line(plot_x1, y, plot_x1 + 5, y, color=AXIS))
            parts.append(text(plot_x1 + 9, y + 4, axis_num(tick, r_dec), size=11, fill=MUTED, anchor="start"))
    parts.append(baseline(plot_bottom, plot_x0, plot_x1))

    band = (plot_x1 - plot_x0) / max(len(labels), 1)

    # -- columns --------------------------------------------------------------
    column_names = [n for n in names if marks[n] == "column"]
    col_bands = 1 if spec.stacking != "none" else max(len(column_names), 1)
    inner = band * BAND_FILL / col_bands
    for i, label in enumerate(labels):
        cx = plot_x0 + band * i + band / 2
        for k, name in enumerate(column_names):
            lo, hi = stack_bottom(label, name)
            axis_fn = sy if axes[name] == "left" else sy2
            y0, y1 = axis_fn(lo), axis_fn(hi)
            if spec.stacking == "none":
                x = cx - (col_bands * inner) / 2 + k * inner
                parts.append(
                    _fill(
                        x,
                        min(y0, y1),
                        inner - 4,
                        abs(y1 - y0),
                        color_of[name],
                        f"{label} — {name}",
                        _fmt(spec, values.get((label, name), 0.0)),
                    )
                )
            else:
                parts.append(
                    _fill(
                        cx - inner / 2,
                        min(y0, y1),
                        inner,
                        abs(y1 - y0),
                        color_of[name],
                        f"{label} — {name}",
                        _fmt(spec, values.get((label, name), 0.0)),
                    )
                )

    # -- areas: stacked from zero over the band centres ------------------------
    area_names = [n for n in names if marks[n] == "area"]
    if area_names:
        for name in area_names:
            top_pts, bottom_pts = [], []
            for i, label in enumerate(labels):
                cx = plot_x0 + band * i + band / 2
                lo, hi = stack_bottom(label, name)
                top_pts.append((cx, sy(hi)))
                bottom_pts.append((cx, sy(lo)))
            if len(top_pts) > 1:
                # a band that stops at the last category centre leaves a notch at each end;
                # Insee's areas run to the edge of the plot
                top_pts = [(plot_x0, top_pts[0][1]), *top_pts, (plot_x1, top_pts[-1][1])]
                bottom_pts = [(plot_x0, bottom_pts[0][1]), *bottom_pts, (plot_x1, bottom_pts[-1][1])]
                d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in top_pts)
                d += " L" + " L".join(f"{x:.1f},{y:.1f}" for x, y in reversed(bottom_pts)) + " Z"
                parts.append(
                    f'<path d="{d}" fill="{color_of[name]}" fill-opacity="0.92" stroke="#FFFFFF" stroke-width="1">'
                    f"<title>{name}</title></path>"
                )

    # -- lines and scatter overlays -------------------------------------------
    for name in names:
        if marks[name] not in {"line", "scatter"}:
            continue
        axis_fn = sy2 if axes[name] == "right" else sy
        pts = [
            (plot_x0 + band * i + band / 2, axis_fn(values.get((label, name), 0.0)))
            for i, label in enumerate(labels)
            if (label, name) in values
        ]
        if marks[name] == "line" and len(pts) > 1:
            d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
            parts.append(
                f'<path d="{d}" fill="none" stroke="{color_of[name]}" stroke-width="2.4" '
                f'stroke-linejoin="round"><title>{name}</title></path>'
            )
        for x, y in pts:
            parts.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="{color_of[name]}" stroke="#FFFFFF" '
                f'stroke-width="1.2"/>'
            )

    # -- category labels -------------------------------------------------------
    for i, label in enumerate(labels):
        cx = plot_x0 + band * i + band / 2
        lines = _fit_label(label, band - 6)
        for j, chunk in enumerate(lines):
            parts.append(text(cx, plot_bottom + 18 + j * 13, chunk, size=11, fill=MUTED, anchor="middle"))

    note_svg, bottom = notes(meta, plot_bottom + 34 + 13 * max(len(_fit_label(lab, band - 6)) for lab in labels))
    return document("".join(parts) + note_svg, bottom + 16, meta.title, desc=_description(meta))


def _fmt(spec: ComboSpec, value: float) -> str:
    body = fr_num(value, spec.decimals)
    return f"{body}{spec.value_suffix}" if spec.value_suffix else body


def _fit_label(label: str, width_px: float) -> list[str]:
    """Wrap a category label to the band it sits under; never wider than the band."""
    chunks = wrap(label, 18)
    out: list[str] = []
    for chunk in chunks:
        out.extend(_split_px(chunk, width_px))
    return out[:3] or [""]


def _split_px(value: str, max_px: float) -> list[str]:
    words = value.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if text_width(candidate, 11) <= max_px or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _fill(x: float, y: float, w: float, h: float, color: str, tooltip: str, value: str) -> str:
    return (
        f'<g><rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 0.8):.1f}" height="{max(h, 0.8):.1f}" '
        f'fill="{color}"/><title>{tooltip} : {value}</title></g>'
    )


def _description(meta) -> str:
    bits = [meta.title]
    if meta.unit:
        bits.append(meta.unit)
    if meta.lecture:
        bits.append(f"Lecture : {meta.lecture}")
    bits.append(f"Source : {meta.source}")
    return ". ".join(bits)
