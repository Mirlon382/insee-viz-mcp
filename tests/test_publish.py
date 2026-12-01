"""The publisher: the only place a figure reaches the disk, and the URLs that point at it.

Pinned rasteriser to `None` in the happy path, so the suite passes on a machine without
`rsvg-convert`; the failure paths use a stand-in that always fails and an unwritable directory,
because "a broken converter must not lose a figure" and "an unwritable volume says so" are promises
worth a test each.
"""

import os
import time
from pathlib import Path

import pytest

from insee_viz_mcp.errors import AppToolError, ErrorCode
from insee_viz_mcp.models.figures import FigureMeta
from insee_viz_mcp.models.results import DataTable
from insee_viz_mcp.style import slugify
from insee_viz_mcp.utils.publish import Publisher

META = FigureMeta(
    title="La densité de population va de 15 habitants au km² en Lozère à 20 054 à Paris",
    unit="nombre d'habitants au km²",
    source="Insee, recensement de la population 2022.",
    lecture="En 2022, la densité est de 14,8 habitants par km² en Lozère.",
)

SVG = '<?xml version="1.0" encoding="UTF-8"?><svg xmlns="http://www.w3.org/2000/svg" width="920" height="20"/>'

TABLE = DataTable(columns=["Code", "Valeur"], rows=[["75", "20 054"], ["48", "15"]])


async def test_publish_writes_the_svg_into_a_content_addressed_directory(tmp_path: Path):
    publisher = Publisher(out_dir=tmp_path / "nested", rasteriser=None)

    published = await publisher.publish(SVG, META)

    assert published.slug == slugify(META.title, 70)
    assert published.slug.startswith("la-densite-de-population-va-de-15-habitants")
    written = Path(published.files["svg"])
    assert written.parent.parent == tmp_path / "nested"  # prepare() created it
    assert written.parent.name == published.figure_id
    assert written.read_text(encoding="utf-8") == SVG
    assert "png" not in published.files


async def test_the_same_svg_lands_in_the_same_directory(tmp_path: Path):
    publisher = Publisher(out_dir=tmp_path, rasteriser=None)

    first = await publisher.publish(SVG, META)
    second = await publisher.publish(SVG, META)

    assert first.figure_id == second.figure_id
    assert first.files["svg"] == second.files["svg"]


async def test_data_is_written_as_csv_and_json(tmp_path: Path):
    publisher = Publisher(out_dir=tmp_path, rasteriser=None)

    published = await publisher.publish(SVG, META, table=TABLE)

    csv_text = Path(published.files["csv"]).read_text(encoding="utf-8")
    assert csv_text.splitlines()[0] == "Code;Valeur"
    assert "75;20 054" in csv_text

    import json

    payload = json.loads(Path(published.files["json"]).read_text(encoding="utf-8"))
    assert payload["title"] == META.title
    assert payload["notes"]["source"] == META.source
    assert payload["table"]["rows"][0] == ["75", "20 054"]


async def test_urls_are_built_on_the_public_base_url(tmp_path: Path):
    publisher = Publisher(out_dir=tmp_path, rasteriser=None, public_base_url="https://figures.example.org/")

    published = await publisher.publish(SVG, META, table=TABLE)

    assert published.urls["svg"] == f"https://figures.example.org/f/{published.figure_id}.svg"
    assert published.page_url == f"https://figures.example.org/f/{published.figure_id}"
    assert "csv" in published.urls


async def test_without_an_origin_no_urls_are_claimed(tmp_path: Path):
    """Stdio has no origin; a client reading the files must not be handed `/f/<id>.svg`."""
    publisher = Publisher(out_dir=tmp_path, rasteriser=None)

    published = await publisher.publish(SVG, META, table=TABLE)

    assert published.urls == {}
    assert published.page_url is None
    assert Path(published.files["svg"]).exists()


async def test_a_failing_rasteriser_keeps_the_svg(tmp_path: Path):
    publisher = Publisher(out_dir=tmp_path, rasteriser="/bin/false")

    published = await publisher.publish(SVG, META)

    assert Path(published.files["svg"]).exists()
    assert "png" not in published.files


async def test_the_sweep_removes_only_expired_figures(tmp_path: Path):
    publisher = Publisher(out_dir=tmp_path, rasteriser=None, ttl_hours=1)
    old = await publisher.publish(SVG, META)
    fresh = await publisher.publish(SVG + "<!-- other -->", META)

    two_hours_ago = time.time() - 2 * 3600
    os.utime(Path(old.files["svg"]).parent, (two_hours_ago, two_hours_ago))

    removed = publisher.sweep()

    assert removed == 1
    assert not Path(old.files["svg"]).parent.exists()
    assert Path(fresh.files["svg"]).parent.exists()


async def test_the_sweep_can_be_disabled(tmp_path: Path):
    publisher = Publisher(out_dir=tmp_path, rasteriser=None, ttl_hours=0)
    published = await publisher.publish(SVG, META)
    os.utime(Path(published.files["svg"]).parent, (0, 0))
    assert publisher.sweep() == 0


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes into a read-only directory")
async def test_an_unwritable_output_directory_names_the_fix(tmp_path: Path):
    # The deployment failure behind a root-owned volume mounted under a read-only root filesystem.
    blocked = tmp_path / "mounted"
    blocked.mkdir()
    blocked.chmod(0o555)
    try:
        publisher = Publisher(out_dir=blocked, rasteriser=None)

        with pytest.raises(AppToolError) as raised:
            await publisher.publish(SVG, META)
    finally:
        blocked.chmod(0o755)

    assert raised.value.code is ErrorCode.INTERNAL_ERROR
    assert "INSEE_VIZ_OUT" in str(raised.value)


def test_the_png_is_inlined_for_a_client_that_renders_images(tmp_path: Path):
    """ChatGPT and any text-first client would otherwise get a path it cannot open."""
    from insee_viz_mcp.models.results import FigureView
    from insee_viz_mcp.tools.figures.common import _inline_png

    png = tmp_path / "figure.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
    view = FigureView(
        kind="bars",
        svg="<svg/>",
        has_inline_svg=False,
        slug="x",
        title="Un titre",
        declaration="Un titre",
        notes={"source": "Insee."},  # type: ignore[arg-type]
        table=TABLE,
        files={"png": str(png)},
    )
    block = _inline_png(view)
    assert block is not None
    assert block.type == "image"
    assert block.mime_type == "image/png"


def test_an_app_client_does_not_receive_a_second_copy_as_png(tmp_path: Path):
    """The app already has the SVG; a 300 KB PNG of the same figure is dead weight."""
    from insee_viz_mcp.models.results import FigureView
    from insee_viz_mcp.tools.figures.common import figure_result

    png = tmp_path / "figure.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
    view = FigureView(
        kind="bars",
        svg="<svg/>",
        has_inline_svg=True,
        slug="x",
        title="Un titre",
        declaration="Un titre",
        notes={"source": "Insee."},  # type: ignore[arg-type]
        table=TABLE,
        files={"png": str(png)},
    )

    result = figure_result(view, "Bars ready.", include_image=False)

    assert [block.type for block in result.content] == ["text"]


def test_an_oversized_png_is_not_inlined(tmp_path: Path, monkeypatch):
    from insee_viz_mcp.models.results import FigureView
    from insee_viz_mcp.tools.figures import common

    png = tmp_path / "figure.png"
    png.write_bytes(b"0" * 2048)
    monkeypatch.setattr(common, "MAX_INLINE_PNG", 1024)
    view = FigureView(
        kind="bars",
        svg="<svg/>",
        has_inline_svg=False,
        slug="x",
        title="Un titre",
        declaration="Un titre",
        notes={"source": "Insee."},  # type: ignore[arg-type]
        table=TABLE,
        files={"png": str(png)},
    )
    assert common._inline_png(view) is None
