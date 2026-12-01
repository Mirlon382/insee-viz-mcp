"""The URIs this server publishes besides its tools.

Kept apart from the resources themselves so `tools/__init__.py` can point a tool at the viewer
without importing the module that reads it, and so the skill URI has one authority: it must equal
the folder the provider scans (`data/skills/insee-figure/`).
"""

VIEW_URI = "ui://insee-viz/view.html"
GUIDE_URI = "insee://doctrine/figures"
SKILL_URI = "skill://insee-figure/SKILL.md"
