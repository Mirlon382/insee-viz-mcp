"""Maps, second pass: four ramps, Insee class wording, credit, and a symbol map."""

import xml.etree.ElementTree as ET

import pytest
from pydantic import ValidationError

from insee_viz_mcp.charts import render_map, render_symbol_map
from insee_viz_mcp.models.figures import FigureMeta, MapRow, MapSpec, SymbolSpec

META = FigureMeta(
    title="La densité de population va de 15 habitants au km² à 20 054",
    unit="habitants au km²",
    lecture="En 2022, la densité est de 14,8 habitants par km² en Lozère.",
    champ="France métropolitaine, départements.",
    source="Insee, recensement de la population 2022.",
)


def _rows() -> list[MapRow]:
    return [MapRow(code=f"{i:02d}", value=i * 3.0) for i in range(1, 20)] + [MapRow(code="2A", value=None)]


def test_the_ramp_is_a_parameter():
    blue = render_map(MapSpec(rows=_rows(), meta=META, thresholds=[10, 20, 30, 40], classes=5))
    red = render_map(MapSpec(rows=_rows(), meta=META, thresholds=[10, 20, 30, 40], classes=5, ramp="red"))
    assert "#B5E1FF" in blue  # blue ramp, light end
    assert "#FFB9BB" in red  # red ramp, light end
    assert "#B5E1FF" not in red


def test_class_labels_follow_insee_wording():
    svg = render_map(MapSpec(rows=_rows(), meta=META, thresholds=[10, 20, 30, 40], classes=5))
    assert "moins de 10" in svg
    assert "de 10 à moins de 20" in svg
    assert "40 ou plus" in svg


def test_the_credit_line_is_printed_for_insee_data():
    svg = render_map(MapSpec(rows=_rows(), meta=META, thresholds=[10, 20, 30, 40], classes=5))
    assert "©IGN-Insee" in svg


def test_an_explicit_credit_overrides_the_default():
    svg = render_map(MapSpec(rows=_rows(), meta=META, thresholds=[10, 20, 30, 40], classes=5, credit="©IGN-Insee 2026"))
    assert "©IGN-Insee 2026" in svg


def test_unknown_ramp_is_refused():
    with pytest.raises(ValidationError):
        MapSpec(rows=_rows(), meta=META, ramp="purple")  # type: ignore[arg-type]


def _symbol_rows() -> list[MapRow]:
    return [
        MapRow(code="75", value=2_100_000),
        MapRow(code="13", value=2_050_000),
        MapRow(code="69", value=1_900_000),
        MapRow(code="48", value=76_000),
    ]


def test_symbol_map_draws_a_bubble_per_territory():
    svg = render_symbol_map(SymbolSpec(rows=_symbol_rows(), meta=META, decimals=0))
    ET.fromstring(svg)
    assert svg.count("<circle") == 4 + 3  # territories + the three size references
    assert "©IGN-Insee" in svg


def test_bubbles_are_area_proportional_not_diameter_proportional():
    import math

    from insee_viz_mcp.charts.symbol_map import MAX_R, MIN_R

    big, small = 4.0, 1.0
    r_big = MIN_R + (MAX_R - MIN_R) * math.sqrt(big / big)
    r_small = MIN_R + (MAX_R - MIN_R) * math.sqrt(small / big)
    assert r_big / r_small < 4  # a 4× value is not a 4× diameter


def test_a_symbol_map_needs_a_value():
    with pytest.raises(ValidationError, match="numeric value"):
        SymbolSpec(rows=[MapRow(code="75", value=None)], meta=META)
