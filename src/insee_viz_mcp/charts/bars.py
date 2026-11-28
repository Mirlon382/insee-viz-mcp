"""Bar chart in Insee house style.

Four shapes, one geometry:

* single series, ranked -- one blue, an optional highlight, value at the bar end;
* grouped series (2 to 8) -- side by side, legend under the title, no end labels;
* stacked, normal or 100 % -- segments accumulate from the zero line, and a negative segment
  (a contribution that subtracts) grows on the other side of it;
* vertical variants of all three, for short ordered labels.

Stacking is a mode, not a bigger cap: 43 of 232 published Insee figures are stacked, and drawing
stacked data side by side answers a different question.
"""

from __future__ import annotations

from ..models.figures import BarSpec
from ..style import (
    AXIS,
    DEFAULT_THEME,
    GRID,
    MARGIN,
    MUTED,
    NBSP_NARROW,
    WIDTH,
    axis_num,
    esc,
    fr_num,
    nice_ticks,
    series_colors,
    text_width,
    wrap,
)
from ..svgkit import baseline, document, header, legend, line, notes, rect, text

ROW_H = 30.0
GROUP_BAR_H = 15.0
GROUP_GAP = 3.0
STACK_BAR_H = 20.0
VERTICAL_PLOT_H = 210.0
MIN_SEGMENT_LABEL_PX = 34.0


class Scale:
    """Maps a data domain onto pixels (linear)."""

    def __init__(self, dmin: float, dmax: float, pmin: float, pmax: float):
        self.dmin, self.dmax, self.pmin, self.pmax = dmin, dmax, pmin, pmax

    def __call__(self, value: float) -> float:
        if self.dmax == self.dmin:
            return self.pmin
        ratio = (value - self.dmin) / (self.dmax - self.dmin)
        return self.pmin + ratio * (self.pmax - self.pmin)


def _value_label(spec: BarSpec, value: float, *, percent: bool = False) -> str:
    body = fr_num(value, 1 if percent else spec.decimals)
    if percent:
        return f"{body}{NBSP_NARROW}%"
    return f"{body}{NBSP_NARROW}{spec.value_suffix}" if spec.value_suffix else body


def _series_names(rows) -> list[str]:
    return list(dict.fromkeys(r.series for r in rows if r.series))


def _stack_matrix(spec: BarSpec, labels: list[str], names: list[str]) -> dict[str, dict[str, float]]:
    """Value per (category, series), turned into shares when the stack is a 100 % one.

    A negative part is kept negative: a contribution can subtract, and a 100 % stack only makes
    sense if the shares are computed on the absolute total, so they still sum to 100 in magnitude.
    """
    matrix = {lab: {name: 0.0 for name in names} for lab in labels}
    for row in spec.rows:
        if row.series:
            matrix[row.label][row.series] = float(row.value)
    if spec.stacking == "percent":
        for shares in matrix.values():
            total = sum(abs(v) for v in shares.values())
            if total:
                for name in shares:
                    shares[name] = shares[name] / total * 100.0
    return matrix


def render_bars(spec: BarSpec, th=DEFAULT_THEME) -> str:
    meta = spec.meta
    rows = list(spec.rows)
    names = _series_names(rows)
    grouped = bool(names)
    stacked = grouped and spec.stacking != "none"
    colors = series_colors(max(len(names), 1), th)
    labels = list(dict.fromkeys(r.label for r in rows))

    if spec.sort != "none":
        totals = {lab: sum(r.value for r in rows if r.label == lab) for lab in labels}
        labels.sort(key=lambda lab: totals[lab], reverse=(spec.sort == "desc"))

    values = [r.value for r in rows]
    wrapped = {lab: wrap(lab, 40)[:2] for lab in labels}
    max_lines = max(len(v) for v in wrapped.values())
    matrix = _stack_matrix(spec, labels, names) if stacked else {}

    head = header(meta)
    parts: list[str] = list(head.parts)
    top = head.height

    if grouped:
        block = legend(
            [(name, colors[i]) for i, name in enumerate(names)],
            MARGIN,
            top + 10,
            WIDTH - 2 * MARGIN,
            th=th,
        )
        parts.extend(block.parts)
        top += block.height + 6

    if stacked:
        if spec.stacking == "percent":
            # A 100 % stack with no subtracting part is a 0-100 axis; reserving the negative half
            # for nothing shrinks every bar by two and reads as if a loss were possible there.
            has_negative = any(v < 0 for shares in matrix.values() for v in shares.values())
            if has_negative:
                data_lo, data_hi = -100.0, 100.0
                ticks = [-100.0, -50.0, 0.0, 50.0, 100.0]
            else:
                data_lo, data_hi = 0.0, 100.0
                ticks = [0.0, 20.0, 40.0, 60.0, 80.0, 100.0]
        else:
            lows, highs = [], []
            for shares in matrix.values():
                pos = sum(v for v in shares.values() if v > 0)
                neg = sum(v for v in shares.values() if v < 0)
                lows.append(neg)
                highs.append(pos)
            data_lo, data_hi = min(0.0, min(lows)), max(0.0, max(highs))
            ticks = nice_ticks(data_lo, data_hi, 6)
    else:
        data_lo = min(0.0, min(values))
        data_hi = max(0.0, max(values))
        if data_hi == data_lo:
            data_hi = data_lo + 1.0
        ticks = nice_ticks(data_lo, data_hi, 6)
    domain_lo, domain_hi = ticks[0], ticks[-1]

    if spec.orientation == "horizontal":
        label_col = min(
            max(90.0, max((max((len(x) for x in v), default=0) for v in wrapped.values()), default=8) * 6.9), 330.0
        )
        if max_lines > 1:
            label_col += 10
        label_values = [_value_label(spec, v) for v in values] if spec.show_values and not grouped else []
        value_space = max((len(v) for v in label_values), default=0) * 6.4 + 14
        plot_x0 = MARGIN + label_col + 14
        plot_x1 = WIDTH - MARGIN - value_space
        sx = Scale(domain_lo, domain_hi, plot_x0, plot_x1)

        row_h = max(ROW_H, 34.0 if max_lines > 1 else ROW_H)
        if grouped and not stacked:
            row_h = max(row_h, len(names) * (GROUP_BAR_H + GROUP_GAP) + 10)
        plot_top = top + 6
        plot_bottom = plot_top + row_h * len(labels)

        for tick in ticks:
            x = sx(tick)
            parts.append(line(x, plot_top - 6, x, plot_bottom, color=GRID))
            parts.append(text(x, plot_bottom + 17, axis_num(tick, spec.decimals), size=11, fill=MUTED, anchor="middle"))
        parts.append(line(sx(0), plot_top - 6, sx(0), plot_bottom, color=AXIS))

        for i, lab in enumerate(labels):
            cy = plot_top + row_h * i + row_h / 2
            lines = wrapped[lab]
            first_y = cy - (len(lines) - 1) * 7 + 4
            for j, chunk in enumerate(lines):
                parts.append(text(plot_x0 - 14, first_y + j * 14, chunk, size=12, anchor="end"))

            if stacked:
                parts.extend(
                    _stacked_horizontal(lab=lab, matrix=matrix, names=names, colors=colors, sx=sx, cy=cy, spec=spec)
                )
            elif grouped:
                total_h = len(names) * (GROUP_BAR_H + GROUP_GAP) - GROUP_GAP
                for k, name in enumerate(names):
                    value = next(r.value for r in rows if r.label == lab and r.series == name)
                    y = cy - total_h / 2 + k * (GROUP_BAR_H + GROUP_GAP)
                    parts.append(
                        _bar_geom(
                            min(sx(0), sx(value)),
                            y,
                            abs(sx(value) - sx(0)),
                            GROUP_BAR_H,
                            colors[k],
                            f"{lab} — {name}",
                            spec,
                            value,
                        )
                    )
            else:
                value = next(r.value for r in rows if r.label == lab)
                color = th.bar_main
                if spec.highlight:
                    color = th.bar_main if lab == spec.highlight else th.bar_soft
                parts.append(
                    _bar_geom(min(sx(0), sx(value)), cy - 9, abs(sx(value) - sx(0)), 18, color, lab, spec, value)
                )
                if spec.show_values:
                    anchor = "start" if value >= 0 else "end"
                    parts.append(
                        text(
                            sx(value) + (6 if value >= 0 else -6),
                            cy + 4,
                            _value_label(spec, value),
                            size=11,
                            anchor=anchor,
                        )
                    )
        plot_bottom += 10

    else:  # vertical
        plot_x0, plot_x1 = MARGIN, WIDTH - MARGIN
        plot_top = top + 18
        plot_bottom = plot_top + VERTICAL_PLOT_H
        sy = Scale(domain_lo, domain_hi, plot_bottom, plot_top)

        for tick in ticks:
            y = sy(tick)
            parts.append(line(plot_x0, y, plot_x1, y, color=GRID))
            parts.append(text(plot_x0 - 10, y + 4, axis_num(tick, spec.decimals), size=11, fill=MUTED, anchor="end"))
        parts.append(baseline(plot_bottom, plot_x0, plot_x1))
        parts.append(line(plot_x0, sy(0), plot_x1, sy(0), color=AXIS))

        band = (plot_x1 - plot_x0) / max(len(labels), 1)
        bar_w = min(band * 0.55, 64)
        for i, lab in enumerate(labels):
            cx = plot_x0 + band * i + band / 2
            if stacked:
                parts.extend(
                    _stacked_vertical(
                        lab=lab, matrix=matrix, names=names, colors=colors, sy=sy, cx=cx, bar_w=bar_w, spec=spec
                    )
                )
            elif grouped:
                inner = bar_w / len(names)
                for k, name in enumerate(names):
                    value = next(r.value for r in rows if r.label == lab and r.series == name)
                    x = cx - bar_w / 2 + k * inner
                    parts.append(
                        _bar_geom(
                            x,
                            min(sy(0), sy(value)),
                            inner - 3,
                            abs(sy(value) - sy(0)),
                            colors[k],
                            f"{lab} — {name}",
                            spec,
                            value,
                        )
                    )
            else:
                value = next(r.value for r in rows if r.label == lab)
                color = th.bar_main if (not spec.highlight or lab == spec.highlight) else th.bar_soft
                parts.append(
                    _bar_geom(
                        cx - bar_w / 2, min(sy(0), sy(value)), bar_w, abs(sy(value) - sy(0)), color, lab, spec, value
                    )
                )
                if spec.show_values:
                    parts.append(text(cx, sy(value) - 7, _value_label(spec, value), size=11, anchor="middle"))
            for j, chunk in enumerate(wrapped[lab]):
                parts.append(text(cx, plot_bottom + 18 + j * 13, chunk, size=11, fill=MUTED, anchor="middle"))

    note_svg, bottom = notes(meta, plot_bottom + 36)
    return document("".join(parts) + note_svg, bottom + 16, meta.title, desc=_description(meta))


def _segment_label(spec: BarSpec, value: float, pixels: float, x: float, y: float) -> str:
    """A value printed inside a segment, but only when the segment can hold it.

    Insee prints shares inside wide segments and leaves narrow ones bare; a label spilling over
    two segments reads as belonging to the wrong one, which is worse than no label.
    """
    label = _value_label(spec, value, percent=spec.stacking == "percent")
    if pixels < max(MIN_SEGMENT_LABEL_PX, text_width(label, 10.5) + 8):
        return ""
    return text(x, y, label, size=10.5, fill="#FFFFFF", anchor="middle", weight=600)


def _stacked_horizontal(*, lab, matrix, names, colors, sx, cy, spec) -> list[str]:
    """Segments accumulate from the zero line; negatives grow leftwards from it."""
    out: list[str] = []
    pos = neg = 0.0
    for k, name in enumerate(names):
        value = matrix[lab][name]
        start = pos if value >= 0 else neg
        end = start + value
        x0, x1 = sx(start), sx(end)
        width = abs(x1 - x0)
        out.append(
            _bar_geom(min(x0, x1), cy - STACK_BAR_H / 2, width, STACK_BAR_H, colors[k], f"{lab} — {name}", spec, value)
        )
        out.append(_segment_label(spec, value, width, (x0 + x1) / 2, cy + 4))
        if value >= 0:
            pos = end
        else:
            neg = end
    return [p for p in out if p]


def _stacked_vertical(*, lab, matrix, names, colors, sy, cx, bar_w, spec) -> list[str]:
    out: list[str] = []
    pos = neg = 0.0
    for k, name in enumerate(names):
        value = matrix[lab][name]
        start = pos if value >= 0 else neg
        end = start + value
        y0, y1 = sy(start), sy(end)
        height = abs(y1 - y0)
        out.append(_bar_geom(cx - bar_w / 2, min(y0, y1), bar_w, height, colors[k], f"{lab} — {name}", spec, value))
        out.append(_segment_label(spec, value, height, cx, (y0 + y1) / 2 + 4))
        if value >= 0:
            pos = end
        else:
            neg = end
    return [p for p in out if p]


def _description(meta) -> str:
    """What a screen reader should hear: the title, the reading, and the source."""
    bits = [meta.title]
    if meta.unit:
        bits.append(meta.unit)
    if meta.lecture:
        bits.append(f"Lecture : {meta.lecture}")
    bits.append(f"Source : {meta.source}")
    return ". ".join(bits)


def _bar_geom(x, y, w, h, color, tooltip, spec, value) -> str:
    """A filled bar with a native SVG tooltip."""
    label = esc(tooltip) + " : " + esc(_value_label(spec, value, percent=spec.stacking == "percent"))
    return f"<g>{rect(x, y, max(w, 0.8), max(h, 0.8), color)}<title>{label}</title></g>"
