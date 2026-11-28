"""Middleware for a public deployment: a render budget, an optional bearer gate, and counters.

The rate limiter inherited from McpSquelette counts calls per caller; it says nothing about how many
renders are in flight, and one map rasterised twenty times in parallel is what actually takes a
single-replica pod down. `RenderBudget` is that missing limit. `BearerGate` is the smallest thing
that stops the wider internet from using the server as free compute once it has a public hostname:
unset token means open, set token means every MCP request needs the header.
"""

from __future__ import annotations

import asyncio
import logging
import time

from fastmcp.server.middleware import Middleware, MiddlewareContext
from fastmcp.server.middleware.middleware import CallNext

from . import metrics
from .errors import AppToolError, ErrorCode

logger = logging.getLogger(__name__)


class RenderBudget(Middleware):
    """At most `limit` tool calls in flight; the rest wait, then are refused with a retryable code.

    Waiting rather than refusing is right for a burst of two or three; waiting forever is not, so a
    caller that cannot get a slot within `wait_seconds` is told to come back instead of hanging the
    client's UI.
    """

    def __init__(self, limit: int = 2, wait_seconds: float = 20.0):
        self._sem = asyncio.Semaphore(max(1, limit))
        self._wait = wait_seconds
        self._limit = max(1, limit)

    async def on_call_tool(self, context: MiddlewareContext, call_next: CallNext):
        tool = getattr(getattr(context, "message", None), "name", "unknown")
        started = time.perf_counter()
        try:
            await asyncio.wait_for(self._sem.acquire(), timeout=self._wait)
        except TimeoutError:
            metrics.record_refusal("render_budget")
            logger.warning("Render budget (%d) saturated; refusing %s", self._limit, tool)
            raise AppToolError(
                ErrorCode.BACKEND_UNAVAILABLE,
                f"the server is already rendering {self._limit} figure(s) and could not start another "
                f"within {self._wait:.0f} s. Retry shortly, or ask for fewer figures at once.",
                retryable=True,
            ) from None
        try:
            result = await call_next(context)
            metrics.record_call(tool, (time.perf_counter() - started) * 1000, ok=True)
            return result
        except Exception:
            metrics.record_call(tool, (time.perf_counter() - started) * 1000, ok=False)
            raise
        finally:
            self._sem.release()


class BearerGate(Middleware):
    """Reject an MCP request that does not carry the configured bearer token.

    Deliberately minimal: an unset token leaves the server open (the local case), and a set token
    is checked with a constant-time comparison. Full OAuth 2.1 is a deployment choice -- point the
    connector at a gateway that terminates it, and keep this as the inner lock.
    """

    def __init__(self, token: str):
        self._token = token

    async def on_request(self, context: MiddlewareContext, call_next: CallNext):
        request = getattr(context, "fastmcp_context", None)
        headers = getattr(getattr(request, "request", None), "headers", {}) if request else {}
        supplied = headers.get("authorization", "") if headers else ""
        if not self._matches(supplied):
            metrics.record_refusal("unauthorized")
            raise AppToolError(
                ErrorCode.INVALID_INPUT,
                "this server requires an Authorization: Bearer token; add it to the client's MCP "
                "connection settings (the token is issued by whoever operates this deployment).",
            )
        return await call_next(context)

    def _matches(self, header: str) -> bool:
        scheme, _, value = header.partition(" ")
        if scheme.lower() != "bearer":
            return False
        import hmac

        return hmac.compare_digest(value.strip(), self._token)
