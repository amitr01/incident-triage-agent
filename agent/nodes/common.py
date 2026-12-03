"""Helpers shared by nodes."""
from __future__ import annotations

from agent.state import IncidentState

MAX_TRACE_LINES = 25  # enough for the app frames + Caused by lines; keeps tokens low on free tier


def truncate_trace(trace: str, max_lines: int = MAX_TRACE_LINES) -> str:
    """Keep the first frames plus every 'Caused by' block header (the useful parts)."""
    lines = (trace or "").splitlines()
    if len(lines) <= max_lines:
        return "\n".join(lines)
    head = lines[:max_lines]
    causes = [l for l in lines[max_lines:] if l.lstrip().startswith("Caused by:")]
    omitted = len(lines) - len(head) - len(causes)
    return "\n".join(head + [f"\t... {omitted} lines omitted ..."] + causes)


def incident_context(state: IncidentState) -> dict:
    """Fields every prompt needs, formatted for str.format()."""
    return {
        "service": state.get("service", "unknown"),
        "exception": state.get("exception", "unknown"),
        "message": state.get("message", ""),
        "cause_chain": " -> ".join(state.get("cause_chain") or []) or "(none)",
        "stack_trace": truncate_trace(state.get("stack_trace", "")) or "(none)",
    }
