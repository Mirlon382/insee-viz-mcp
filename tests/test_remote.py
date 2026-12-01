"""What a client on another machine sees: the URL, the token, the page, and the budget.

`tests/test_transport.py` proves both transports answer a handshake. These tests take the remote
case seriously -- a client that cannot read this filesystem and reaches the server by URL -- because
that is where a local run and a deployed one diverge: relative links, a bearer gate that rejects its
own token, a permalink that points at a PNG the server never produced.
"""

import json
from pathlib import Path

import pytest
from fastmcp import Client
from starlette.testclient import TestClient
from support import BARS, META

from insee_viz_mcp.lifespan import build_lifespan
from insee_viz_mcp.server import create_mcp
from insee_viz_mcp.settings import Settings
from insee_viz_mcp.utils.publish import Publisher

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "remote-test", "version": "0"},
    },
}


def _app(settings: Settings):
    publisher = Publisher(
        out_dir=Path(settings.output_dir),
        rasteriser=None,
        public_base_url=settings.public_base_url,
    )
    return create_mcp(settings, lifespan=build_lifespan(settings, publisher=publisher)).http_app(
        host_origin_protection=True,
        allowed_hosts=["*"],
    )


def _reply(response) -> dict:
    if "text/event-stream" in response.headers.get("content-type", ""):
        return json.loads(next(line[5:] for line in response.text.splitlines() if line.startswith("data:")))
    return response.json()


def _connect(client: TestClient, headers: dict | None = None) -> tuple[dict, str | None]:
    response = client.post(
        "/mcp",
        json=INITIALIZE,
        headers={"Accept": "application/json, text/event-stream", **(headers or {})},
    )
    session = response.headers.get("mcp-session-id")
    if session:
        client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
            headers={"Mcp-Session-Id": session},
        )
    return _reply(response), session


def _call(client: TestClient, session: str, arguments: dict, headers: dict | None = None) -> dict:
    response = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "render_bars", "arguments": arguments},
        },
        headers={
            "Accept": "application/json, text/event-stream",
            "Mcp-Session-Id": session,
            **(headers or {}),
        },
    )
    return _reply(response)


def _settings(tmp_path: Path, **overrides) -> Settings:
    return Settings(_env_file=None, output_dir=tmp_path, **overrides)


def test_a_remote_call_gets_absolute_urls_even_without_public_base_url(tmp_path):
    """`/f/<id>.svg` resolves against claude.ai or chatgpt.com, not against this server."""
    with TestClient(_app(_settings(tmp_path))) as client:
        handshake, session = _connect(client)
        assert "result" in handshake
        payload = _call(client, session, BARS)["result"]["structuredContent"]

    urls = payload["urls"]
    assert urls["svg"].startswith("http://testserver/f/")
    assert urls["csv"].startswith("http://testserver/f/")
    assert payload["page_url"].startswith("http://testserver/f/")


def test_public_base_url_wins_over_the_request_origin(tmp_path):
    with TestClient(_app(_settings(tmp_path, public_base_url="https://figures.example.org"))) as client:
        _, session = _connect(client)
        payload = _call(client, session, BARS)["result"]["structuredContent"]

    assert payload["urls"]["svg"].startswith("https://figures.example.org/f/")
    assert payload["page_url"].startswith("https://figures.example.org/f/")


def test_the_bearer_gate_accepts_the_token_on_the_real_http_path(tmp_path):
    """The middleware used to read `Context.request`, which does not exist; every caller was refused."""
    settings = _settings(tmp_path, auth_token="s3cret")
    with TestClient(_app(settings)) as client:
        refused, _ = _connect(client)
        assert "result" not in refused
        assert "Authorization: Bearer" in refused["error"]["message"]

        accepted, session = _connect(client, {"Authorization": "Bearer s3cret"})
        assert "result" in accepted
        assert session
        payload = _call(client, session, BARS, {"Authorization": "Bearer s3cret"})["result"]

    assert payload["structuredContent"]["title"] == BARS["meta"]["title"]
    assert payload["structuredContent"]["urls"]["svg"].startswith("http://testserver/f/")


def test_a_stdio_client_is_not_offered_urls_it_cannot_open(server):
    """No HTTP request means no origin: the files are the export, not `/f/<id>.svg`."""
    import asyncio

    async def call():
        async with Client(server) as client:
            return await client.call_tool("render_bars", BARS)

    result = asyncio.run(call())
    payload = result.structured_content
    assert payload["urls"] == {}
    assert payload["page_url"] is None
    assert all(Path(path).exists() for path in payload["files"].values())


def test_a_too_short_title_answers_with_the_error_contract(server):
    """Pydantic validates before the tool body; the caller still gets a bracketed code."""
    import asyncio

    async def call():
        async with Client(server) as client:
            return await client.call_tool(
                "render_bars",
                {"rows": BARS["rows"], "meta": {**META, "title": "T"}},
                raise_on_error=False,
            )

    result = asyncio.run(call())
    assert result.is_error
    text = result.content[0].text
    assert text.startswith("[INVALID_INPUT] the figure contract was rejected")
    assert "`meta.title`" in text
    assert "errors.pydantic.dev" not in text


def test_the_rate_limit_counts_figures_not_the_handshake(tmp_path):
    """A chat client that reconnects per message must not spend its budget on initialize()."""
    from mcp import MCPError

    settings = _settings(tmp_path, rate_limit_max_requests=2)
    server = create_mcp(
        settings, lifespan=build_lifespan(settings, publisher=Publisher(out_dir=tmp_path, rasteriser=None))
    )

    async def call():
        async with Client(server) as client:
            await client.list_tools()  # handshake traffic: not billed
            await client.call_tool("render_bars", BARS)  # 1
            await client.call_tool("render_bars", BARS)  # 2
            with pytest.raises(MCPError, match="Rate limit exceeded"):
                await client.call_tool("render_bars", BARS)  # 3

    import asyncio

    asyncio.run(call())
