"""Line chart in Insee house style: horizontal gridlines only, direct
end-of-line labels, time-proportional x axis.

Two things a public figure needs and a prototype did not. First, series count: Insee prints
figures with five, six and seven lines, so the cap is nine and the legend wraps rather than
dropping series. Second, a second value axis -- Insee's economic figures routinely plot a level
on the left and a contribution in points on the right, and a single-axis engine cannot say that
without lying about one of the two units.
"""

from __future__ import annotations

import math
import re
from statistics import median

from ..models.figures import LineSpec, Series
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

PLOT_H = 320.0
# Room for the right-hand axis: its tick labels sit outside the plot, not on the canvas edge.
RIGHT_AXIS_ROOM = 58.0
PERIOD_MONTH = re.compile(r"^(\d{4})-(\d{2})$")
PERIOD_QUARTER = re.compile(r"^(\d{4})-[TQ]([1-4])$")
PERIOD_YEAR = re.compile(r"^(\d{4})$")


def _to_ordinal(value: str) -> float | None:
    """Map a period label to a month ordinal, or a number to itself."""
    v = str(value).strip().replace("\u00a0", " ")
    m = PERIOD_MONTH.match(v)
    if m:
        return int(m.group(1)) * 12 + int(m.group(2)) - 1
    m = PERIOD_QUARTER.match(v)
    if m:
        return int(m.group(1)) * 12 + (int(m.group(2)) - 1) * 3
    m = PERIOD_YEAR.match(v)
    if m:
        return int(m.group(1)) * 12
    try:
        return float(v.replace(",", "."))
    except ValueError:
        return None


def _log_ticks(lo: float, hi: float) -> list[float]:
    """Decade ticks that cover [lo, hi]; thinned when the span is many decades."""
    first, last = math.floor(math.log10(lo)), math.ceil(math.log10(hi))
    decades = list(range(first, last + 1))
    step = max(1, math.ceil(len(decades) / 6))
    return [10.0**d for d in decades[::step]]


def _scale(lo: float, hi: float, log: bool):
    """A y-scale: data value -> pixel, optionally through log10."""
    f = (lambda v: math.log10(v)) if log else (lambda v: v)
    a, b = f(lo), f(hi)

    def y(value: float, top: float, bottom: float) -> float:
        if b == a:
            return bottom
        return bottom - (f(value) - a) / (b - a) * (bottom - top)

    return y


def render_line(spec: LineSpec, th=DEFAULT_THEME) -> str:
    meta = spec.meta
    series: list[Series] = list(spec.series)
    colors = series_colors(len(series), th)
    left = [s for s in series if s.axis != "right"]
    right = [s for s in series if s.axis == "right"]

    # -- x domain -----------------------------------------------------------
    raw_x = [p.x for s in series for p in s.points]
    ordinals = [_to_ordinal(x) for x in raw_x]
    temporal = all(o is not None for o in ordinals)
    monthly = any(
        PERIOD_MONTH.match(str(p.x).strip()) or PERIOD_QUARTER.match(str(p.x).strip()) for s in series for p in s.points
    )

    if temporal:
        x_domain = (float(min(ordinals)), float(max(ordinals)))  # type: ignore[arg-type]
    else:
        cats = list(dict.fromkeys(str(x) for x in raw_x))
        x_domain = (0.0, float(len(cats) - 1))
        cat_index = {c: float(i) for i, c in enumerate(cats)}

    def xpos(value: str) -> float:
        if temporal:
            return _to_ordinal(value)  # type: ignore[return-value]
        return cat_index[str(value)]

    # -- y domains ----------------------------------------------------------
    def domain(items: list[Series], ymin: float | None, ymax: float | None, *, zero: bool):
        values = [p.y for s in items for p in s.points]
        lo, hi = min(values), max(values)
        if zero and not spec.log:
            lo = min(lo, 0.0)
        if ymin is not None:
            lo = ymin
        if ymax is not None:
            hi = ymax
        if spec.log:
            lo, hi = max(lo, 1e-12), hi
            ticks = _log_ticks(lo, hi)
            return ticks[0], ticks[-1], ticks
        if hi == lo:
            hi = lo + 1
        ticks = nice_ticks(lo, hi, 6)
        return ticks[0], ticks[-1], ticks

    left_values = [p.y for s in left for p in s.points]
    if spec.reference is not None:
        left_values.append(spec.reference)
    if not left_values:  # only right-axis series: still needs a frame
        left_values = [p.y for s in series for p in s.points]
    lo, hi, ticks = domain(left, spec.y_min, spec.y_max, zero=spec.y_zero)
    if not left:
        lo, hi, ticks = domain(series, spec.y_min, spec.y_max, zero=spec.y_zero)
    r_lo = r_hi = 0.0
    r_ticks: list[float] = []
    if right:
        r_lo, r_hi, r_ticks = domain(right, spec.y2_min, spec.y2_max, zero=False)

    end_labels = spec.end_labels and len(series) <= 4 and not right
    head = header(meta)
    parts: list[str] = list(head.parts)
    top = head.height + 10

    # -- horizontal room ----------------------------------------------------
    label_room = 0.0
    if end_labels:
        longest = max((text_width(s.label, 11.5) for s in series), default=40.0)
        label_room = min(max(longest + 30, 110), 300)
    right_room = RIGHT_AXIS_ROOM if right else 0.0
    plot_x0 = MARGIN + 54
    plot_x1 = WIDTH - (label_room or right_room or MARGIN)
    plot_bottom = top + PLOT_H

    def px(value: str) -> float:
        d0, d1 = x_domain
        if d1 == d0:
            return plot_x0
        return plot_x0 + (xpos(value) - d0) / (d1 - d0) * (plot_x1 - plot_x0)

    def sx_ordinal(ordinal: float) -> float:
        d0, d1 = x_domain
        if d1 == d0:
            return plot_x0
        return plot_x0 + (ordinal - d0) / (d1 - d0) * (plot_x1 - plot_x0)

    if spec.y_title:
        parts.append(text(plot_x0, top - 6, spec.y_title, size=11, fill=MUTED))
    if spec.y2_title and right:
        parts.append(text(plot_x1, top - 6, spec.y2_title, size=11, fill=MUTED, anchor="end"))

    # -- legend (only when end labels do not fit) ---------------------------
    if not end_labels:
        block = legend(
            [(s.label, colors[i]) for i, s in enumerate(series)],
            MARGIN,
            top + 2,
            WIDTH - 2 * MARGIN,
            shape="line",
            th=th,
        )
        parts.extend(block.parts)
        top += block.height + 4
        plot_bottom += block.height + 4

    sy = _scale(lo, hi, spec.log)
    sy_right = _scale(r_lo, r_hi, log=False) if right else None

    # -- grid + left axis labels -------------------------------------------
    for tick in ticks:
        y = sy(tick, top, plot_bottom)
        if y < top - 1 or y > plot_bottom + 1:
            continue
        parts.append(line(plot_x0, y, plot_x1, y, color=GRID))
        parts.append(text(plot_x0 - 10, y + 4, axis_num(tick, spec.decimals), size=11, fill=MUTED, anchor="end"))
    parts.append(baseline(plot_bottom, plot_x0, plot_x1))

    # -- right axis: ticks and labels only, no second set of gridlines ------
    if right and sy_right is not None:
        r_dec = spec.y2_decimals if spec.y2_decimals is not None else spec.decimals
        for tick in r_ticks:
            y = sy_right(tick, top, plot_bottom)
            if y < top - 1 or y > plot_bottom + 1:
                continue
            parts.append(line(plot_x1, y, plot_x1 + 5, y, color=AXIS))
            parts.append(text(plot_x1 + 9, y + 4, axis_num(tick, r_dec), size=11, fill=MUTED, anchor="start"))

    # -- x ticks ------------------------------------------------------------
    for position, label in _x_ticks(raw_x, temporal, monthly):
        if temporal:
            x = sx_ordinal(position)
        else:
            d0, d1 = x_domain
            x = plot_x0 + (position - d0) / (d1 - d0) * (plot_x1 - plot_x0) if d1 != d0 else plot_x0
        if x < plot_x0 - 1 or x > plot_x1 + 1:
            continue
        parts.append(line(x, plot_bottom, x, plot_bottom + 5, color=AXIS))
        parts.append(text(x, plot_bottom + 19, label, size=11, fill=MUTED, anchor="middle"))

    # -- reference line -----------------------------------------------------
    if spec.reference is not None:
        y = sy(spec.reference, top, plot_bottom)
        parts.append(line(plot_x0, y, plot_x1, y, color="#8A8A8A", width=1, dash="5 4"))
        parts.append(
            text(
                plot_x1,
                y - 6,
                spec.reference_label or axis_num(spec.reference, spec.decimals),
                size=10.5,
                fill=MUTED,
                anchor="end",
            )
        )

    # -- series -------------------------------------------------------------
    labels_to_place: list[tuple[float, int]] = []
    for i, s in enumerate(series):
        color = colors[i]
        scale = sy_right if (s.axis == "right" and sy_right is not None) else sy
        points = sorted(s.points, key=lambda p: xpos(p.x))
        coords = [(px(p.x), scale(p.y, top, plot_bottom)) for p in points]

        # a genuine hole in the series breaks the line
        step = (
            median([abs(xpos(b.x) - xpos(a.x)) for a, b in zip(points, points[1:], strict=False)])
            if len(points) > 1
            else 0
        )
        segments: list[list[tuple[float, float]]] = [[coords[0]] if coords else []]
        paired = zip(points, coords, strict=False)
        shifted = zip(points[1:], coords[1:], strict=False)
        for (prev_pt, _prev_xy), (pt, xy) in zip(paired, shifted, strict=False):
            if temporal and step and abs(xpos(pt.x) - xpos(prev_pt.x)) > step * 1.8:
                segments.append([])
            segments[-1].append(xy)

        for segment in segments:
            if len(segment) < 2:
                continue
            d = " ".join(("M" if j == 0 else "L") + f"{x:.1f},{y:.1f}" for j, (x, y) in enumerate(segment))
            parts.append(
                f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.2" '
                f'stroke-linejoin="round" stroke-linecap="round"><title>{esc(s.label)}</title></path>'
            )

        lx, ly = coords[-1]
        parts.append(
            f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3.6" fill="{color}" stroke="#FFFFFF" stroke-width="1.4"/>'
        )
        if end_labels:
            labels_to_place.append((ly, i))

    # -- end labels, pushed apart so they never overlap ---------------------
    if end_labels:
        labels_to_place.sort()
        placed: list[float] = []
        for y, i in labels_to_place:
            target = y + 4
            if placed and target - placed[-1] < 16:
                target = placed[-1] + 16
            placed.append(target)
            label = series[i].label
            available = int((label_room - 18) / text_width("n", 11.5))
            if len(label) > available:
                label = label[: max(available - 1, 4)].rstrip() + "…"
            parts.append(text(plot_x1 + 10, target, label, size=11.5, fill=colors[i]))

    note_svg, bottom = notes(meta, plot_bottom + 42)
    return document("".join(parts) + note_svg, bottom + 16, meta.title, desc=_description(meta))


def _description(meta) -> str:
    """What a screen reader should hear: the title, the reading, and the source."""
    bits = [meta.title]
    if meta.unit:
        bits.append(meta.unit)
    if meta.lecture:
        bits.append(f"Lecture : {meta.lecture}")
    bits.append(f"Source : {meta.source}")
    return ". ".join(bits)


def _x_ticks(raw_x, temporal: bool, monthly: bool) -> list[tuple[float, str]]:
    if not temporal:
        cats = list(dict.fromkeys(str(x) for x in raw_x))
        n = len(cats)
        step = max(1, math.ceil(n / 8))
        return [(float(i), cats[i]) for i in range(0, n, step)]

    ordinals = [_to_ordinal(x) for x in raw_x]
    d0, d1 = min(ordinals), max(ordinals)  # type: ignore[type-var]
    years = list(range(int(d0) // 12, int(d1) // 12 + 1))
    target = 7 if monthly else 9
    step = max(1, math.ceil(len(years) / target))
    out: list[tuple[float, str]] = []
    for year in years:
        ordinal = year * 12
        if year % step == 0 and d0 <= ordinal <= d1:
            out.append((float(ordinal), str(year)))
    return out
