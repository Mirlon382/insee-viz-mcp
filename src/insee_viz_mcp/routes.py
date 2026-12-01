"""HTTP surface beside the MCP endpoint: figure files, permalinks, and a health probe.

The MCP App iframe can render the SVG inline, but a chat client cannot read this machine's disk and
a link pasted into a conversation has to keep working after the pod restarts. So every rendered
figure is also a URL:

    GET /f/<id>.svg|.png|.pdf|.csv|.json   the file itself, immutable for a year
    GET /f/<id>                            a small page with Open Graph tags, for sharing
    GET /healthz                           liveness, for the Kubernetes probes

These routes are read-only and hold no state of their own: the directory the publisher wrote is the
only source of truth, which is why a restart loses nothing and one replica is enough.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Route

from . import metrics
from .settings import Settings
from .style import esc

logger = logging.getLogger(__name__)

# svg/png/pdf/csv/json, exactly what the publisher writes. Anything else is a 404, not a guess.
CONTENT_TYPES = {
    "svg": "image/svg+xml",
    "png": "image/png",
    "pdf": "application/pdf",
    "csv": "text/csv; charset=utf-8",
    "json": "application/json",
}
FILENAMES = {"svg": "figure.svg", "png": "figure.png", "pdf": "figure.pdf", "csv": "data.csv", "json": "figure.json"}
INLINE_TYPES = {"svg", "png", "pdf"}  # a browser renders these; a CSV/JSON is meant to be saved


def _cache_headers(ttl_hours: int) -> dict[str, str]:
    """`immutable` only for as long as the file actually lives.

    The sweeper deletes a figure after `FIGURE_TTL_HOURS`; promising a year tells a shared cache to
    keep something the origin will 404 tomorrow. A TTL of 0 disables the sweep, so a year is true.
    """
    max_age = int(ttl_hours * 3600) if ttl_hours > 0 else 31536000
    return {"Cache-Control": f"public, max-age={max_age}, immutable"}


def register_routes(app, settings: Settings) -> None:
    """Attach the figure routes to the app FastMCP built, without touching its MCP routes."""
    out_dir = Path(settings.output_dir)
    base = settings.public_base_url.rstrip("/")
    cache = _cache_headers(settings.figure_ttl_hours)

    async def figure(request: Request) -> Response:
        name = request.path_params["name"]
        figure_id, _, ext = name.partition(".")
        ext = ext.lower()
        # The id is the first 12 hex characters of a SHA-1: anything else never reaches the disk.
        if not (len(figure_id) == 12 and all(c in "0123456789abcdef" for c in figure_id)):
            return Response("Not found", status_code=404)
        if not ext:
            return _page(out_dir, figure_id, base, request)
        if ext not in CONTENT_TYPES:
            return Response("Not found", status_code=404)
        path = out_dir / figure_id / FILENAMES[ext]
        if not path.is_file():
            return Response("Not found", status_code=404)
        # `?download=1` is what the viewer's buttons use: a cross-origin `download` attribute is
        # ignored, so the only reliable "save this" is a Content-Disposition from this origin.
        wants_download = request.query_params.get("download") in {"1", "true", "yes"}
        inline = ext in INLINE_TYPES and not wants_download
        return FileResponse(
            path,
            media_type=CONTENT_TYPES[ext],
            headers=cache,
            # An SVG opened from a chat should display, not download; the explicit download
            # parameter keeps the save case working. The filename is the hash, so two figures
            # never collide in the user's downloads folder.
            filename=f"{figure_id}.{ext}",
            content_disposition_type="inline" if inline else "attachment",
        )

    async def healthz(_: Request) -> Response:
        return JSONResponse({"status": "ok", "figures": _count_figures(out_dir)})

    async def metrics_endpoint(_: Request) -> Response:
        return PlainTextResponse(metrics.render_text(), media_type="text/plain; version=0.0.4")

    app.router.routes.extend(
        [
            Route("/f/{name}", figure, methods=["GET"]),
            Route("/healthz", healthz, methods=["GET"]),
            Route("/metrics", metrics_endpoint, methods=["GET"]),
        ]
    )


def _page(out_dir: Path, figure_id: str, base: str, request: Request) -> Response:
    """The permalink: the figure, its editorial block, and the download links."""
    meta_path = out_dir / figure_id / "figure.json"
    if not meta_path.is_file():
        return Response("Not found", status_code=404)
    data = json.loads(meta_path.read_text(encoding="utf-8"))
    title = data.get("title") or "Figure"
    unit = data.get("unit") or ""
    origin = base or str(request.base_url).rstrip("/")
    directory = out_dir / figure_id
    # A PNG only exists when a rasteriser did: without one the page must show the SVG it has
    # rather than a broken <img>, and social cards get no image instead of a 404.
    preview = "png" if (directory / "figure.png").is_file() else "svg"
    og_image = (
        f'<meta property="og:image" content="{esc(origin)}/f/{figure_id}.png">\n'
        '<meta name="twitter:card" content="summary_large_image">'
        if preview == "png"
        else ""
    )
    links = "\n".join(
        f'  <a href="{esc(origin)}/f/{figure_id}.{ext}?download=1" download>{label}</a>'
        for ext, label in (
            ("png", "Télécharger le PNG"),
            ("svg", "Télécharger le SVG"),
            ("pdf", "PDF"),
            ("csv", "Données (CSV)"),
        )
        if (directory / FILENAMES[ext]).is_file()
    )
    html = f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta property="og:type" content="article">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc((data.get("notes") or {}).get("source") or "")}">
{og_image}
<style>
 body {{ margin:0; background:#fff; color:#202021;
        font-family: Marianne, Inter, "Noto Sans", system-ui, sans-serif; }}
 main {{ max-width: 960px; margin: 0 auto; padding: 28px 20px 56px; }}
 h1 {{ font-size: 20px; font-weight: 600; margin: 0 0 4px; }}
 .unit {{ color:#5D5D5E; font-size: 13px; margin-bottom: 18px; }}
 img {{ width: 100%; height: auto; border: 1px solid #E4E4E4; border-radius: 4px; }}
 .notes {{ color:#5D5D5E; font-size: 12.5px; line-height: 1.5; margin-top: 14px; }}
 .dl {{ margin-top: 16px; display:flex; gap: 10px; flex-wrap: wrap; }}
 .dl a {{ border:1px solid #E4E4E4; border-radius:4px; padding:5px 10px; text-decoration:none;
          font-size:12.5px; color:#202021; }}
</style></head><body><main>
<h1>{esc(title)}</h1>
<div class="unit">{esc(unit)}</div>
<img src="{esc(origin)}/f/{figure_id}.{preview}" alt="{esc(title)}">
<div class="notes">{_notes_html(data)}</div>
<div class="dl">
{links}
</div>
</main></body></html>"""
    return HTMLResponse(html)


def _count_figures(out_dir: Path) -> int:
    try:
        return sum(1 for child in out_dir.iterdir() if child.is_dir())
    except OSError:
        return 0


def _notes_html(data: dict) -> str:
    notes = data.get("notes") or {}
    parts = []
    for key, label in (("lecture", "Lecture"), ("champ", "Champ"), ("note", "Note"), ("source", "Source")):
        if notes.get(key):
            parts.append(f"<div><strong>{label}\u202f:</strong> {esc(notes[key])}</div>")
    return "".join(parts)
