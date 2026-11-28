"""Public-deployment guards: the render budget, the bearer gate, and the metrics text."""

import asyncio
from types import SimpleNamespace

import pytest

from insee_viz_mcp import metrics
from insee_viz_mcp.errors import AppToolError
from insee_viz_mcp.middleware import BearerGate, RenderBudget


def _ctx(name="render_bars", headers=None):
    request = SimpleNamespace(headers=headers or {})
    return SimpleNamespace(
        message=SimpleNamespace(name=name),
        fastmcp_context=SimpleNamespace(request=request),
    )


async def test_the_render_budget_refuses_when_saturated():
    budget = RenderBudget(limit=1, wait_seconds=0.05)
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow(context):
        started.set()
        await release.wait()
        return "done"

    first = asyncio.create_task(budget.on_call_tool(_ctx(), slow))
    await started.wait()
    try:
        with pytest.raises(AppToolError) as raised:
            await budget.on_call_tool(_ctx(), slow)
        assert raised.value.retryable is True
        assert "already rendering" in str(raised.value)
    finally:
        release.set()
        await first


async def test_the_budget_releases_its_slot_after_a_failure():
    budget = RenderBudget(limit=1, wait_seconds=0.05)

    async def boom(context):
        raise RuntimeError("renderer exploded")

    with pytest.raises(RuntimeError):
        await budget.on_call_tool(_ctx(), boom)

    async def fine(context):
        return "ok"

    assert await budget.on_call_tool(_ctx(), fine) == "ok"


async def test_the_bearer_gate_accepts_the_configured_token_only():
    gate = BearerGate("s3cret")

    async def call(context):
        return "ok"

    assert await gate.on_request(_ctx(headers={"authorization": "Bearer s3cret"}), call) == "ok"
    for bad in ({"authorization": "Bearer nope"}, {"authorization": ""}, {}):
        with pytest.raises(AppToolError):
            await gate.on_request(_ctx(headers=bad), call)


def test_metrics_text_lists_each_counter():
    metrics.record_call("render_bars", 12.5, ok=True)
    metrics.record_call("render_bars", 3.0, ok=False)
    metrics.record_refusal("render_budget")
    text = metrics.render_text()
    assert 'insee_viz_tool_calls_total{tool="render_bars"}' in text
    assert 'insee_viz_tool_errors_total{tool="render_bars"}' in text
    assert 'insee_viz_refusals_total{reason="render_budget"}' in text
    assert "insee_viz_figures_rendered_total" in text
