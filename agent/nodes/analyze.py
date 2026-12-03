"""analyze node: root cause + proposed fix.

Day 1: log only. Day 2: `retrieved_docs` from the retrieve node are injected
as runbook context and the model must cite them.
"""
from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from agent.nodes.common import incident_context
from agent.prompts import ANALYZE_SYSTEM, ANALYZE_USER, NO_RUNBOOK_INSTRUCTION
from agent.state import Analysis, IncidentState

OFFLINE_FIXES = {
    "DB": ("Database connections are exhausted or the DB is unreachable.",
           ["Check DB health and active connections", "Look for slow queries / long transactions holding connections",
            "Tune HikariCP maximum-pool-size and connection-timeout"]),
    "Kafka": ("The Kafka producer/consumer cannot reach the brokers or the topic metadata.",
              ["Check broker health and topic existence", "Verify bootstrap-servers and network/DNS",
               "Review producer delivery.timeout.ms and retries"]),
    "timeout": ("A downstream HTTP call exceeded its timeout.",
                ["Check the downstream service latency", "Add/adjust connect and read timeouts",
                 "Add a circuit breaker and retry with backoff"]),
    "NPE": ("A null value was dereferenced in application code.",
            ["Find the null field at the top app frame", "Add validation at the API boundary",
             "Add a regression test for the null case"]),
    "auth": ("A credential or token was rejected by the target service.",
             ["Verify the credential/secret is current", "Check token expiry and refresh logic",
              "Rotate the secret and redeploy"]),
    "OOM": ("The JVM ran out of heap memory.",
            ["Restart / scale out to restore service", "Capture a heap dump (-XX:+HeapDumpOnOutOfMemoryError)",
             "Fix unbounded in-memory collections; set -Xmx relative to container limit"]),
    "config": ("The application is misconfigured.",
               ["Diff the deployed config against the last good release", "Check required env vars/properties",
                "Add startup validation for config"]),
}


def _runbook_context(state: IncidentState) -> tuple[str, str]:
    docs = state.get("retrieved_docs") or []
    if not docs:
        return NO_RUNBOOK_INSTRUCTION, ""
    blocks = [f"[runbook: {d['source']}]\n{d['content']}" for d in docs]
    instruction = ("Base the fix on the runbook excerpts below when they apply, and cite each one you use "
                   "as [runbook: <source>]. If none apply, say so.")
    return instruction, "Runbook excerpts:\n\n" + "\n\n---\n\n".join(blocks)


def make_analyze_node(llm):
    structured = llm.with_structured_output(Analysis) if llm else None

    def analyze(state: IncidentState) -> dict:
        if structured is None:
            root, fix = OFFLINE_FIXES[state.get("category", "config")]
            return {"root_cause": root + " (offline template)", "proposed_fix": fix, "confidence": "low"}

        instruction, runbook_context = _runbook_context(state)
        try:
            result: Analysis = structured.invoke([
                SystemMessage(ANALYZE_SYSTEM.format(runbook_instruction=instruction)),
                HumanMessage(ANALYZE_USER.format(
                    **incident_context(state),
                    category=state["category"],
                    severity=state["severity"],
                    classification_reason=state.get("classification_reason", ""),
                    runbook_context=runbook_context,
                )),
            ])
            if result is None:
                raise ValueError("model returned no structured output")
        except Exception as e:  # noqa: BLE001
            return {"root_cause": "analysis unavailable", "proposed_fix": [], "confidence": "low",
                    "errors": [f"analyze: LLM failed: {e}"]}

        return {"root_cause": result.root_cause, "proposed_fix": result.proposed_fix,
                "confidence": result.confidence}

    return analyze
