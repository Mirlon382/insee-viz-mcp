"""`render_scatter`: two numeric variables, one dot per observation.

The router used to answer « hors périmètre » for a dataset with two numeric columns and send the
caller back to a table. Insee publishes seven nuages in 232 figures and uses a scatter as an overlay
in eleven more, so the refusal was a gap in this server, not a rule of the house style.
"""

from fastmcp.dependencies import Depends
from fastmcp.tools import ToolResult
from pydantic import ValidationError

from ...charts.scatter import render_scatter as draw_scatter
from ...models.figures import FigureMeta, ScatterRow, ScatterSpec
from ...models.results import DataTable, EditorialNotes, FigureView
from ...style import fr_num
from ...utils.apps import app_extension_declared
from ...utils.publish import Publisher, get_publisher
from .common import editorial_warnings, figure_result, rejected_contract


async def render_scatter(
    rows: list[ScatterRow],
    meta: FigureMeta,
    x_title: str | None = None,
    y_title: str | None = None,
    x_min: float | None = None,
    x_max: float | None = None,
    y_min: float | None = None,
    y_max: float | None = None,
    x_zero: bool = False,
    y_zero: bool = False,
    decimals_x: int = 0,
    decimals_y: int = 1,
    fit: bool = False,
    fit_label: str | None = None,
    show_labels: bool = True,
    publisher: Publisher = Depends(get_publisher),
    inline_app: bool = Depends(app_extension_declared),
) -> ToolResult:
    """Render an Insee-style scatter plot for two numeric variables.

    Use when both columns are numeric and the question is a relation, not a ranking:
    a nuage shows whether high values of one go with high values of the other.

    Args:
        rows: One row per observation: `x`, `y`, optional `label` and `group`.
        meta: Editorial metadata; title, source and unit are required for publication.
        x_title: Unit printed at the right end of the horizontal axis, e.g. '(en %)'.
        y_title: Unit printed at the top of the vertical axis.
        x_min/x_max/y_min/y_max: Imposed axis bounds.
        x_zero/y_zero: Force an axis to start at zero.
        decimals_x/decimals_y: Decimals of each axis.
        fit: Draw a least-squares line -- only when the correlation is the point of the figure.
        fit_label: Label printed at the end of the fit line.
        show_labels: Print the name of each labelled point when it does not collide.
    """
    try:
        spec = ScatterSpec(
            rows=rows,
            meta=meta,
            x_title=x_title,
            y_title=y_title,
            x_min=x_min,
            x_max=x_max,
            y_min=y_min,
            y_max=y_max,
            x_zero=x_zero,
            y_zero=y_zero,
            decimals_x=decimals_x,
            decimals_y=decimals_y,
            fit=fit,
            fit_label=fit_label,
            show_labels=show_labels,
        )
    except ValidationError as exc:
        raise rejected_contract(exc) from exc

    svg = draw_scatter(spec)
    warnings = editorial_warnings(meta)
    if len(spec.rows) < 10:
        warnings.append(
            f"{len(spec.rows)} observations: a nuage needs enough points for the relation to be read; "
            "below about ten, a table says more."
        )
    table = DataTable(
        columns=[
            "Observation",
            f"x{f' ({x_title})' if x_title else ''}",
            f"y{f' ({y_title})' if y_title else ''}",
        ],
        rows=[
            [row.label or row.group or "", fr_num(row.x, spec.decimals_x), fr_num(row.y, spec.decimals_y)]
            for row in spec.rows
        ],
    )
    published = await publisher.publish(svg, meta, table=table)

    xs = [row.x for row in spec.rows]
    ys = [row.y for row in spec.rows]
    summary = (
        f"Scatter ready — {len(spec.rows)} points, x from {fr_num(min(xs), spec.decimals_x)} "
        f"to {fr_num(max(xs), spec.decimals_x)}, y from {fr_num(min(ys), spec.decimals_y)} "
        f"to {fr_num(max(ys), spec.decimals_y)}."
    )
    view = FigureView(
        kind="scatter",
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
