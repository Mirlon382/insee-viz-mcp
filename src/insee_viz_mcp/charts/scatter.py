"""Scatter plot in Insee house style: two numerics, direct point labels, optional fit line.

Insee publishes seven nuages in the harvested corpus and uses a scatter as an overlay in eleven
more. The house rules still apply: horizontal gridlines only, tick marks of length 0, no frame, and
labels printed beside the points that matter rather than a tooltip nobody sees in print.
"""

from __future__ import annotations

from ..models.figures import ScatterSpec
from ..style import (
    AXIS,
    DEFAULT_THEME,
    GRID,
    MARGIN,
    MUTED,
    WIDTH,
    axis_num,
    esc,
    nice_ticks,
    series_colors,
    text_width,
)
from ..svgkit import baseline, document, header, legend, line, notes, text

PLOT_H = 330.0
LEFT_ROOM = 58.0
BOTTOM_ROOM = 46.0
DOT_R = 4.2


def _fit(points: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Least-squares slope and intercept; None when x has no variance."""
    n = len(points)
    if n < 2:
        return None
    mean_x = sum(p[0] for p in points) / n
    mean_y = sum(p[1] for p in points) / n
    sxx = sum((p[0] - mean_x) ** 2 for p in points)
    if sxx == 0:
        return None
    sxy = sum((p[0] - mean_x) * (p[1] - mean_y) for p in points)
    slope = sxy / sxx
    return slope, mean_y - slope * mean_x


def render_scatter(spec: ScatterSpec, th=DEFAULT_THEME) -> str:
    meta = spec.meta
    rows = list(spec.rows)
    groups = list(dict.fromkeys(r.group for r in rows if r.group))
    colors = series_colors(max(len(groups), 1), th)

    def color_of(group: str | None) -> str:
        if not groups or group is None:
            return th.series[0]
        return colors[groups.index(group)]

    xs = [r.x for r in rows]
    ys = [r.y for r in rows]
    x_lo, x_hi = min(xs), max(xs)
    y_lo, y_hi = min(ys), max(ys)
    if spec.x_zero:
        x_lo = min(x_lo, 0.0)
    if spec.y_zero:
        y_lo = min(y_lo, 0.0)
    if spec.x_min is not None:
        x_lo = spec.x_min
    if spec.x_max is not None:
        x_hi = spec.x_max
    if spec.y_min is not None:
        y_lo = spec.y_min
    if spec.y_max is not None:
        y_hi = spec.y_max
    if x_hi == x_lo:
        x_hi = x_lo + 1
    if y_hi == y_lo:
        y_hi = y_lo + 1
    x_ticks = nice_ticks(x_lo, x_hi, 6)
    y_ticks = nice_ticks(y_lo, y_hi, 6)
    x_lo, x_hi = x_ticks[0], x_ticks[-1]
    y_lo, y_hi = y_ticks[0], y_ticks[-1]

    head = header(meta)
    parts: list[str] = list(head.parts)
    top = head.height + 10

    if groups:
        block = legend([(g, colors[i]) for i, g in enumerate(groups)], MARGIN, top + 10, WIDTH - 2 * MARGIN, th=th)
        parts.extend(block.parts)
        top += block.height + 6

    plot_x0, plot_x1 = MARGIN + LEFT_ROOM, WIDTH - MARGIN - 10
    plot_top = top + 14
    plot_bottom = plot_top + PLOT_H

    def sx(value: float) -> float:
        return plot_x0 + (value - x_lo) / (x_hi - x_lo) * (plot_x1 - plot_x0)

    def sy(value: float) -> float:
        return plot_bottom - (value - y_lo) / (y_hi - y_lo) * (plot_bottom - plot_top)

    if spec.y_title:
        parts.append(text(plot_x0, top, spec.y_title, size=11, fill=MUTED))

    for tick in y_ticks:
        y = sy(tick)
        parts.append(line(plot_x0, y, plot_x1, y, color=GRID))
        parts.append(text(plot_x0 - 10, y + 4, axis_num(tick, spec.decimals_y), size=11, fill=MUTED, anchor="end"))
    for tick in x_ticks:
        x = sx(tick)
        parts.append(line(x, plot_bottom, x, plot_bottom + 5, color=AXIS))
        parts.append(text(x, plot_bottom + 19, axis_num(tick, spec.decimals_x), size=11, fill=MUTED, anchor="middle"))
    parts.append(baseline(plot_bottom, plot_x0, plot_x1))
    if spec.x_title:
        parts.append(text(plot_x1, plot_bottom + 38, spec.x_title, size=11, fill=MUTED, anchor="end"))

    # -- fit line -----------------------------------------------------------
    if spec.fit:
        fitted = _fit([(r.x, r.y) for r in rows])
        if fitted is not None:
            slope, intercept = fitted
            y_at_x0, y_at_x1 = slope * x_lo + intercept, slope * x_hi + intercept
            parts.append(
                f'<path d="M{sx(x_lo):.1f},{sy(y_at_x0):.1f} L{sx(x_hi):.1f},{sy(y_at_x1):.1f}" fill="none" '
                f'stroke="#8A8A8A" stroke-width="1.4" stroke-dasharray="6 4"/>'
            )
            if spec.fit_label:
                parts.append(text(plot_x1, plot_top - 4, spec.fit_label, size=10.5, fill=MUTED, anchor="end"))

    # -- points, then the labels that fit around them -----------------------
    placed: list[tuple[float, float, float, float]] = []
    dots: list[tuple[float, float]] = []
    labelled: list[tuple[float, float, str, str]] = []
    for r in rows:
        px, py = sx(r.x), sy(r.y)
        if not (plot_x0 - 2 <= px <= plot_x1 + 2 and plot_top - 2 <= py <= plot_bottom + 2):
            continue
        dots.append((px, py))
        parts.append(
            f'<g><circle cx="{px:.1f}" cy="{py:.1f}" r="{DOT_R}" fill="{color_of(r.group)}" fill-opacity="0.85" '
            f'stroke="#FFFFFF" stroke-width="1"/>'
            f"<title>{esc(r.label or 'point')} : {axis_num(r.x, spec.decimals_x)} ; "
            f"{axis_num(r.y, spec.decimals_y)}</title></g>"
        )
        if spec.show_labels and r.label:
            labelled.append((px, py, r.label, color_of(r.group)))

    for px, py, label, color in labelled:
        w = text_width(label, 10.5)
        # pad by 4 px: two labels 2 px apart read as one corrupted string, which is worse than
        # dropping the second one
        box = (px + 7, py - 13, px + 7 + w + 4, py + 1)
        if box[2] > plot_x1 + 6 or box[3] < plot_top - 4:
            continue
        if any(not (box[2] < o[0] - 4 or box[0] > o[2] + 4 or box[3] < o[1] - 4 or box[1] > o[3] + 4) for o in placed):
            continue  # a second label in the same spot reads as the point's value, so it is dropped
        if any(
            (ox, oy) != (px, py) and box[0] - 5 <= ox <= box[2] + 5 and box[1] - 4 <= oy <= box[3] + 4
            for ox, oy in dots
        ):
            continue  # a dot printed under a label reads as a strikethrough on the number
        placed.append(box)
        parts.append(text(px + 7, py - 3, label, size=10.5, fill=color))

    note_svg, bottom = notes(meta, plot_bottom + BOTTOM_ROOM)
    return document("".join(parts) + note_svg, bottom + 16, meta.title, desc=_description(meta))


def _description(meta) -> str:
    bits = [meta.title]
    if meta.unit:
        bits.append(meta.unit)
    if meta.lecture:
        bits.append(f"Lecture : {meta.lecture}")
    bits.append(f"Source : {meta.source}")
    return ". ".join(bits)
