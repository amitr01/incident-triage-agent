"""parse node: JSON (Kafka ErrorEvent) -> regex (Spring Boot log) -> LLM fallback.

Deterministic parsing first is cheaper, faster and testable; the LLM only sees
logs the regex can't read (non-standard formats, k8s events, mangled lines).
"""
from __future__ import annotations

import json
import re

from langchain_core.messages import HumanMessage, SystemMessage

from agent.prompts import PARSE_SYSTEM, PARSE_USER
from agent.state import IncidentState, ParsedEvent

# Spring Boot 3.x default console pattern:
# 2026-12-04T10:15:32.123+05:30 ERROR 1 --- [order-service] [nio-8080-exec-3] c.e.o.web.OrderController : msg
LOG_HEADER = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\s+"
    r"(?P<level>ERROR|FATAL|WARN)\s+\d+\s+---\s+"
    r"\[(?P<service>[\w.-]+)\]\s+\[\s*(?P<thread>[^\]]+)\]\s+"
    r"(?P<logger>\S+)\s*:\s*(?P<message>.*)$",
    re.MULTILINE,
)

# A Java exception line, optionally prefixed by "Caused by: " or 'Exception in thread "x" '.
# Class must be package-qualified and end in Exception/Error/Throwable,
# optionally followed by an inner class (HttpClientErrorException$Unauthorized).
EXCEPTION_LINE = re.compile(
    r'^\s*(?:Exception in thread "[^"]*"\s+)?(?P<caused>Caused by:\s+)?'
    r"(?P<cls>(?:[a-zA-Z_$][\w$]*\.)+[A-Z]\w*(?:Exception|Error|Throwable)(?:\$\w+)?)"
    r"(?::\s*(?P<msg>.*))?$",
    re.MULTILINE,
)

STACK_LINE = re.compile(r"^\s+(at |\.\.\. \d+ more)|^\s*Caused by:|^\s*Suppressed:")


def parse_regex(raw: str) -> dict:
    """Return whatever fields the regex can extract (possibly empty)."""
    out: dict = {}

    header = LOG_HEADER.search(raw)
    if header:
        out["service"] = header["service"]
        out["message"] = header["message"].strip()

    exceptions = list(EXCEPTION_LINE.finditer(raw))
    if exceptions:
        top = next((m for m in exceptions if not m["caused"]), exceptions[0])
        out["exception"] = top["cls"]
        if top["msg"]:
            out["message"] = top["msg"].strip()
        out["cause_chain"] = [m["cls"] for m in exceptions if m["caused"]]

        start = raw.find(top.group(0))
        trace_lines = [top.group(0).strip()]
        for line in raw[start:].splitlines()[1:]:
            if STACK_LINE.match(line):
                trace_lines.append(line.rstrip())
            elif line.strip():
                break
        out["stack_trace"] = "\n".join(trace_lines)

    return out


def parse_json(raw: str) -> dict | None:
    """Day 3: the Spring Boot ErrorEvent arrives from Kafka as JSON."""
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict) or "exception" not in data:
        return None
    trace = data.get("stackTrace", "")
    return {
        "service": data.get("service", "unknown"),
        "exception": data["exception"],
        "message": data.get("message", ""),
        "stack_trace": trace,
        "cause_chain": [m["cls"] for m in EXCEPTION_LINE.finditer(trace) if m["caused"]],
    }


def make_parse_node(llm):
    structured = llm.with_structured_output(ParsedEvent) if llm else None

    def parse(state: IncidentState) -> dict:
        raw = state["raw_event"]

        if (fields := parse_json(raw)) is not None:
            return {**fields, "parse_method": "json"}

        fields = parse_regex(raw)
        if fields.get("service") and fields.get("exception"):
            return {**fields, "parse_method": "regex"}

        if structured is None:  # offline: keep what regex found
            return {
                "service": "unknown", "exception": "unknown", "message": "",
                "stack_trace": "", "cause_chain": [],
                **fields, "parse_method": "partial",
                "errors": ["parse: regex incomplete and no LLM configured"],
            }

        try:
            parsed: ParsedEvent = structured.invoke([
                SystemMessage(PARSE_SYSTEM),
                HumanMessage(PARSE_USER.format(raw_event=raw[:6000])),
            ])
        except Exception as e:  # noqa: BLE001 - surface any provider error in state
            return {**fields, "parse_method": "partial", "errors": [f"parse: LLM fallback failed: {e}"]}

        llm_fields = parsed.model_dump()
        # Regex results are exact, so they win over LLM output where both exist.
        merged = {**llm_fields, **{k: v for k, v in fields.items() if v}}
        merged["cause_chain"] = [
            m["cls"] for m in EXCEPTION_LINE.finditer(merged.get("stack_trace", "")) if m["caused"]
        ]
        return {**merged, "parse_method": "llm"}

    return parse
