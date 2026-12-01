"""Validated input models shared by the render tools.

The schemas are the contract the LLM fills in. Required fields are exactly those Insee never
omits (title, source); the rest produce guidance warnings instead of blocking a figure.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class FigureMeta(BaseModel):
    """Editorial metadata every Insee figure carries."""

    title: str = Field(
        ...,
        description="Statement-style title, no final period, e.g. 'Temps d'accès aux services selon le type de commune'.",
    )
    source: str = Field(
        ...,
        description="Data producer and operation, e.g. 'Insee, base permanente des équipements (BPE) 2025.'",
    )
    unit: str | None = Field(
        None,
        description="Unit or scale shown under the title, e.g. 'en minutes', 'en %', 'indice base 100 en 2010'.",
    )
    number: str | None = Field(None, description="Figure number when the figure belongs to a publication, e.g. '2'.")
    lecture: str | None = Field(
        None, description="One sentence telling the reader what to look at, starting with a fact and its value."
    )
    champ: str | None = Field(None, description="Field/coverage, e.g. 'France hors Mayotte, communes.'")
    note: str | None = Field(None, description="Optional methodological note.")
    brand: bool = Field(
        default=False,
        description="Add an 'Insee' wordmark in the top-right corner (only for real Insee publications).",
    )

    @field_validator("title", "source", "unit", "lecture", "champ", "note", mode="before")
    @classmethod
    def _clean(cls, value):
        if isinstance(value, str):
            value = " ".join(value.split())
            return value or None
        return value

    @field_validator("title")
    @classmethod
    def _title_rules(cls, value: str) -> str:
        if len(value) < 8:
            raise ValueError("title is too short: Insee titles are statements, not labels")
        if len(value) > 150:
            raise ValueError("title must be 150 characters or fewer")
        if value.endswith("."):
            value = value[:-1]
        return value

    @field_validator("source")
    @classmethod
    def _source_rules(cls, value: str) -> str:
        if len(value) < 4:
            raise ValueError(
                "source must name the producer and the operation, e.g. 'Insee, recensement de la population 2022.'"
            )
        return value

    @field_validator("number")
    @classmethod
    def _number_rules(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = str(value).strip()
        for prefix in ("Figure", "figure", "Fig."):
            if value.startswith(prefix):
                value = value[len(prefix) :].strip()
        return value or None


class BarRow(BaseModel):
    label: str = Field(..., description="Category label, as published (sentence case).")
    value: float = Field(..., description="Numeric value for the category.")
    series: str | None = Field(None, description="Optional series name for grouped bars (up to 8 series).")


class Point(BaseModel):
    x: str = Field(
        ...,
        description="Period or position: '2023' (year), '2023-01' (month), '2023-T1' (quarter) or a number.",
    )
    y: float = Field(..., description="Value at that period.")


class Series(BaseModel):
    label: str = Field(..., description="Series name, short and as published.")
    points: list[Point] = Field(..., min_length=1)
    axis: Literal["left", "right"] = Field(
        "left",
        description="Value axis this series is read against; 'right' when it is in another unit (points vs %).",
    )


class MapRow(BaseModel):
    code: str = Field(..., description="Official geographic code: '75', '2A', '971' for departments; '11' for regions.")
    value: float | None = Field(None, description="Indicator value; null/omitted for 'non disponible'.")
    name: str | None = Field(None, description="Optional label, used in the data table.")


class BarSpec(BaseModel):
    rows: list[BarRow] = Field(..., min_length=1, max_length=80)
    meta: FigureMeta
    orientation: Literal["horizontal", "vertical"] = Field(
        "horizontal",
        description="Horizontal for ranked categories (Insee default); vertical only for ordered short labels.",
    )
    sort: Literal["desc", "asc", "none"] = Field("desc", description="Order of categories on the axis.")
    highlight: str | None = Field(
        None, description="A category label to emphasise; others are drawn in the light blue."
    )
    show_values: bool = Field(default=True, description="Print the value at the end of each bar (single-series only).")
    decimals: int = Field(0, ge=0, le=3, description="Decimals used for value labels and ticks.")
    value_suffix: str | None = Field(
        None, description="Short suffix appended to value labels, e.g. '%', 'euros', 'min'."
    )
    stacking: Literal["none", "normal", "percent"] = Field(
        "none",
        description=(
            "With `series`: 'normal' stacks the segments (parts of a whole), 'percent' makes each "
            "category sum to 100. 'none' draws grouped bars side by side -- a stacked datum drawn "
            "side by side answers a different question, so this is never inferred."
        ),
    )

    @model_validator(mode="after")
    def _series_rules(self) -> BarSpec:
        names = list(dict.fromkeys(r.series for r in self.rows if r.series))
        if len(names) > 8:
            raise ValueError(
                "at most 8 series can be grouped: Insee publishes up to nine, and past eight the "
                "bars are thinner than the gap between them"
            )
        if names:
            counts = {n: sum(1 for r in self.rows if r.series == n) for n in names}
            if len(set(counts.values())) > 1:
                raise ValueError("grouped bars need the same number of values in each category for every series")
        if self.stacking != "none" and not names:
            raise ValueError(
                "stacking needs a `series` on the rows: a single series has nothing to stack, use stacking='none'"
            )
        return self


class LineSpec(BaseModel):
    series: list[Series] = Field(
        ...,
        min_length=1,
        max_length=9,
        description="One to nine series. Insee prints figures with five, six and seven routinely.",
    )
    meta: FigureMeta
    y_zero: bool = Field(
        default=False,
        description="Force the y axis to start at zero (mandatory when the unit is a level, not an index).",
    )
    y_min: float | None = Field(None, description="Imposed lower bound for the y axis.")
    y_max: float | None = Field(None, description="Imposed upper bound for the y axis.")
    decimals: int = Field(1, ge=0, le=3)
    reference: float | None = Field(
        None, description="Optional horizontal reference line value, e.g. a national average."
    )
    reference_label: str | None = Field(
        None, description="Label printed on the reference line, e.g. 'Moyenne de l'artisanat'."
    )
    end_labels: bool = Field(
        default=True,
        description="Label each line at its right end instead of a legend box (up to four series).",
    )
    y_title: str | None = Field(
        None, description="Unit printed at the top of the left axis, e.g. 'indice base 100 en 2019'."
    )
    y2_title: str | None = Field(
        None, description="Unit printed at the top of the right axis, e.g. 'contributions en points'."
    )
    y2_min: float | None = Field(None, description="Imposed lower bound for the right axis.")
    y2_max: float | None = Field(None, description="Imposed upper bound for the right axis.")
    y2_decimals: int | None = Field(None, ge=0, le=3, description="Decimals of the right axis; defaults to `decimals`.")
    log: bool = Field(
        default=False,
        description="Logarithmic value axis, for series spanning orders of magnitude. Every value must be positive.",
    )

    @model_validator(mode="after")
    def _right_axis_consistent(self) -> LineSpec:
        if any(s.axis == "right" for s in self.series) and all(s.axis == "right" for s in self.series):
            raise ValueError("a right axis needs at least one series on the left axis")
        if self.log and any(p.y <= 0 for s in self.series for p in s.points):
            raise ValueError(
                "log=true needs strictly positive values: a log axis cannot place zero or a negative value, "
                "so either drop those points or keep a linear axis"
            )
        return self


class MapSpec(BaseModel):
    rows: list[MapRow] = Field(..., min_length=1, max_length=120)
    meta: FigureMeta
    level: Literal["departement", "region"] = Field("departement", description="Geographic level of the codes.")
    classes: int = Field(
        5,
        ge=4,
        le=6,
        description="Number of colour classes: Insee uses 4 to 6 (3 flattens, 7 reads as a continuous ramp).",
    )
    method: Literal["quantile", "equal"] = Field(
        "quantile", description="Discretisation: quantiles (default) or equal intervals."
    )
    thresholds: list[float] | None = Field(
        None, description="Explicit class bounds, overriding method; length must be classes-1."
    )
    decimals: int = Field(0, ge=0, le=2)
    value_suffix: str | None = Field(None, description="Short suffix for the legend, e.g. '%' or ' hab./km²'.")
    ramp: Literal["blue", "red", "green", "ochre"] = Field(
        "blue",
        description="Sequential ramp. Insee runs four hues; the one it picks follows the publication, so keep the article's.",
    )
    credit: str | None = Field(
        None,
        description="Credit line under the legend, e.g. '©IGN-Insee 2026'. Defaults to '©IGN-Insee' when the source names Insee.",
    )


class ScatterRow(BaseModel):
    """One observation: two numerics, optionally named and grouped."""

    x: float = Field(..., description="Numeric position on the horizontal axis.")
    y: float = Field(..., description="Numeric position on the vertical axis.")
    label: str | None = Field(None, description="Point name, printed beside the dot when there is room.")
    group: str | None = Field(None, description="Optional group; each group gets its own colour and legend entry.")


class ScatterSpec(BaseModel):
    rows: list[ScatterRow] = Field(..., min_length=2, max_length=500)
    meta: FigureMeta
    x_title: str | None = Field(
        None, description="Unit printed at the right end of the horizontal axis, e.g. '(en %)'."
    )
    y_title: str | None = Field(None, description="Unit printed at the top of the vertical axis.")
    x_min: float | None = None
    x_max: float | None = None
    y_min: float | None = None
    y_max: float | None = None
    x_zero: bool = Field(default=False, description="Force the horizontal axis to start at zero.")
    y_zero: bool = Field(default=False, description="Force the vertical axis to start at zero.")
    decimals_x: int = Field(0, ge=0, le=3)
    decimals_y: int = Field(1, ge=0, le=3)
    fit: bool = Field(
        default=False,
        description="Draw a least-squares line. Only when a correlation is the point of the figure -- Insee rarely fits.",
    )
    fit_label: str | None = Field(
        None, description="Label printed at the end of the fit line, e.g. 'Droite de régression'."
    )
    show_labels: bool = Field(
        default=True, description="Print the name of each labelled point, when it does not collide."
    )


class ComboSeries(BaseModel):
    """The drawing metadata of one series in a combo figure."""

    name: str = Field(..., description="Series name, as it appears in the legend and on the rows.")
    mark: Literal["column", "line", "area", "scatter"] = Field(
        "column", description="How this series is drawn: a column, a line, a stacked area, or a dot per category."
    )
    axis: Literal["left", "right"] = Field(
        "left", description="Value axis it is read against; 'right' for a series in another unit."
    )


class ComboRow(BaseModel):
    label: str = Field(..., description="Category on the horizontal axis (period, group, year).")
    value: float = Field(..., description="Value for that category and series.")
    series: str = Field(..., description="Which series this value belongs to; must be declared in `series`.")


class ComboSpec(BaseModel):
    rows: list[ComboRow] = Field(..., min_length=2, max_length=200)
    series: list[ComboSeries] = Field(
        ...,
        min_length=2,
        max_length=9,
        description="One entry per series: its name, its mark and its axis. Every series in `rows` must be declared.",
    )
    meta: FigureMeta
    stacking: Literal["none", "normal", "percent"] = Field(
        "none", description="Stacking applies to the column (or area) series: the parts of a whole."
    )
    y_zero: bool = Field(default=True, description="Force the left axis to start at zero.")
    y_min: float | None = Field(None, description="Imposed lower bound for the left axis.")
    y_max: float | None = Field(None, description="Imposed upper bound for the left axis.")
    y2_min: float | None = Field(None, description="Imposed lower bound for the right axis.")
    y2_max: float | None = Field(None, description="Imposed upper bound for the right axis.")
    decimals: int = Field(1, ge=0, le=3)
    y2_decimals: int | None = Field(None, ge=0, le=3, description="Decimals of the right axis; defaults to `decimals`.")
    value_suffix: str | None = Field(None, description="Suffix appended to values in tooltips, e.g. '%' or ' points'.")
    y_title: str | None = Field(None, description="Unit printed at the top of the left axis.")
    y2_title: str | None = Field(None, description="Unit printed at the top of the right axis.")

    @model_validator(mode="after")
    def _combo_consistency(self) -> ComboSpec:
        names = [s.name for s in self.series]
        if len(set(names)) != len(names):
            raise ValueError("two series share the same name: the legend and the rows would collide")
        unknown = sorted({r.series for r in self.rows} - set(names))
        if unknown:
            raise ValueError(
                f"these series appear in `rows` but not in `series`: {', '.join(unknown)}. "
                "Declare each one with its mark and axis."
            )
        empty = [n for n in names if not any(r.series == n for r in self.rows)]
        if empty:
            raise ValueError(f"these series have no row: {', '.join(empty)}. Remove them or add their values.")
        if any(s.axis == "right" for s in self.series) and all(s.axis == "right" for s in self.series):
            raise ValueError("a right axis needs at least one series on the left axis")
        if self.stacking != "none" and not any(s.mark in {"column", "area"} for s in self.series):
            raise ValueError("stacking needs at least one column or area series to stack")
        return self


class SymbolSpec(BaseModel):
    """A proportional-symbol map: one bubble per territory, its area proportional to the value."""

    rows: list[MapRow] = Field(..., min_length=1, max_length=120)
    meta: FigureMeta
    level: Literal["departement", "region"] = Field("departement", description="Geographic level of the codes.")
    hue: Literal["blue", "red", "green", "ochre"] = Field("blue", description="Colour of the bubbles.")
    decimals: int = Field(0, ge=0, le=2)
    value_suffix: str | None = Field(None, description="Suffix in the tooltip and the size legend, e.g. ' emplois'.")
    credit: str | None = Field(None, description="Credit line under the legend, e.g. '©IGN-Insee 2026'.")

    @model_validator(mode="after")
    def _has_values(self) -> SymbolSpec:
        if all(row.value is None for row in self.rows):
            raise ValueError("a symbol map needs at least one numeric value: every row is null")
        return self
