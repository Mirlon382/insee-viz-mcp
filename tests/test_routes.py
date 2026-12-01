"""The HTTP surface: a rendered figure has to be reachable by a client that cannot read this disk."""

import json

from starlette.applications import Starlette
from starlette.testclient import TestClient

from insee_viz_mcp.routes import register_routes
from insee_viz_mcp.settings import Settings


def _client(tmp_path, base=""):
    settings = Settings(output_dir=tmp_path, public_base_url=base)
    app = Starlette()
    register_routes(app, settings)
    return TestClient(app)


def _figure(tmp_path, figure_id="abc123def456"):
    directory = tmp_path / figure_id
    directory.mkdir()
    (directory / "figure.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    (directory / "figure.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (directory / "data.csv").write_text("Code;Valeur\n75;1\n", encoding="utf-8")
    (directory / "figure.json").write_text(
        json.dumps(
            {
                "title": "Une densité inégale",
                "unit": "hab./km²",
                "notes": {"lecture": "14,8 en Lozère.", "source": "Insee, RP 2022."},
            }
        ),
        encoding="utf-8",
    )
    return directory


def test_each_export_is_served_with_its_media_type(tmp_path):
    _figure(tmp_path)
    client = _client(tmp_path)

    assert client.get("/f/abc123def456.svg").headers["content-type"].startswith("image/svg+xml")
    assert client.get("/f/abc123def456.png").headers["content-type"] == "image/png"
    assert client.get("/f/abc123def456.csv").headers["content-type"].startswith("text/csv")


def test_files_are_cacheable_for_as_long_as_they_exist(tmp_path):
    """`immutable` for a year contradicted a 72 h sweep; the max-age now follows the TTL."""
    _figure(tmp_path)
    response = _client(tmp_path).get("/f/abc123def456.svg")
    assert response.headers["cache-control"] == "public, max-age=259200, immutable"


def test_a_svg_is_displayed_and_a_csv_is_saved(tmp_path):
    _figure(tmp_path)
    client = _client(tmp_path)

    disposition = client.get("/f/abc123def456.svg").headers["content-disposition"]
    assert disposition.startswith("inline")
    assert 'filename="abc123def456.svg"' in disposition
    downloaded = client.get("/f/abc123def456.svg?download=1").headers["content-disposition"]
    assert downloaded.startswith("attachment")
    assert 'filename="abc123def456.svg"' in downloaded
    assert client.get("/f/abc123def456.csv").headers["content-disposition"].startswith("attachment")


def test_the_permalink_falls_back_to_the_svg_when_there_is_no_png(tmp_path):
    """A plain `uv run` install has no rasteriser: the page must not show a broken image."""
    directory = tmp_path / "abc123def456"
    directory.mkdir()
    (directory / "figure.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    (directory / "data.csv").write_text("Code;Valeur\n75;1\n", encoding="utf-8")
    (directory / "figure.json").write_text(
        json.dumps({"title": "Une densité inégale", "unit": "hab./km²", "notes": {"source": "Insee."}}),
        encoding="utf-8",
    )

    response = _client(tmp_path, "https://figures.example.org").get("/f/abc123def456")

    assert 'src="https://figures.example.org/f/abc123def456.svg"' in response.text
    assert "og:image" not in response.text  # no PNG, so no social card rather than a 404
    assert "Télécharger le PNG" not in response.text
    assert "Télécharger le SVG" in response.text
    assert "Données (CSV)" in response.text
    assert "PDF" not in response.text


def test_the_permalink_carries_open_graph_tags(tmp_path):
    _figure(tmp_path)
    response = _client(tmp_path, "https://figures.example.org").get("/f/abc123def456")
    assert response.status_code == 200
    assert 'property="og:title" content="Une densité inégale"' in response.text
    assert 'property="og:image" content="https://figures.example.org/f/abc123def456.png"' in response.text
    assert "Télécharger le CSV" not in response.text  # the label is "Données (CSV)"
    assert "Données (CSV)" in response.text
    assert 'href="https://figures.example.org/f/abc123def456.svg?download=1"' in response.text


def test_unknown_ids_and_extensions_are_404(tmp_path):
    _figure(tmp_path)
    client = _client(tmp_path)
    assert client.get("/f/ffffffffffff.svg").status_code == 404
    assert client.get("/f/abc123def456.exe").status_code == 404
    assert client.get("/f/not-a-hash").status_code == 404


def test_healthz_reports_the_figure_count(tmp_path):
    _figure(tmp_path)
    _figure(tmp_path, "111111111111")
    payload = _client(tmp_path).get("/healthz").json()
    assert payload["status"] == "ok"
    assert payload["figures"] == 2


def test_metrics_endpoint_speaks_prometheus(tmp_path):
    _figure(tmp_path)
    response = _client(tmp_path).get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "insee_viz_figures_rendered_total" in response.text
