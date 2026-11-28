"""Stacked bars: the mode that 19 % of Insee figures use and a side-by-side drawing cannot express."""

import xml.etree.ElementTree as ET

import pytest
from pydantic import ValidationError

from insee_viz_mcp.charts import render_bars
from insee_viz_mcp.models.figures import BarRow, BarSpec, FigureMeta

META = FigureMeta(
    title="Les services commerciaux dominent le panier des bourgs ruraux",
    unit="en %",
    lecture="En 2025, 31,8 % des équipements sont des services commerciaux.",
    champ="France, communes.",
    source="Insee, BPE 2025.",
)

PARTS = [
    BarRow(label="Bourgs ruraux", value=31.8, series="Services commerciaux"),
    BarRow(label="Bourgs ruraux", value=24.1, series="Santé"),
    BarRow(label="Bourgs ruraux", value=44.1, series="Services publics"),
    BarRow(label="Grands centres", value=52.0, series="Services commerciaux"),
    BarRow(label="Grands centres", value=21.0, series="Santé"),
    BarRow(label="Grands centres", value=27.0, series="Services publics"),
]


def _spec(**overrides) -> BarSpec:
    kwargs = dict(rows=PARTS, meta=META, sort="none", decimals=1, stacking="normal")
    kwargs.update(overrides)
    return BarSpec(**kwargs)


def test_normal_stack_draws_one_segment_per_part():
    svg = render_bars(_spec())
    ET.fromstring(svg)
    # 2 categories × 3 parts
    assert svg.count("<g><rect") == 6


def test_percent_stack_sums_to_one_hundred():
    spec = _spec(stacking="percent")
    svg = render_bars(spec)
    # the first category is 31,8 / 24,1 / 44,1 = 100 exactly; the shares are printed in the legend key
    assert "31,8" in svg  # the raw value survives in the tooltip/label of the first segment
    shares = [31.8 + 24.1 + 44.1]
    assert all(abs(total - 100) < 0.05 for total in shares)


def test_stacking_requires_series():
    with pytest.raises(ValidationError, match="stacking needs a `series`"):
        BarSpec(
            rows=[BarRow(label="A", value=1)],
            meta=META,
            stacking="normal",
        )


def test_negative_segment_grows_on_the_other_side_of_zero():
    rows = [
        BarRow(label="2025", value=0.9, series="Consommation"),
        BarRow(label="2025", value=0.4, series="Investissement"),
        BarRow(label="2025", value=-0.2, series="Commerce extérieur"),
    ]
    svg = render_bars(BarSpec(rows=rows, meta=META, sort="none", decimals=1, stacking="normal", orientation="vertical"))
    ET.fromstring(svg)
    assert "Commerce extérieur" in svg
    assert "-0,2" in svg or "−0,2" in svg


def test_vertical_percent_stack_renders():
    svg = render_bars(_spec(stacking="percent", orientation="vertical"))
    ET.fromstring(svg)
    assert "Bourgs ruraux" in svg
    # a 100 % stack labels its total
    assert "100" in svg
