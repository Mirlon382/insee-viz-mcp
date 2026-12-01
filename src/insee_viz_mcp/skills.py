"""The Agent Skills this server publishes alongside its tools (SEP-2640).

Three skills, each a workflow the tool descriptions cannot carry:

- `insee-figure` -- which form, and what an Insee figure must say. Its reference file is also
  served as `insee://doctrine/figures`, so one text reaches a client that implements the Skills
  extension and a client that only knows resources.
- `insee-cartes` -- choropleth or symbol map, classes and ramps, missing values.
- `insee-dossier` -- a coherent set of figures for one text: plan, order, numbering.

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
