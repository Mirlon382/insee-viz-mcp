"""The style core: the palette Insee's own web figures use, and the components built on it.

These assert the values the harvest gave, not a screenshot: every colour below appears verbatim in
an `hc_colors` parameter of a published Insee figure. A future "the blue looks off" complaint
should fail here before it changes a figure.
"""

import xml.etree.ElementTree as ET

import pytest

from insee_viz_mcp.charts import render_bars
from insee_viz_mcp.models.figures import BarRow, BarSpec, FigureMeta
from insee_viz_mcp.style import (
    PRINT,
    WEB,
    ramp,
    series_colors,
    text_width,
    theme,
)
from insee_viz_mcp.svgkit import document, legend, notes

META = FigureMeta(
    title="L'accès aux services varie de 2,3 à 8,1 minutes selon le type de commune",
    unit="en minutes",
    lecture="En 2025, les habitants des communes rurales mettent 8,1 minutes.",
    champ="France hors Mayotte, communes.",
    source="Insee, BPE 2025.",
)


def test_web_palette_is_the_measured_one():
    assert WEB.series[:6] == ["#174695", "#FB5A5A", "#268DFF", "#BF8101", "#949494", "#26A44B"]
    assert WEB.bar_main == "#174695"
    assert WEB.bar_soft == "#86C6FF"


def test_print_theme_keeps_the_older_ramp():
    assert PRINT.bar_main == "#194E9B"
    assert theme("print") is PRINT
    assert theme("web") is WEB


def test_unknown_theme_and_ramp_are_errors():
    with pytest.raises(ValueError, match="unknown theme"):
        theme("web2")
    with pytest.raises(ValueError, match="unknown ramp"):
        ramp(4, "purple")


def test_ramp_is_resampled_not_truncated():
    five = ramp(5, "blue")
    four = ramp(4, "blue")
    assert len(four) == 4
    assert len(set(four)) == 4
    # both ends survive: a 4-class map must still reach the darkest step
    assert four[0] == five[0]
    assert four[-1] == five[-1]
    assert ramp(2, "red") == [WEB.ramps["red"][0], WEB.ramps["red"][-1]]


def test_ramp_can_exceed_the_base_steps():
    six = ramp(6, "red")
    assert len(six) == 6 and len(set(six)) == 6


def test_series_colors_cycle_beyond_the_palette():
    colors = series_colors(11)
    assert colors[:3] == ["#174695", "#FB5A5A", "#268DFF"]
    assert colors[9] == colors[0]


def test_text_width_is_measured_not_counted():
    assert text_width("MMMM", 12) > text_width("iiii", 12)
    assert text_width("2024", 12) > text_width("1 2", 12) * 0.9


def test_legend_wraps_instead_of_overflowing():
    items = [(f"Série {i} au libellé long", "#174695") for i in range(9)]
    block = legend(items, 40, 30, 840)
    assert block.height >= 40  # at least two rows
    svg = "".join(block.parts)
    for i in range(9):
        assert f"Série {i} au libellé long" in svg


def test_legend_stays_inside_the_canvas():
    from insee_viz_mcp.svgkit import text

    assert text(0, 0, "x")  # the primitive is imported for the width assertion below
    items = [("Une étiquette assez longue pour mesurer", "#174695") for _ in range(4)]
    block = legend(items, 40, 30, 840)
    # every x coordinate is text-anchor start at a position measured from the left margin
    xs = [float(chunk.split('x="')[1].split('"')[0]) for chunk in block.parts if "<text" in chunk]
    assert xs and max(xs) < 880


def test_document_carries_a_description():
    svg = document("<rect/>", 100, "Un titre", desc="Lecture : 8,1 minutes.")
    root = ET.fromstring(svg)
    assert root.find("{http://www.w3.org/2000/svg}desc") is not None
    assert "8,1 minutes" in svg


def _grouped_spec() -> BarSpec:
    rows = []
    for label in ("Grands centres", "Bourgs ruraux", "Rural dispersé"):
        for name, value in (("2024", 2.3), ("2025", 2.6)):
            rows.append(BarRow(label=label, value=value, series=name))
    return BarSpec(rows=rows, meta=META, decimals=1, sort="none")


def test_bars_use_the_theme_series_colours():
    svg = render_bars(_grouped_spec())
    assert "#174695" in svg and "#FB5A5A" in svg
    # the legend is real text, not a truncation
    assert "2024" in svg and "2025" in svg


def test_bars_render_with_the_print_theme():
    svg = render_bars(_grouped_spec(), th=PRINT)
    assert "#194E9B" in svg and "#57A9FC" in svg
    assert "#174695" not in svg


def test_notes_never_overflow_the_canvas():
    """A 150-character Lecture at 11 px used to be clipped mid-word at the right edge."""
    import re

    from insee_viz_mcp.style import WIDTH

    parts, _ = notes(META, 400)
    for chunk in re.findall(r'<text x="([\d.]+)"[^>]*font-size="11"[^>]*>([^<]*)</text>', parts):
        x, content = float(chunk[0]), chunk[1]
        assert x + text_width(content, 11) <= WIDTH - 20, f"overflowing note line: {content!r}"
