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

from fastmcp.exceptions import ValidationError as FastMCPValidationError
from fastmcp.server.dependencies import get_http_request
from fastmcp.server.middleware import Middleware, MiddlewareContext
from fastmcp.server.middleware.middleware import CallNext
from fastmcp.server.middleware.rate_limiting import SlidingWindowRateLimitingMiddleware

from . import metrics
from .errors import AppToolError, ErrorCode

logger = logging.getLogger(__name__)


class ContractError(Middleware):
    """Turn a failed argument binding into the same `[INVALID_INPUT]` text every other refusal uses.

    FastMCP validates a tool's pydantic arguments *before* the tool body runs, so a title that is
    too long, a string where a number belongs, or an unknown keyword never reaches
    `rejected_contract()` and reaches the caller as a raw pydantic dump ending in a
    `errors.pydantic.dev` URL. The handshake promises a bracketed code for everything a caller can
    fix, so this middleware catches that one exception class and rewords it.
    """

    async def on_call_tool(self, context: MiddlewareContext, call_next: CallNext):
        try:
            return await call_next(context)
        except FastMCPValidationError as exc:
            raise _contract_error(exc) from exc


def _contract_error(exc: FastMCPValidationError) -> AppToolError:
    """Read the pydantic errors off the cause and name the fields the caller must fix."""
    source = exc.__cause__
    parts: list[str] = []
    errors = getattr(source, "errors", None)
    if callable(errors):
        try:
            for error in errors():
                location = ".".join(str(part) for part in error.get("loc", ())) or "figure"
                parts.append(f"`{location}`: {error.get('msg', 'invalid value')}")
        except Exception:  # a shape we do not recognise keeps the original sentence
            parts = []
    if not parts:
        return AppToolError(
            ErrorCode.INVALID_INPUT, f"the figure contract was rejected — {exc}. Fix the fields named and call again."
        )
    return AppToolError(
        ErrorCode.INVALID_INPUT,
        "the figure contract was rejected — " + "; ".join(parts) + ". Fix the fields named and call again.",
    )


class ToolCallRateLimit(SlidingWindowRateLimitingMiddleware):
    """The configured budget counts figure calls, not the handshake that precedes them.

    A client that opens a session per message spends two or three requests (discover, initialize,
    tools/list) before its first figure; counting those turns a "60 figures a minute" setting into
    roughly twenty, and a chat client that reconnects looks like an abuser.
    """

    async def on_request(self, context: MiddlewareContext, call_next: CallNext):
        if context.method != "tools/call":
            return await call_next(context)
        return await super().on_request(context, call_next)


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
        # The headers live on the request the SDK bound to this call. Reading them off the Context
        # itself (`context.fastmcp_context.request`) silently yields nothing on FastMCP 4 and locks
        # out every caller, including the one holding the right token.
        try:
            headers = get_http_request().headers
        except RuntimeError:
            headers = {}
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
