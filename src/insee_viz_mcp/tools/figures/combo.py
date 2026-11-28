"""`render_combo`: columns with a line (or a scatter, or an area) on a category axis.

Insee's contributions figure is the canonical case: four columns for the components of growth and
one line for the growth rate itself, read on a second axis. Eighteen figures in the corpus have
that shape, nine more put a scatter overlay on it, and three are stacked areas.
"""

from typing import Literal

from fastmcp.dependencies import Depends
from fastmcp.tools import ToolResult
from pydantic import ValidationError

from ...charts.combo import render_combo as draw_combo
from ...models.figures import ComboRow, ComboSeries, ComboSpec, FigureMeta
from ...models.results import DataTable, EditorialNotes, FigureView
from ...style import fr_num
from ...utils.apps import app_extension_declared
from ...utils.publish import Publisher, get_publisher
from .common import editorial_warnings, figure_result, rejected_contract


async def render_combo(
    rows: list[ComboRow],
    series: list[ComboSeries],
    meta: FigureMeta,
    stacking: Literal["none", "normal", "percent"] = "none",
    y_zero: bool = True,
    y_min: float | None = None,
    y_max: float | None = None,
    y2_min: float | None = None,
    y2_max: float | None = None,
    decimals: int = 1,
    y2_decimals: int | None = None,
    value_suffix: str | None = None,
    y_title: str | None = None,
    y2_title: str | None = None,
    publisher: Publisher = Depends(get_publisher),
    inline_app: bool = Depends(app_extension_declared),
) -> ToolResult:
    """Render an Insee-style combo figure: columns plus a line on a second axis.

    Use when one category axis carries components and a total expressed in another unit --
    the standard Insee contributions figure (columns = contributions in points, line = the
    growth rate in %). Each series declares how it is drawn (`mark`) and which axis it reads
    (`axis`).

    Args:
        rows: One row per (category, series) pair.
        series: One entry per series: `name`, `mark` ('column', 'line', 'area', 'scatter') and `axis` ('left' or 'right').
        meta: Editorial metadata; title, source and unit are required for publication.
        stacking: 'normal' or 'percent' stacks the column/area series; 'none' groups them.
        y_zero: Force the left axis to start at zero (default, as columns start at zero).
        y_min/y_max/y2_min/y2_max: Imposed axis bounds.
        decimals/y2_decimals: Decimals of each axis.
        value_suffix: Suffix in tooltips, e.g. ' points'.
        y_title/y2_title: Units printed at the top of each axis.
    """
    try:
        spec = ComboSpec(
            rows=rows,
            series=series,
            meta=meta,
            stacking=stacking,
            y_zero=y_zero,
            y_min=y_min,
            y_max=y_max,
            y2_min=y2_min,
            y2_max=y2_max,
            decimals=decimals,
            y2_decimals=y2_decimals,
            value_suffix=value_suffix,
            y_title=y_title,
            y2_title=y2_title,
        )
    except ValidationError as exc:
        raise rejected_contract(exc) from exc

    svg = draw_combo(spec)
    warnings = editorial_warnings(meta)
    if not any(s.axis == "right" for s in spec.series) and len({s.mark for s in spec.series}) > 1:
        warnings.append(
            "a second mark is drawn on the same axis: set `axis='right'` on the line series when its unit "
            "differs from the columns', otherwise one of the two readings is wrong."
        )
    published = await publisher.publish(svg, meta)

    labels = list(dict.fromkeys(r.label for r in spec.rows))
    summary = f"Combo ready — {len(labels)} categories, {len(spec.series)} series, {len(spec.rows)} values."
    view = FigureView(
        kind="combo",
        svg=svg if inline_app else "",
        has_inline_svg=inline_app,
        slug=published.slug,
        title=meta.title,
        subtitle=meta.unit,
        declaration=f"Figure {meta.number} – {meta.title}" if meta.number else meta.title,
        notes=EditorialNotes(lecture=meta.lecture, champ=meta.champ, source=meta.source, note=meta.note),
        table=DataTable(
            columns=["Catégorie", *[s.name for s in spec.series]],
            rows=[
                [
                    label,
                    *[
                        next(
                            (
                                fr_num(r.value, spec.decimals)
                                for r in spec.rows
                                if r.label == label and r.series == s.name
                            ),
                            "",
                        )
                        for s in spec.series
                    ],
                ]
                for label in labels
            ],
        ),
        files=published.files,
        warnings=warnings,
    )
    return figure_result(view, summary)
