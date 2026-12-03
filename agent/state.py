"""Graph state and the Pydantic schemas the LLM must fill.

IncidentState is a TypedDict: each node returns a partial dict and LangGraph
merges it into the state. `errors` uses a reducer (operator.add), so every
node can append without overwriting what earlier nodes wrote.
"""
from __future__ import annotations

import operator
from typing import Annotated, Literal, Optional, TypedDict

from pydantic import BaseModel, Field

Category = Literal["DB", "Kafka", "timeout", "NPE", "auth", "OOM", "config"]
Severity = Literal["P1", "P2", "P3", "P4"]
ParseMethod = Literal["json", "regex", "llm", "partial"]


class IncidentState(TypedDict, total=False):
    # input
    raw_event: str

    # parse
    service: str
    exception: str            # top-level exception class
    message: str              # exception / log message
    cause_chain: list[str]    # every "Caused by:" class, outermost first
    stack_trace: str
    parse_method: ParseMethod

    # classify
    category: Category
    severity: Severity
    classification_reason: str

    # retrieve (Day 2)
    retrieved_docs: list[dict]

    # analyze
    root_cause: str
    proposed_fix: list[str]
    confidence: Literal["low", "medium", "high"]

    # human-in-the-loop + GitHub (Day 2)
    issue_draft: dict
    approval: Optional[bool]
    issue_url: Optional[str]

    # bookkeeping: appended by any node, never overwritten
    errors: Annotated[list[str], operator.add]


# ---------- structured-output schemas ----------

class ParsedEvent(BaseModel):
    """Used only when the regex parser cannot read the log (LLM fallback)."""
    service: str = Field(description="Name of the service/application that failed, e.g. 'billing-service'. 'unknown' if not present.")
    exception: str = Field(description="Fully qualified class of the main exception or error, e.g. 'java.lang.OutOfMemoryError'.")
    message: str = Field(description="The exception message or the most informative error line.")
    stack_trace: str = Field(description="The stack trace lines copied verbatim, or '' if none.")


class Classification(BaseModel):
    category: Category = Field(description="Failure category.")
    severity: Severity = Field(description="P1 = outage/money/data at risk, P2 = major degradation, P3 = isolated failure, P4 = noise.")
    reason: str = Field(description="One sentence explaining category and severity, citing evidence from the log.")


class Analysis(BaseModel):
    root_cause: str = Field(description="The most likely root cause, 1-3 sentences, specific to this log.")
    proposed_fix: list[str] = Field(description="2-5 concrete, ordered remediation steps (immediate mitigation first, then permanent fix).")
    confidence: Literal["low", "medium", "high"] = Field(description="How strongly the log supports this root cause.")
