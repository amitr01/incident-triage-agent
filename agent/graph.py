"""Graph wiring.

Day 1:  START -> parse -> classify -> analyze -> END
Day 2 adds: retrieve (before analyze), severity routing, draft_issue,
            human_approval (interrupt), create_issue, summary + SQLite checkpointer.
Day 4 adds: dedupe (after parse).
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from agent.config import get_llm
from agent.nodes.analyze import make_analyze_node
from agent.nodes.classify import make_classify_node
from agent.nodes.parse import make_parse_node
from agent.state import IncidentState

_NO_LLM = object()


def after_parse(state: IncidentState) -> str:
    """Nothing to classify if we couldn't find an exception at all."""
    return "classify" if state.get("exception") not in (None, "", "unknown") else END


def build_graph(llm=_NO_LLM, checkpointer=None):
    """llm: a LangChain chat model, None for offline mode, or omitted to read .env.

    Injecting the model (instead of importing a global) is what lets tests pass
    a fake LLM and lets the CLI run offline.
    """
    if llm is _NO_LLM:
        llm = get_llm()

    g = StateGraph(IncidentState)
    g.add_node("parse", make_parse_node(llm))
    g.add_node("classify", make_classify_node(llm))
    g.add_node("analyze", make_analyze_node(llm))

    g.add_edge(START, "parse")
    g.add_conditional_edges("parse", after_parse, ["classify", END])
    g.add_edge("classify", "analyze")
    g.add_edge("analyze", END)

    return g.compile(checkpointer=checkpointer)
