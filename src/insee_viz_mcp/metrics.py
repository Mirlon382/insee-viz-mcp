"""Process-wide counters, exposed at /metrics in Prometheus text format.

A single replica serving a public hostname needs three answers without a log search: how many
figures were rendered, how long they took, and how often the render budget refused a caller. Enough
for the numbers below; a real tracing stack is a deployment decision, not this file's.
"""

from __future__ import annotations

import threading
from collections import Counter, defaultdict

_lock = threading.Lock()
_calls: Counter[str] = Counter()
_errors: Counter[str] = Counter()
_refused: Counter[str] = Counter()
_duration_ms: dict[str, float] = defaultdict(float)
_renders = 0


def record_call(tool: str, duration_ms: float, ok: bool) -> None:
    global _renders
    with _lock:
        _calls[tool] += 1
        _duration_ms[tool] += duration_ms
        if not ok:
            _errors[tool] += 1
        else:
            _renders += 1


def record_refusal(reason: str) -> None:
    with _lock:
        _refused[reason] += 1


def render_text() -> str:
    """The exposition format Prometheus scrapes: one metric per line, counters only."""
    with _lock:
        calls = dict(_calls)
        errors = dict(_errors)
        refused = dict(_refused)
        durations = dict(_duration_ms)
        renders = _renders
    lines = [
        "# HELP insee_viz_tool_calls_total Tool calls by tool name.",
        "# TYPE insee_viz_tool_calls_total counter",
    ]
    lines += [f'insee_viz_tool_calls_total{{tool="{tool}"}} {count}' for tool, count in sorted(calls.items())]
    lines += [
        "# HELP insee_viz_tool_errors_total Tool calls that raised, by tool name.",
        "# TYPE insee_viz_tool_errors_total counter",
    ]
    lines += [f'insee_viz_tool_errors_total{{tool="{tool}"}} {count}' for tool, count in sorted(errors.items())]
    lines += [
        "# HELP insee_viz_tool_duration_ms_sum Cumulative call duration, in milliseconds.",
        "# TYPE insee_viz_tool_duration_ms_sum counter",
    ]
    lines += [
        f'insee_viz_tool_duration_ms_sum{{tool="{tool}"}} {int(value)}' for tool, value in sorted(durations.items())
    ]
    lines += [
        "# HELP insee_viz_figures_rendered_total Figures produced.",
        "# TYPE insee_viz_figures_rendered_total counter",
        f"insee_viz_figures_rendered_total {renders}",
        "# HELP insee_viz_refusals_total Calls refused before rendering, by reason.",
        "# TYPE insee_viz_refusals_total counter",
    ]
    lines += [f'insee_viz_refusals_total{{reason="{reason}"}} {count}' for reason, count in sorted(refused.items())]
    return "\n".join(lines) + "\n"
