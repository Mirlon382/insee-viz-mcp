"""Entrypoint: builds the settings, the lifespan and the MCP application, then serves it.

Two transports, one command: `MCP_TRANSPORT=stdio` (the default) runs the tools over pipes, for a
client that launches the process -- Hermes, Claude Desktop, an editor. `MCP_TRANSPORT=http` serves
Streamable HTTP on `/mcp`, which is what the container image does.
"""

import logging
from textwrap import dedent

import uvicorn
from fastmcp import FastMCP
from fastmcp.server.lifespan import Lifespan
from fastmcp.server.middleware.error_handling import ErrorHandlingMiddleware
from fastmcp.server.middleware.logging import LoggingMiddleware
from fastmcp.server.middleware.timing import TimingMiddleware

from .lifespan import build_lifespan
from .logging import build_logging_config, configure_logging
from .middleware import BearerGate, ContractError, RenderBudget, ToolCallRateLimit
from .prompts import register_prompts
from .resources import register_resources
from .resources.uris import GUIDE_URI, SKILL_URI
from .routes import register_routes
from .settings import Settings, load_settings
from .skills import register_skills
from .tools import register_tools
from .utils.client_host import resolve_client_host

settings = load_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)

# Sent to the client in the handshake. Only what belongs to no single tool: how a form is chosen,
# the workflow, and what a failed call looks like. The table itself lives in the `insee-figure`
# skill, and the doctrine resource serves the same bytes, so a client without the skills extension
# is not left without guidance.
INSTRUCTIONS = dedent(f"""
    Any chart must be produced by this server, never drawn by hand.

    There is no routing tool. The form is chosen by reading the table Insee's own figures follow:
    the `insee-figure` skill, at {SKILL_URI}, or the same text as a resource at {GUIDE_URI} for a
    client that does not implement skills. Load it before the first render; it carries the routing
    table, the refusals (no pie, no radar, no commune map) and the editorial block.

    Workflow: (1) find the row of that table that describes the data; (2) call the render tool it
    names; (3) fill meta.title, meta.source and meta.unit, preferably meta.lecture and meta.champ;
    (4) answer with the figure and its Lecture / Champ / Source block, quoting only values present
    in the data. Two skills extend it: `insee-cartes` for the two map forms, `insee-dossier` for a
    coherent set of figures.

    A figure that is missing part of its editorial block still renders, and says what is missing in
    `warnings`. A figure that cannot be drawn answers with a message beginning with an error code in
    brackets: read it, fix the argument it names, and call again.
""").strip()


def create_mcp(app_settings: Settings, lifespan: Lifespan | None = None) -> FastMCP:
    """Build the application.

    Tests call this with their own lifespan so no test writes into the real output directory; a
    production process calls it with none and gets `build_lifespan` with the real settings.
    """
    server = FastMCP(
        app_settings.mcp_name,
        instructions=INSTRUCTIONS,
        # Only AppToolError messages reach the caller; anything else is a bug and is replaced
        # by a generic message.
        mask_error_details=True,
        lifespan=lifespan if lifespan is not None else build_lifespan(app_settings),
    )

    register_tools(server, app_settings)
    register_resources(server)
    register_skills(server)
    register_prompts(server)

    # Order matters: error handling first so it sees the whole chain, logging last so it records
    # what ran. Each middleware logs under its own `fastmcp.*` logger; set levels there to tune the
    # output. None of them logs a result size, which is deliberate: a map answers with a 180 KB SVG.
    server.add_middleware(
        # include_traceback puts the original cause in the server log, which is the only place it
        # is recoverable. transform_errors would promote our ToolErrors to JSON-RPC protocol errors
        # labelled "Internal error", losing is_error and the message the caller is meant to act on.
        ErrorHandlingMiddleware(
            transform_errors=False,
            include_traceback=True,
        ),
    )
    server.add_middleware(ContractError())
    # Auth before the budget: an unauthenticated caller must not consume the shared quota.
    if app_settings.auth_token:
        server.add_middleware(BearerGate(app_settings.auth_token))
    server.add_middleware(
        ToolCallRateLimit(
            max_requests=app_settings.rate_limit_max_requests,
            window_minutes=app_settings.rate_limit_window_minutes,
            get_client_id=resolve_client_host,
        ),
    )
    server.add_middleware(RenderBudget(limit=app_settings.max_concurrent_renders))
    server.add_middleware(TimingMiddleware())
    server.add_middleware(LoggingMiddleware())
    return server


mcp = create_mcp(settings)

if settings.mcp_transport == "http" and settings.allowed_hosts == ["*"]:
    logger.warning("allowed_hosts is ['*']. Set ALLOWED_HOSTS before exposing the server publicly.")
if settings.auth_token and settings.mcp_transport == "stdio":
    logger.warning(
        "AUTH_TOKEN is set but stdio carries no HTTP headers: every request will be refused. "
        "Unset it for a client that launches this process itself."
    )

# Enforced rather than "auto": this server can be published under a real hostname, so it should check
# the one it was reached by instead of leaving the decision to a heuristic. Kept at module level so
# `uvicorn insee_viz_mcp.server:app` serves it too.
app = mcp.http_app(
    host_origin_protection=True,
    allowed_hosts=settings.allowed_hosts,
    allowed_origins=settings.allowed_origins,
)

# /f/<id>[.ext] and /healthz live beside the MCP endpoint: a rendered figure has to be reachable by
# a client that cannot read this filesystem, and by the Kubernetes probes.
register_routes(app, settings)


def main() -> None:
    if settings.mcp_transport == "stdio":
        # The client owns the process: no port, no host guard, and no banner on the pipe.
        mcp.run(transport="stdio", show_banner=False)
        return

    uvicorn.run(
        app,
        host=settings.mcp_host,
        port=settings.mcp_port,
        proxy_headers=True,
        forwarded_allow_ips=settings.trusted_proxy_hosts,
        log_config=build_logging_config(settings.log_level),
    )


if __name__ == "__main__":
    main()
