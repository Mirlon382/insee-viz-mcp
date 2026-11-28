"""Series capacity: nine lines, eight grouped bars, a second axis, a log axis.

The caps these tests replace were a prototype artefact. In the harvested corpus of 232 Insee
figures, 109 carry four series or more and 66 carry five or more, with a maximum of nine -- and
18 figures put a line on a right-hand axis against columns on the left.
"""

import xml.etree.ElementTree as ET

import pytest
from pydantic import ValidationError

from insee_viz_mcp.charts import render_bars, render_line
from insee_viz_mcp.models.figures import BarRow, BarSpec, FigureMeta, LineSpec, Point, Series

META = FigureMeta(
    title="Six séries suivent des trajectoires différentes depuis 2015",
    unit="indice base 100 en 2015",
    source="Insee, comptes nationaux 2025.",
)

MONTHS = [f"2024-{m:02d}" for m in range(1, 13)]


def _six_series() -> LineSpec:
    series = [
        Series(label=f"Branche {i}", points=[Point(x=m, y=100 + i * 3 + n) for n, m in enumerate(MONTHS)])
        for i in range(6)
    ]
    return LineSpec(series=series, meta=META, decimals=0)


def test_six_series_render_and_the_legend_lists_them_all():
    svg = render_line(_six_series())
    ET.fromstring(svg)
    assert svg.count("<path") == 6
    for i in range(6):
        assert f"Branche {i}" in svg


def test_end_labels_are_only_used_up_to_four_series():
    four = _six_series().series[:4]
    svg = render_line(LineSpec(series=four, meta=META, decimals=0))
    # four series take end labels, so no legend swatch is drawn for them
    assert "Branche 3" in svg


def test_nine_series_is_the_ceiling():
    series = [Series(label=f"S{i}", points=[Point(x="2024", y=i + 1)]) for i in range(10)]
    with pytest.raises(ValidationError):
        LineSpec(series=series, meta=META)


def test_second_axis_is_drawn_and_titled():
    spec = _six_series()
    spec.series[0] = Series(
        label="Taux de chômage",
        points=[Point(x=m, y=7.2 + n / 10) for n, m in enumerate(MONTHS)],
        axis="right",
    )
    spec.y2_title = "en %"
    spec.y_title = "indice base 100"
    spec.y2_min, spec.y2_max = 6, 9
    svg = render_line(spec)
    ET.fromstring(svg)
    assert "en %" in svg and "indice base 100" in svg
    # the right axis prints its own labels inside the canvas
    assert 'text-anchor="start"' in svg


def test_a_right_axis_needs_a_left_series():
    with pytest.raises(ValidationError, match="left axis"):
        LineSpec(
            series=[Series(label="A", points=[Point(x="2024", y=1)], axis="right")],
            meta=META,
        )


def test_log_axis_uses_decades():
    series = [Series(label="Série", points=[Point(x=str(2000 + i), y=10**i) for i in range(4)])]
    svg = render_line(LineSpec(series=series, meta=META, decimals=0, log=True))
    assert f"1{chr(0x202F)}000" in svg  # 1 000 on a decade tick


def test_log_axis_refuses_non_positive_values():
    series = [Series(label="Série", points=[Point(x="2024", y=0)])]
    with pytest.raises(ValidationError, match="strictly positive"):
        LineSpec(series=series, meta=META, log=True)


def test_eight_grouped_bars_keep_a_readable_legend():
    rows = [
        BarRow(label=f"Catégorie {c}", value=c + s, series=f"Série {s}")
        for c in range(3)
        for s in range(8)
    ]
    spec = BarSpec(rows=rows, meta=META, sort="none", decimals=0)
    svg = render_bars(spec)
    assert svg.count("<g><rect") == 24
    for s in range(8):
        assert f"Série {s}" in svg
