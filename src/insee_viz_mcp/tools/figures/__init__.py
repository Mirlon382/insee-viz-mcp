"""The render tools, one module per figure form.

`map.py`, `symbol_map.py`, `bars.py`, `line.py`, `scatter.py` and `combo.py` each own one drawing:
the spec to build, the warnings only that form can produce, and the table behind it. `common.py`
holds what they share.
"""

from .bars import render_bars
from .combo import render_combo
from .line import render_line
from .map import render_map
from .scatter import render_scatter
from .symbol_map import render_symbol_map

__all__ = [
    "render_bars",
    "render_combo",
    "render_line",
    "render_map",
    "render_scatter",
    "render_symbol_map",
]
