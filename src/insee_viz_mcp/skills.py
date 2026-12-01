"""The Agent Skills this server publishes alongside its tools (SEP-2640).

One skill, `insee-figure`: how to pick a form and fill the editorial block. It is also served as
`insee://doctrine/figures`, so the same text reaches a client that implements the Skills extension
and a client that only knows resources.

The provider scans its folder at construction and raises if one is not a valid Agent Skill, so a
malformed skill fails the test suite instead of the first request.
"""

from pathlib import Path

from fastmcp import FastMCP
from fastmcp.skills.provider import SkillsDirectoryProvider

SKILLS_ROOT = Path(__file__).with_name("data") / "skills"


def register_skills(mcp: FastMCP) -> None:
    """Publish every skill folder below `data/skills`.

    `SkillsDirectoryProvider.required_extensions()` makes FastMCP declare
    `io.modelcontextprotocol/skills` next to a Resources capability: adding the provider is the
    whole wiring, and a client that does not implement the extension simply never asks.
    """
    mcp.add_provider(SkillsDirectoryProvider(SKILLS_ROOT))
