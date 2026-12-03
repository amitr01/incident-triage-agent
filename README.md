# incident-triage-agent

A Spring Boot service publishes errors to Kafka. A Python LangGraph agent consumes
them, classifies the failure and its severity, retrieves fixes from runbooks (RAG),
and files a GitHub issue after a human approves it.

> Status: **Day 1**: parse → classify → analyze, run from the command line.

```mermaid
graph TD;
  START([start]) --> parse
  parse -. exception found .-> classify
  parse -. nothing to triage .-> END([end])
  classify --> analyze --> END
```

## Setup (Day 1)

```bash
python3.11 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # then paste your key from https://aistudio.google.com/apikey
```

## Run

```bash
pytest -q                                        # 8 tests, no API key needed
python -m agent.cli samples/ --offline           # rules + templates, no API key
python -m agent.cli samples/ -v                  # Gemini: classification + root cause + fix
python -m agent.cli samples/05_oom_unstructured.log -v   # shows the LLM parse fallback
```

## Design notes

- **Deterministic first, LLM second.** `parse` tries JSON (Kafka `ErrorEvent`), then a
  regex for the Spring Boot 3 log format, and calls the LLM only when neither works.
  Regex values win over LLM values when both exist.
- **Structured output.** `classify` and `analyze` return Pydantic models
  (`Classification`, `Analysis`) with `Literal` enums, so a bad category fails validation
  instead of flowing downstream as a string.
- **Injected LLM.** `build_graph(llm=...)` takes the model as a parameter. Tests pass a
  fake LLM and the CLI's `--offline` passes `None` (rule-based classifier, which becomes
  the accuracy baseline on Day 4).
- **Errors in state.** `errors` uses an `operator.add` reducer, so any node can record a
  failure without overwriting the others, and a failed LLM call degrades to rules.
