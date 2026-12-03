"""classify node: category + severity via Pydantic structured output.

The rule-based classifier is the offline fallback and, on Day 4, the baseline
the LLM's accuracy is compared against.
"""
from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from agent.nodes.common import incident_context
from agent.prompts import CLASSIFY_SYSTEM, CLASSIFY_USER
from agent.state import Classification, IncidentState

# (category, keywords) — checked in order, first match wins. Lowercased match.
RULES: list[tuple[str, tuple[str, ...]]] = [
    ("OOM", ("outofmemoryerror", "oomkilled", "java heap space", "metaspace")),
    ("NPE", ("nullpointerexception",)),
    ("Kafka", ("org.apache.kafka", "kafkaexception", "kafka")),
    ("auth", ("401", "403", "unauthorized", "forbidden", "authentication", "accessdenied", "invalid_token", "expired")),
    ("DB", ("sqlexception", "hikaripool", "jdbc", "dataaccess", "postgres", "deadlock", "connection is not available")),
    ("timeout", ("timeout", "timed out", "sockettimeout", "resourceaccessexception")),
    ("config", ("beancreationexception", "could not resolve placeholder", "illegalstateexception", "configuration")),
]

SEVERITY_BY_CATEGORY = {"OOM": "P1", "auth": "P2", "DB": "P2", "Kafka": "P2", "timeout": "P3", "NPE": "P3", "config": "P2"}
P1_SERVICE_HINTS = ("payment", "billing", "checkout")


def classify_rules(state: IncidentState) -> Classification:
    haystack = " ".join([
        state.get("exception", ""), state.get("message", ""),
        " ".join(state.get("cause_chain") or []), state.get("stack_trace", "")[:2000],
    ]).lower()
    category = next((cat for cat, kws in RULES if any(k in haystack for k in kws)), "config")
    severity = SEVERITY_BY_CATEGORY[category]
    if any(h in state.get("service", "").lower() for h in P1_SERVICE_HINTS) and severity == "P2":
        severity = "P1"
    return Classification(category=category, severity=severity, reason="rule-based keyword match (offline)")


def make_classify_node(llm):
    structured = llm.with_structured_output(Classification) if llm else None

    def classify(state: IncidentState) -> dict:
        if structured is None:
            result = classify_rules(state)
        else:
            try:
                result = structured.invoke([
                    SystemMessage(CLASSIFY_SYSTEM),
                    HumanMessage(CLASSIFY_USER.format(**incident_context(state))),
                ])
                if result is None:
                    raise ValueError("model returned no structured output")
            except Exception as e:  # noqa: BLE001
                result = classify_rules(state)
                return {
                    "category": result.category, "severity": result.severity,
                    "classification_reason": result.reason,
                    "errors": [f"classify: LLM failed, used rules: {e}"],
                }
        return {
            "category": result.category,
            "severity": result.severity,
            "classification_reason": result.reason,
        }

    return classify
