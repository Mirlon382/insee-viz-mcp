"""The viewer turns structured content into DOM nodes, never into an HTML string.

A label is caller-supplied text. The moment it reaches `innerHTML`, a figure can become markup in
the host's iframe; the server escapes its SVG, but a data table and a warning list travel as plain
strings too. These tests pin the rendering strategy rather than a particular payload.
"""

from fastmcp import Client

from insee_viz_mcp.resources.uris import VIEW_URI
from insee_viz_mcp.resources.viewer import figure_view


def test_the_viewer_has_no_html_string_sink():
    html = figure_view()
    assert "innerHTML" not in html
    assert "insertAdjacentHTML" not in html
    assert "document.write" not in html
    # The two paths that carry caller-supplied text.
    assert "textContent" in html
    assert "safeSvg" in html


async def test_the_served_viewer_is_the_hardened_one(server):
    async with Client(server) as client:
        resource = await client.read_resource(VIEW_URI)
    text = resource[0].text if isinstance(resource, list) else resource.text
    assert "innerHTML" not in text
    assert "safeSvg" in text
