"""`render_symbol_map`: a bubble per territory, its area proportional to the value.

The choropleth answers "where is it intense?". A symbol map answers "where is it big?" -- the form
Insee uses for volumes (jobs, inhabitants, euros), because a choropleth of a raw count only redraws
the map of where people live.
"""

from typing import Literal

from fastmcp.dependencies import Depends
from fastmcp.tools import ToolResult
from pydantic import ValidationError

from ...charts.symbol_map import render_symbol_map as draw_symbols
from ...models.figures import FigureMeta, MapRow, SymbolSpec
from ...models.results import DataTable, EditorialNotes, FigureView
from ...style import fr_num
from ...utils.apps import app_extension_declared
from ...utils.publish import Publisher, get_publisher
from .common import editorial_warnings, figure_result, refused_figure, rejected_contract


async def render_symbol_map(
    rows: list[MapRow],
    meta: FigureMeta,
    level: Literal["departement", "region"] = "departement",
    hue: Literal["blue", "red", "green", "ochre"] = "blue",
    decimals: int = 0,
    value_suffix: str | None = None,
    credit: str | None = None,
    publisher: Publisher = Depends(get_publisher),
    inline_app: bool = Depends(app_extension_declared),
) -> ToolResult:
    """Render a proportional-symbol map of France, Insee style.

    Use for a volume per territory (jobs, inhabitants, euros). For a rate, a density or a
    share, use `render_map`: a bubble of a rate reads as if the territory were big.

    Args:
        rows: One row per territory; `code` is the official code ('75', '2A', '971').
        meta: Editorial metadata; title, source and unit are required for publication.
        level: Geographic level of the codes.
        hue: Colour of the bubbles.
        decimals: Decimals in the size legend and tooltips.
        value_suffix: Suffix appended to values, e.g. ' emplois'.
        credit: Credit line; defaults to '©IGN-Insee' when the source names Insee.
    """
    try:
        spec = SymbolSpec(
            rows=rows,
            meta=meta,
            level=level,
            hue=hue,
            decimals=decimals,
            value_suffix=value_suffix,
            credit=credit,
        )
    except ValidationError as exc:
        raise rejected_contract(exc) from exc

    try:
        svg = draw_symbols(spec)
    except ValueError as exc:
        raise refused_figure(exc) from exc

    warnings = editorial_warnings(meta)
    values = [row.value for row in spec.rows if row.value is not None]
    summary = (
        f"Symbol map ready — {len(spec.rows)} territories, {len(values)} bubbles, "
        f"values from {fr_num(min(values), spec.decimals)} to {fr_num(max(values), spec.decimals)}."
    )
    table = DataTable(
        columns=["Code", "Territoire", f"Valeur{f' ({meta.unit})' if meta.unit else ''}"],
        rows=[
            [row.code, row.name or "", "" if row.value is None else fr_num(row.value, spec.decimals)]
            for row in spec.rows
        ],
    )
    published = await publisher.publish(svg, meta, table=table)
    view = FigureView(
        kind="symbol_map",
        svg=svg if inline_app else "",
        has_inline_svg=inline_app,
        slug=published.slug,
        title=meta.title,
        subtitle=meta.unit,
        declaration=f"Figure {meta.number} – {meta.title}" if meta.number else meta.title,
        notes=EditorialNotes(lecture=meta.lecture, champ=meta.champ, source=meta.source, note=meta.note),
        table=table,
        files=published.files,
        urls=published.urls,
        page_url=published.page_url,
        warnings=warnings,
    )
    return figure_result(view, summary, include_image=not inline_app)
