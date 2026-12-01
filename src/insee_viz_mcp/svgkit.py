"""Small SVG toolkit: primitives, figure header and source/notes block."""

from __future__ import annotations

from dataclasses import dataclass, field

from .style import (
    AXIS,
    DEFAULT_THEME,
    FONT,
    GRID,
    INK,
    MARGIN,
    MUTED,
    NBSP_NARROW,
    WIDTH,
    esc,
    text_width,
    wrap,
)


def text(
    x: float,
    y: float,
    value: object,
    *,
    size: float = 12,
    fill: str = INK,
    anchor: str = "start",
    weight: str | int = "normal",
    style: str = "",
    opacity: float | None = None,
) -> str:
    parts = [
        f'x="{x:.1f}" y="{y:.1f}"',
        f'font-family="{FONT}"',
        f'font-size="{size}"',
        f'fill="{fill}"',
        f'text-anchor="{anchor}"',
    ]
    if weight != "normal":
        parts.append(f'font-weight="{weight}"')
    if style:
        parts.append(f'font-style="{style}"')
    if opacity is not None:
        parts.append(f'opacity="{opacity}"')
    return f"<text {' '.join(parts)}>{esc(value)}</text>"


def line(
    x1: float, y1: float, x2: float, y2: float, color: str = GRID, width: float = 1, dash: str | None = None
) -> str:
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
        f'stroke="{color}" stroke-width="{width}"{extra}/>'
    )


def rect(
    x: float, y: float, w: float, h: float, fill: str, stroke: str | None = None, stroke_width: float = 0, rx: float = 0
) -> str:
    extra = ""
    if stroke:
        extra += f' stroke="{stroke}" stroke-width="{stroke_width}"'
    if rx:
        extra += f' rx="{rx}"'
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 0):.1f}" height="{max(h, 0):.1f}" fill="{fill}"{extra}/>'


def path(d: str, fill: str, stroke: str | None = None, stroke_width: float = 0) -> str:
    extra = f' stroke="{stroke}" stroke-width="{stroke_width}" stroke-linejoin="round"' if stroke else ""
    return f'<path d="{d}" fill="{fill}"{extra}/>'


@dataclass
class Header:
    parts: list[str] = field(default_factory=list)
    height: float = 0.0


@dataclass
class Legend:
    """A laid-out legend: its SVG parts and the vertical space it consumed."""

    parts: list[str] = field(default_factory=list)
    height: float = 0.0


def legend(
    items: list[tuple[str, str]],
    x: float,
    y: float,
    max_width: float,
    *,
    size: float = 11.5,
    swatch: float = 10.0,
    item_gap: float = 18.0,
    row_h: float = 20.0,
    shape: str = "square",
    th=None,
) -> Legend:
    """Insee's legend: square swatch + label, horizontal, wrapping by row, centred when it fits.

    `items` are `(label, colour)` pairs in series order. The wrap is measured with
    `style.text_width`, so a legend with nine series takes three rows instead of running off the
    canvas or silently dropping series -- which is what a fixed `SERIES[i % 6]` palette used to do.
    """
    th = th or DEFAULT_THEME
    if not items:
        return Legend()

    rows: list[list[tuple[str, str, float]]] = [[]]
    used = 0.0
    for label, color in items:
        width = swatch + 6 + text_width(label, size)
        extra = width + (item_gap if rows[-1] else 0.0)
        if rows[-1] and used + extra > max_width:
            rows.append([])
            used = 0.0
            extra = width
        rows[-1].append((label, color, width))
        used += extra

    parts: list[str] = []
    for row in rows:
        row_width = sum(w for _, _, w in row) + item_gap * (len(row) - 1)
        # Insee centres a legend that fits on one row, and starts flush left once it wraps.
        cursor = x + (max_width - row_width) / 2 if len(rows) == 1 else x
        for label, color, width in row:
            if shape == "line":
                # a line series' legend key is a segment, not a filled square
                parts.append(line(cursor, y - 4, cursor + swatch + 6, y - 4, color=color, width=2.5))
            else:
                parts.append(rect(cursor, y - swatch + 1, swatch, swatch, color, rx=1))
            parts.append(text(cursor + swatch + 6, y + 1, label, size=size))
            cursor += width + item_gap
        y += row_h

    return Legend(parts=parts, height=len(rows) * row_h)


def axis_title(value: object, x: float, y: float, *, anchor: str = "start", size: float = 11.5) -> str:
    """The unit printed at the axis end, which is how Insee titles an axis ('en %', 'points')."""
    return text(x, y, value, size=size, fill=MUTED, anchor=anchor)


def annotation(label: str, x: float, y: float, *, target: tuple[float, float] | None = None, color: str = INK) -> str:
    """A printed callout with an optional leader to the point it comments on.

    Insee annotates the region an article is about ('Bretagne : 36 %'); the leader keeps the
    label from being mistaken for a data label that belongs to a neighbouring territory.
    """
    parts = []
    if target is not None:
        tx, ty = target
        parts.append(
            f'<polyline points="{tx:.1f},{ty:.1f} {x - 6:.1f},{y + 4:.1f}" fill="none" '
            f'stroke="{color}" stroke-width="0.9"/>'
        )
        parts.append(f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="2.6" fill="{color}"/>')
    parts.append(text(x, y, label, size=11, fill=color, weight=600))
    return "".join(parts)


def header(meta, *, top: float = 30, note: str | None = None) -> Header:
    """Figure title + unit line, left aligned, above the plot area.

    Long titles wrap onto two lines (Insee titles are statements, not labels,
    so they are never truncated).
    """
    parts: list[str] = []
    title = f"Figure {meta.number} – {meta.title}" if meta.number else meta.title
    lines = wrap(title, 88)[:2]
    y = top
    for line_text in lines:
        parts.append(text(MARGIN, y, line_text, size=15.5, weight=600))
        y += 20
    height = y - 2
    if meta.unit:
        parts.append(text(MARGIN, height, meta.unit, size=12, fill=MUTED))
        height += 18
    if note:
        parts.append(text(MARGIN, height, note, size=11, fill=MUTED, style="italic"))
        height += 16
    if getattr(meta, "brand", False):
        parts.append(text(WIDTH - MARGIN, top - 2, "Insee", size=18, fill=MUTED, anchor="end", weight=700))
    return Header(parts=parts, height=height + 10)


def notes(meta, y: float, *, width: int = WIDTH) -> tuple[str, float]:
    """Lecture / Champ / Note / Source, wrapped, small grey, Insee order."""
    blocks: list[tuple[str, str]] = []
    if meta.lecture:
        blocks.append(("Lecture", meta.lecture))
    if meta.champ:
        blocks.append(("Champ", meta.champ))
    if meta.note:
        blocks.append(("Note", meta.note))
    blocks.append(("Source", meta.source))

    parts: list[str] = []
    # Measured, not counted: at 11 px a line of 150 characters overflows the 920 px canvas, and
    # the clipped tail is exactly the value the Lecture sentence exists to carry. The label is part
    # of the first line's width -- forgetting it is what pushed "du panier..." off the right edge.
    limit = width - 2 * MARGIN
    for label, value in blocks:
        prefix = f"{label}{NBSP_NARROW}: "
        prefix_px = text_width(prefix, 11)
        lines: list[str] = []
        current = ""
        for word in str(value).split():
            candidate = f"{current} {word}".strip()
            available = limit - (prefix_px if not lines else 0)
            if text_width(candidate, 11) <= available or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
        parts.append(text(MARGIN, y, prefix + lines[0], size=11, fill=MUTED))
        y += 15
        for extra in lines[1:]:
            parts.append(text(MARGIN, y, extra, size=11, fill=MUTED))
            y += 15
    return "".join(parts), y


def document(body: str, height: float, title: str, desc: str | None = None) -> str:
    """The SVG document: a title and, when there is one, the reading a screen reader gets."""
    description = f"<desc>{esc(desc)}</desc>" if desc else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height:.0f}" '
        f'viewBox="0 0 {WIDTH} {height:.0f}" role="img" aria-label="{esc(title)}">'
        f"<title>{esc(title)}</title>"
        f"{description}"
        f'<rect width="{WIDTH}" height="{height:.0f}" fill="#FFFFFF"/>'
        f"{body}</svg>"
    )


def baseline(y: float, x0: float = MARGIN, x1: float = WIDTH - MARGIN) -> str:
    return line(x0, y, x1, y, color=AXIS, width=1)


def spoken_description(meta) -> str:
    """The `<desc>` a screen reader hears: title, unit, Lecture, Source, one full stop each.

    Joining already-punctuated sentences with `. ` used to print `… en moyenne.. Source :`, which
    reads as a typo in every downloaded SVG.
    """
    bits = [meta.title]
    if meta.unit:
        bits.append(meta.unit)
    if meta.lecture:
        bits.append(f"Lecture : {meta.lecture}")
    bits.append(f"Source : {meta.source}")
    return ". ".join(bit.rstrip(".") for bit in bits) + "."
