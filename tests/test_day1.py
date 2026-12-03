"""Day 1 tests: no network, no API key.

The LLM is replaced by a fake that returns canned Pydantic objects, which also
proves the nodes depend only on `with_structured_output(...).invoke(...)`.
"""
from pathlib import Path

import pytest

from agent.graph import build_graph
from agent.nodes.parse import parse_regex
from agent.state import Analysis, Classification, ParsedEvent

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def read(name: str) -> str:
    return (SAMPLES / name).read_text()


# ---------- parse (regex) ----------

@pytest.mark.parametrize("name, service, exception, root", [
    ("01_db_pool_timeout.log", "order-service",
     "org.springframework.dao.DataAccessResourceFailureException", "java.sql.SQLTransientConnectionException"),
    ("02_npe_discount.log", "cart-service", "java.lang.NullPointerException", None),
    ("03_kafka_producer_timeout.log", "notification-service",
     "org.springframework.kafka.KafkaException", "org.apache.kafka.common.errors.TimeoutException"),
    ("04_payment_auth_401.log", "payment-service",
     "org.springframework.web.client.HttpClientErrorException$Unauthorized", None),
])
def test_regex_parses_spring_boot_logs(name, service, exception, root):
    out = parse_regex(read(name))
    assert out["service"] == service
    assert out["exception"] == exception
    assert (out["cause_chain"][-1] if out["cause_chain"] else None) == root
    assert out["stack_trace"].count("\n\tat ") >= 3 or out["stack_trace"].count("\n    at ") >= 3


def test_regex_cannot_find_service_in_k8s_log():
    out = parse_regex(read("05_oom_unstructured.log"))
    assert "service" not in out                     # -> LLM fallback
    assert out["exception"] == "java.lang.OutOfMemoryError"


# ---------- graph with a fake LLM ----------

class FakeStructured:
    def __init__(self, schema, calls):
        self.schema, self.calls = schema, calls

    def invoke(self, messages):
        self.calls.append(self.schema.__name__)
        if self.schema is ParsedEvent:
            return ParsedEvent(service="billing-service", exception="java.lang.OutOfMemoryError",
                               message="Java heap space", stack_trace="")
        if self.schema is Classification:
            return Classification(category="OOM", severity="P1", reason="heap exhausted, crash-looping")
        return Analysis(root_cause="loadAllInvoices loads every invoice into an ArrayList",
                        proposed_fix=["restart", "page the query"], confidence="high")


class FakeLLM:
    def __init__(self):
        self.calls: list[str] = []

    def with_structured_output(self, schema):
        return FakeStructured(schema, self.calls)


def test_llm_fallback_only_when_regex_incomplete():
    llm = FakeLLM()
    graph = build_graph(llm=llm)

    graph.invoke({"raw_event": read("02_npe_discount.log"), "errors": []})
    assert llm.calls == ["Classification", "Analysis"]          # regex was enough

    llm.calls.clear()
    state = graph.invoke({"raw_event": read("05_oom_unstructured.log"), "errors": []})
    assert llm.calls == ["ParsedEvent", "Classification", "Analysis"]
    assert state["parse_method"] == "llm"
    assert state["service"] == "billing-service"
    assert state["exception"] == "java.lang.OutOfMemoryError"   # regex value kept
    assert state["severity"] == "P1"


def test_offline_mode_matches_labels():
    import json
    labels = json.loads((SAMPLES / "labels.json").read_text())
    graph = build_graph(llm=None)
    for name, exp in labels.items():
        state = graph.invoke({"raw_event": read(name), "errors": []})
        assert (state["category"], state["severity"]) == (exp["category"], exp["severity"]), name


def test_garbage_input_stops_after_parse():
    state = build_graph(llm=None).invoke({"raw_event": "all good, nothing to see", "errors": []})
    assert "category" not in state
    assert state["errors"]
