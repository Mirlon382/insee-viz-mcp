"""Scatter: the form the router used to refuse for two numeric columns."""

import xml.etree.ElementTree as ET

import pytest
from pydantic import ValidationError

from insee_viz_mcp.charts import render_scatter
from insee_viz_mcp.models.figures import FigureMeta, ScatterRow, ScatterSpec
from insee_viz_mcp.models.routing import ColumnProfile
from insee_viz_mcp.tools.guidance.tools import recommend_chart

META = FigureMeta(
    title="Le taux de chômage augmente avec la part de peu diplômés",
    unit="en %",
    lecture="En 2024, les communes où 30 % des habitants sont peu diplômés ont un chômage de 14 %.",
    champ="France hors Mayotte, zones d'emploi.",
    source="Insee, recensement de la population 2022.",
)


def _rows(n: int = 12) -> list[ScatterRow]:
    return [ScatterRow(x=5 + i * 2, y=6 + i * 1.6, label=f"Zone {i}") for i in range(n)]


def _spec(**overrides) -> ScatterSpec:
    kwargs = dict(rows=_rows(), meta=META, x_title="(en %)", y_title="en %")
    kwargs.update(overrides)
    return ScatterSpec(**kwargs)


def test_scatter_draws_one_dot_per_point():
    svg = render_scatter(_spec())
    ET.fromstring(svg)
    assert svg.count("<circle") == 12
    assert "Zone 0" in svg


def test_axes_are_titled_at_their_ends():
    svg = render_scatter(_spec())
    assert "(en %)" in svg
    # the y title is printed above the plot, the x title at the right end of the axis
    assert 'text-anchor="end"' in svg


def test_fit_line_is_dashed_and_labelled():
    svg = render_scatter(_spec(fit=True, fit_label="Droite de régression"))
    assert "stroke-dasharray" in svg
    assert "Droite de régression" in svg


def test_fit_is_refused_when_x_has_no_variance():
    from insee_viz_mcp.charts.scatter import _fit

    assert _fit([(1.0, 2.0), (1.0, 3.0)]) is None


def test_groups_get_a_legend():
    rows = [ScatterRow(x=i, y=i * 2, group=("A" if i % 2 else "B")) for i in range(8)]
    svg = render_scatter(_spec(rows=rows))
    assert "A" in svg and "B" in svg


def test_too_few_points_is_not_a_spec_error():
    with pytest.raises(ValidationError):
        ScatterSpec(rows=[ScatterRow(x=1, y=1)], meta=META)


def test_router_sends_two_numerics_to_the_scatter():
    columns = [
        ColumnProfile(name="taux_chomage", kind="numeric"),
        ColumnProfile(name="part_diplomes", kind="numeric"),
    ]
    advice = recommend_chart(columns=columns, row_count=40, goal="relation entre les deux")
    assert "render_scatter" in advice
    assert "nuage" in advice
    assert "Hors périmètre" not in advice
