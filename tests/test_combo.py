"""Combo figures: the Insee contributions chart, and stacked areas."""

import xml.etree.ElementTree as ET

import pytest
from pydantic import ValidationError

from insee_viz_mcp.charts import render_combo
from insee_viz_mcp.models.figures import ComboRow, ComboSeries, ComboSpec, FigureMeta

META = FigureMeta(
    title="La consommation porte la croissance de 2021 à 2025",
    unit="en %",
    lecture="En 2025, la consommation contribue pour 0,9 point à la croissance du PIB.",
    champ="France.",
    source="Insee, comptes nationaux 2025.",
)

YEARS = ["2021", "2022", "2023", "2024", "2025"]


def _rows() -> list[ComboRow]:
    components = {
        "Consommation": [1.6, 1.2, 0.9, 0.7, 0.9],
        "Investissement": [1.1, 0.9, 0.4, 0.3, 0.4],
        "Commerce extérieur": [-0.4, -0.2, 0.3, 0.1, -0.2],
    }
    rows = [
        ComboRow(label=y, value=v, series=name)
        for name, values in components.items()
        for y, v in zip(YEARS, values, strict=False)
    ]
    rows += [ComboRow(label=y, value=v, series="PIB") for y, v in zip(YEARS, [2.0, 1.5, 1.1, 0.9, 1.1], strict=False)]
    return rows


def _series() -> list[ComboSeries]:
    return [
        ComboSeries(name="Consommation", mark="column"),
        ComboSeries(name="Investissement", mark="column"),
        ComboSeries(name="Commerce extérieur", mark="column"),
        ComboSeries(name="PIB", mark="line", axis="right"),
    ]


def _spec(**overrides) -> ComboSpec:
    kwargs = dict(rows=_rows(), series=_series(), meta=META, decimals=1, y_title="points", y2_title="en %")
    kwargs.update(overrides)
    return ComboSpec(**kwargs)


def test_combo_draws_columns_and_a_line():
    svg = render_combo(_spec())
    ET.fromstring(svg)
    assert svg.count("<g><rect") == 15  # 3 components × 5 years
    assert "<path" in svg  # the line
    assert "points" in svg and "en %" in svg


def test_stacked_combo_accumulates():
    svg = render_combo(_spec(stacking="normal"))
    ET.fromstring(svg)
    assert svg.count("<g><rect") == 15


def test_stack_uses_the_absolute_total_for_percent():
    spec = _spec(stacking="percent", y_min=None, y_max=None)
    svg = render_combo(spec)
    ET.fromstring(svg)
    # 100 % of the column stack is reached, so the left axis has to carry 100
    assert "100" in svg


def test_area_mark_renders_a_filled_path():
    series = [
        ComboSeries(name="Consommation", mark="area"),
        ComboSeries(name="Investissement", mark="area"),
    ]
    rows = [
        ComboRow(label="2020", value=40, series="Consommation"),
        ComboRow(label="2021", value=45, series="Consommation"),
        ComboRow(label="2020", value=60, series="Investissement"),
        ComboRow(label="2021", value=55, series="Investissement"),
    ]
    svg = render_combo(ComboSpec(rows=rows, series=series, meta=META, stacking="percent"))
    assert 'fill-opacity="0.92"' in svg


def test_unknown_series_in_rows_is_refused():
    rows = [*_rows(), ComboRow(label="2025", value=1.0, series="Inflation")]
    with pytest.raises(ValidationError, match="not in `series`"):
        ComboSpec(rows=rows, series=_series(), meta=META)


def test_a_right_axis_needs_a_left_series():
    series = [ComboSeries(name="A", mark="column", axis="right"), ComboSeries(name="B", mark="line", axis="right")]
    rows = [
        ComboRow(label="2024", value=1, series="A"),
        ComboRow(label="2024", value=2, series="B"),
        ComboRow(label="2025", value=1.5, series="A"),
        ComboRow(label="2025", value=2.5, series="B"),
    ]
    with pytest.raises(ValidationError, match="left axis"):
        ComboSpec(rows=rows, series=series, meta=META)
