"""Insee visual conventions: type, palette, spacing, number formatting.

Everything a figure needs in order to look like it belongs in an Insee publication lives here,
so chart builders never hard-code style.

The default palette is the one Insee's own web figures use, and it is not sampled from a
screenshot: every figure on insee.fr is a Highcharts spec served as XML at
`https://www.insee.fr/fr/graphique/xml/<article>/figure<N>`, and its `hc_colors` parameter carries
the exact categorical colours. A harvest of 232 published figures gives, by frequency:

    #174695 (blue) · #FB5A5A (red) · #268DFF (light blue) · #BF8101 (ochre) · #949494 (grey)
    #26A44B (green)

The older print ramp (`#194E9B`, `#57A9FC`, sampled from the PDFs) is kept as the `print` theme,
so a figure taken from a paper publication can still be reproduced in its own colours.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field

# --- Typography -------------------------------------------------------------
# Insee uses its own "Marianne" typeface, which is not redistributable with this repository: the
# stack falls back to whatever the rendering host has, and layout is measured with a conservative
# per-character width rather than assuming Marianne's metrics.
FONT = "Marianne, Inter, 'Noto Sans', 'DejaVu Sans', sans-serif"

INK = "#202021"  # titles, tick labels
MUTED = "#5D5D5E"  # notes, axis unit
GRID = "#E4E4E4"  # horizontal gridlines
AXIS = "#B9B9B9"  # baseline only
NO_DATA = "#CFCFCF"  # "non disponible" on maps
WHITE = "#FFFFFF"

# --- Geometry ---------------------------------------------------------------
WIDTH = 920  # every figure is 920 px wide (Insee web figures are ~700 px in a column)
MARGIN = 40

NBSP_NARROW = "\u202f"  # French thousands separator


@dataclass(frozen=True)
class Theme:
    """One complete set of figure colours.

    `series` is ordered by use: the n-th series takes the n-th colour, and a figure never invents
    a hue outside this list. `ramps` are the sequential classed ramps for maps, light to dark.
    """

    name: str
    series: list[str]
    bar_main: str
    bar_soft: str
    ramps: dict[str, list[str]] = field(default_factory=dict)


WEB = Theme(
    name="web",
    # Frequency-ordered from the harvest; the tail covers the figures that carry 7 to 9 series.
    series=[
        "#174695",  # blue -- the house default
        "#FB5A5A",  # red
        "#268DFF",  # light blue
        "#BF8101",  # ochre
        "#949494",  # grey -- also the neutral "Ensemble" series
        "#26A44B",  # green
        "#86C6FF",  # pale blue
        "#9E0C16",  # dark red
        "#042F80",  # navy
    ],
    bar_main="#174695",
    bar_soft="#86C6FF",
    ramps={
        # Red and blue ramps are observed verbatim in `hc_colors` for classed maps.
        "red": ["#FFB9BB", "#FB5A5A", "#E91422", "#9E0C16", "#520408"],
        "blue": ["#B5E1FF", "#86C6FF", "#248BFF", "#145CBF", "#042F80"],
        "green": ["#C8EBD2", "#8FD5A5", "#26A44B", "#1C7A38", "#0E4A21"],
        "ochre": ["#FFF0C2", "#FFE07A", "#FFC300", "#BF8101", "#7A5200"],
    },
)

PRINT = Theme(
    name="print",
    series=["#194E9B", "#57A9FC", "#E0494E", "#245199", "#9AD1FE", "#7A5195"],
    bar_main="#194E9B",
    bar_soft="#9AD1FE",
    ramps={
        "blue": ["#D9EDFE", "#9AD1FE", "#57A9FC", "#278DFE", "#245199"],
        "red": ["#F7D9DA", "#EFB0B3", "#E0494E", "#B03038", "#7A1C24"],
        "green": ["#D7EFDF", "#A3DCB5", "#4CA16A", "#2F7A4A", "#1B4C2E"],
        "ochre": ["#FBEBC4", "#F3D383", "#D9A227", "#A87411", "#6B4A08"],
    },
)

THEMES = {"web": WEB, "print": PRINT}
DEFAULT_THEME = WEB

# Backwards-compatible aliases: these were module-level constants before the Theme existed.
SERIES = WEB.series
BAR_MAIN = WEB.bar_main
BAR_SOFT = WEB.bar_soft
BLUE_CLASSES = WEB.ramps["blue"]


def theme(name: str = "web") -> Theme:
    """Look a theme up by name; an unknown name is a programming error, not a caller's."""
    try:
        return THEMES[name]
    except KeyError:
        raise ValueError(f"unknown theme {name!r}: known themes are {', '.join(THEMES)}") from None


def series_colors(count: int, th: Theme = DEFAULT_THEME) -> list[str]:
    """Colours for `count` series, cycling the theme's ordered list."""
    return [th.series[i % len(th.series)] for i in range(count)]


def ramp(n_classes: int, hue: str = "blue", th: Theme = DEFAULT_THEME) -> list[str]:
    """A sequential ramp sampled down to `n_classes` steps, light to dark.

    Insee publishes 4-class maps more often than 5 and 6 is its observed maximum, so the ramp is
    resampled rather than truncated: cutting a 5-step ramp to 4 would drop its dark end and make
    the map read as a lighter variable than it is.
    """
    steps = th.ramps.get(hue)
    if not steps:
        raise ValueError(f"unknown ramp {hue!r}: known ramps are {', '.join(th.ramps)}")
    if n_classes < 2:
        raise ValueError("a classed map needs at least 2 classes")
    if n_classes == len(steps):
        return list(steps)
    if n_classes > len(steps):
        # Extend past the base ramp by darkening a copy of its last step, never by inventing a hue.
        out = list(steps)
        while len(out) < n_classes:
            out.insert(len(out) - 1, mix(out[-1], "#000000", 0.35))
        return out[:n_classes]
    idx = [round(i * (len(steps) - 1) / (n_classes - 1)) for i in range(n_classes)]
    return [steps[i] for i in idx]


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


def mix(a: str, b: str, t: float) -> str:
    """Linear blend between two hex colours; `t`=0 returns `a`, `t`=1 returns `b`."""
    ra, rb = _hex_to_rgb(a), _hex_to_rgb(b)
    return "#" + "".join(f"{round(ra[i] + (rb[i] - ra[i]) * t):02X}" for i in range(3))


def text_width(value: object, size: float = 12) -> float:
    """Conservative width of a string at `size` px, in px.

    This backs the legend wrap and every "does this label fit" decision. It is measured rather
    than guessed: 10 % too wide is a harmless gap, 10 % too narrow is overlapping text. Narrow
    characters (i, l, punctuation) count for less than the average, digits and capitals for more.
    """
    units = 0.0
    for ch in str(value):
        if ch in "ilj.,;:!|'’` ":
            units += 0.34
        elif ch.isupper():
            units += 0.66
        elif ch.isdigit():
            units += 0.58
        else:
            units += 0.53
    return units * size


def esc(value: object) -> str:
    """Escape text for SVG/XML."""
    s = str(value)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def fr_num(value: float, decimals: int = 0) -> str:
    """Format a number the French way: 1 813 800 / 45,8 (narrow nbsp + comma)."""
    if value is None:
        return ""
    sign = "-" if value < 0 else ""
    body = f"{abs(float(value)):,.{max(decimals, 0)}f}"
    body = body.replace(",", NBSP_NARROW).replace(".", ",")
    return sign + body


def axis_num(value: float, decimals: int = 0) -> str:
    """Axis label without noisy trailing zeros (40,0 -> 40)."""
    body = fr_num(value, decimals)
    if "," in body:
        body = body.rstrip("0").rstrip(",")
    return body


def pct(value: float, decimals: int = 1) -> str:
    return f"{fr_num(value, decimals)}{NBSP_NARROW}%"


def fmt_value(value: float, decimals: int = 0, unit: str | None = None) -> str:
    """Value label: number plus a compact unit when it fits on a bar end."""
    text = fr_num(value, decimals)
    if unit:
        text = f"{text}{NBSP_NARROW}{unit}"
    return text


def nice_ticks(lo: float, hi: float, target: int = 5) -> list[float]:
    """Round tick positions covering [lo, hi] exactly (last tick >= hi)."""
    if hi <= lo:
        hi = lo + 1
    span = hi - lo
    raw = span / max(target - 1, 1)
    exponent = math.floor(math.log10(raw)) if raw > 0 else 0
    step = 10**exponent
    for multiplier in (1, 2, 2.5, 5, 10):
        candidate = multiplier * 10**exponent
        if span / candidate <= target:
            step = candidate
            break
    start = math.floor(lo / step) * step
    end = math.ceil(hi / step) * step
    count = int(round((end - start) / step))
    return [round(start + i * step, 10) for i in range(count + 1)]


def wrap(text: str, width: int = 108) -> list[str]:
    """Greedy word wrap for notes and labels; keeps long words intact."""
    words = str(text).split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def wrap_px(value: str, max_px: float, size: float = 12) -> list[str]:
    """Word wrap against measured pixels rather than a character count."""
    words = str(value).split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if text_width(candidate, size) <= max_px or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def slugify(text: str, max_len: int = 60) -> str:
    """Filesystem-safe slug, accents removed."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-").lower()
    return (slug[:max_len].rstrip("-")) or "figure"
