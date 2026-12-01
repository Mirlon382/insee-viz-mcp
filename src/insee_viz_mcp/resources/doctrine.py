"""The doctrine as a resource: which Insee figure for which data, and what is never done.

The file lives inside the `insee-figure` skill rather than beside the viewer: a skill is a set of
files served verbatim, so the doctrine has exactly one copy on disk and two addresses -- this
resource, and `skill://insee-figure/references/doctrine.md`. `tests/test_skills.py` asserts that
the two addresses serve the same bytes.
"""

from .bundled import read_text

DOCTRINE_PATH = "skills/insee-figure/references/doctrine.md"

FALLBACK = "# Guide indisponible dans cette installation.\n"


def figure_doctrine() -> str:
    """How to choose and fill an Insee figure (routing table, bans, editorial block)."""
    return read_text(DOCTRINE_PATH, fallback=FALLBACK)
