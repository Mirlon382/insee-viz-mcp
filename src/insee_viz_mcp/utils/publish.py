"""Writing a figure to disk, and addressing it from the outside.

A figure is content-addressed: the directory is named after the SHA-1 of the SVG, so two identical
calls land on the same directory, a repeated call costs nothing, and a link pasted into a chat keeps
resolving after a pod restart. What lives there is everything a client might want:

    <id>/figure.svg   the vector original
    <id>/figure.png   1840 px twin, when a rasteriser is installed
    <id>/figure.pdf   printable twin, from the same rasteriser
    <id>/data.csv     the table behind the figure
    <id>/figure.json  the editorial block and the table, machine-readable

Two traps this file exists to avoid:

1. `Depends` that returns a bare object with an `__aenter__` makes FastMCP open it per call. A
   `Publisher` is a plain frozen dataclass, so it is handed over as-is.
2. `shutil.which` and the PNG subprocess are blocking. Writing a 200 KB SVG is not worth a thread,
   but `rsvg-convert` takes ~150 ms, so the whole publish runs in one: the event loop keeps serving
   other callers meanwhile.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from fastmcp.dependencies import CurrentContext
from fastmcp.server.context import Context
from fastmcp.server.dependencies import get_http_request

from ..errors import AppToolError, ErrorCode
from ..models.figures import FigureMeta
from ..models.results import DataTable
from ..settings import Settings
from ..style import slugify

logger = logging.getLogger(__name__)

RASTERISERS = ("rsvg-convert", "magick")
EXPORTS = ("svg", "png", "pdf", "csv", "json")
CONTENT_TYPES = {
    "svg": "image/svg+xml",
    "png": "image/png",
    "pdf": "application/pdf",
    "csv": "text/csv; charset=utf-8",
    "json": "application/json",
}
# Publish this often, sweep once: a single volume with no sweeper fills up, and a sweep on every
# render would stat the whole directory in the hot path.
SWEEP_EVERY = 25


@dataclass(frozen=True)
class Published:
    """Where one figure landed, and how to reach it."""

    files: dict[str, str] = field(default_factory=dict)
    urls: dict[str, str] = field(default_factory=dict)
    slug: str = ""
    figure_id: str = ""
    page_url: str | None = None


@dataclass
class Publisher:
    """Writes a figure into its content-addressed directory.

    Mutable only for the publish counter; everything a caller reads is derived from the arguments,
    which is what makes it safe to hand a single instance to every tool call.
    """

    out_dir: Path
    raster_width: int = 1840
    rasteriser: str | None = None
    public_base_url: str = ""
    ttl_hours: int = 72
    _since_sweep: int = 0

    @classmethod
    def from_settings(cls, settings: Settings) -> Publisher:
        """Resolve the rasteriser once: a missing one is a warning, never a failed start."""
        found = next((path for name in RASTERISERS if (path := shutil.which(name))), None)
        if found is None:
            logger.warning("No rasteriser on PATH (%s): tools will return the SVG only.", ", ".join(RASTERISERS))
        else:
            logger.info("Rasterising PNGs and PDFs with %s", found)
        return cls(
            out_dir=Path(settings.output_dir),
            raster_width=settings.raster_width,
            rasteriser=found,
            public_base_url=settings.public_base_url,
            ttl_hours=settings.figure_ttl_hours,
        )

    # -- lifecycle ---------------------------------------------------------
    def prepare(self) -> None:
        """Create the output directory. Called by the lifespan, so the first call pays nothing."""
        self.out_dir.mkdir(parents=True, exist_ok=True)

    def sweep(self, now: float | None = None) -> int:
        """Delete figure directories past the TTL; returns how many were removed.

        The directory mtime is refreshed on every publish, so re-rendering the same figure keeps it
        alive -- a link that is still being asked for is never collected under the caller's feet.
        """
        if self.ttl_hours <= 0:
            return 0
        cutoff = (now or time.time()) - self.ttl_hours * 3600
        removed = 0
        if not self.out_dir.exists():
            return 0
        for child in self.out_dir.iterdir():
            try:
                if child.is_dir() and child.stat().st_mtime < cutoff:
                    shutil.rmtree(child, ignore_errors=True)
                    removed += 1
            except OSError as exc:  # a directory vanishing mid-scan is not an error worth a call failure
                logger.debug("Skipping %s during sweep: %s", child, exc)
        if removed:
            logger.info("Swept %d figure(s) older than %d h", removed, self.ttl_hours)
        return removed

    # -- publish -----------------------------------------------------------
    async def publish(self, svg: str, meta: FigureMeta, table: DataTable | None = None) -> Published:
        """Write the figure off the event loop and answer with its paths and URLs.

        The origin is resolved here, before the thread: `PUBLIC_BASE_URL` wins, otherwise the URL
        this call arrived on is used. A relative `/f/<id>.svg` only means something to a client on
        the same origin as the server -- which no remote MCP client is -- and stdio has no origin at
        all, so in that case no URLs are claimed and the caller gets the files instead.
        """
        base = self.public_base_url.rstrip("/") or _request_base_url()
        return await asyncio.to_thread(self._publish, svg, meta, table, base)

    def _publish(self, svg: str, meta: FigureMeta, table: DataTable | None = None, base_url: str = "") -> Published:
        slug = slugify(meta.title, 70)
        figure_id = hashlib.sha1(svg.encode("utf-8")).hexdigest()[:12]
        directory = self.out_dir / figure_id
        try:
            self.prepare()
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "figure.svg").write_text(svg, encoding="utf-8")
        except OSError as exc:
            # Not the caller's fault and not fixable by retrying, so it is our deployment error --
            # but it still needs words: "Error calling tool" plus a traceback in the log is how a
            # root-owned volume under a read-only root filesystem looks from the outside.
            raise AppToolError(
                ErrorCode.INTERNAL_ERROR,
                f"the figure output directory `{self.out_dir}` is not writable by this server "
                f"({exc.strerror or exc}). Point INSEE_VIZ_OUT at a writable path, or make the "
                "mounted volume writable by the user the server runs as (uid 1000 in the image).",
            ) from exc

        files = {"svg": str(directory / "figure.svg")}
        if table is not None:
            csv_path, json_path = self._write_data(directory, meta, figure_id, table)
            files["csv"] = str(csv_path)
            files["json"] = str(json_path)
        for kind, produced in (("png", self._rasterise(directory, "png")), ("pdf", self._rasterise(directory, "pdf"))):
            if produced is not None:
                files[kind] = str(produced)

        base = base_url.rstrip("/")
        urls = {kind: f"{base}/f/{figure_id}.{kind}" for kind in files} if base else {}
        page_url = f"{base}/f/{figure_id}" if base else None
        directory.touch()

        self._since_sweep += 1
        if self._since_sweep >= SWEEP_EVERY:
            self._since_sweep = 0
            self.sweep()
        return Published(files=files, urls=urls, slug=slug, figure_id=figure_id, page_url=page_url)

    def _write_data(self, directory: Path, meta: FigureMeta, figure_id: str, table: DataTable) -> tuple[Path, Path]:
        """CSV for a spreadsheet, JSON for a program -- Insee ships 'données' beside every figure."""
        import csv
        import io

        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";", lineterminator="\n")
        writer.writerow(table.columns)
        writer.writerows(table.rows)
        csv_path = directory / "data.csv"
        csv_path.write_text(buffer.getvalue(), encoding="utf-8")
        json_path = directory / "figure.json"
        json_path.write_text(
            json.dumps(
                {
                    "id": figure_id,
                    "title": meta.title,
                    "unit": meta.unit,
                    "number": meta.number,
                    "notes": {"lecture": meta.lecture, "champ": meta.champ, "note": meta.note, "source": meta.source},
                    "table": {"columns": table.columns, "rows": table.rows},
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        return csv_path, json_path

    def _rasterise(self, directory: Path, kind: str) -> Path | None:
        """Best effort: a converter that fails must not lose a figure that already exists as SVG."""
        if not self.rasteriser:
            return None
        svg_path = directory / "figure.svg"
        out_path = directory / f"figure.{kind}"
        name = Path(self.rasteriser).name
        if name == "rsvg-convert":
            command = [self.rasteriser, "-w", str(self.raster_width), "-o", str(out_path), str(svg_path)]
            if kind == "pdf":
                command = [self.rasteriser, "-f", "pdf", "-o", str(out_path), str(svg_path)]
        else:
            command = [self.rasteriser, str(svg_path), "-density", "192", str(out_path)]
            if kind == "pdf":
                return None  # ImageMagick's PDF output is a raster in a PDF box, not worth serving
        try:
            subprocess.run(command, check=True, timeout=30, capture_output=True)
        except (subprocess.SubprocessError, OSError) as exc:
            logger.warning("Rasterising %s to %s failed: %s", svg_path.name, kind, exc)
            return None
        return out_path if out_path.exists() else None


def _request_base_url() -> str:
    """The origin this call arrived on, or '' when there is no HTTP request (stdio, unit tests)."""
    try:
        return str(get_http_request().base_url).rstrip("/")
    except RuntimeError:
        return ""


def get_publisher(ctx: Context = CurrentContext()) -> Publisher:
    """The publisher the lifespan created. FastMCP resolves this before the tool runs."""
    return ctx.lifespan_context["publisher"]
