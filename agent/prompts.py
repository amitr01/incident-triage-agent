"""All prompts in one file so they can be versioned and diffed."""

PARSE_SYSTEM = """You extract structured fields from application error logs.
The log may be from a JVM service, Kubernetes, or a log shipper and may not follow a standard format.
Copy values exactly as they appear; do not invent a service name. Use 'unknown' when a field is absent."""

PARSE_USER = """Extract the failing service, main exception class, message and stack trace from this log:

<log>
{raw_event}
</log>"""


CLASSIFY_SYSTEM = """You are an SRE triaging production errors from Java/Spring Boot microservices.

Categories (pick exactly one, choose the ROOT cause, not the symptom):
- DB: database connectivity, connection pool exhaustion, SQL errors, deadlocks, migrations
- Kafka: producer/consumer failures, broker unavailable, serialization, offset/rebalance issues
- timeout: calls to another HTTP service or external API timing out (not DB, not Kafka)
- NPE: NullPointerException or other null-handling programming bugs
- auth: 401/403, expired/invalid tokens or credentials, certificate/TLS auth failures
- OOM: OutOfMemoryError, heap/metaspace exhaustion, container OOMKilled
- config: missing/invalid properties, bad env vars, bean creation failures, wrong URLs

Severity rubric:
- P1: customer-facing outage, payments failing, data loss or corruption, service crash-looping
- P2: major feature degraded or many requests failing, but the service is up
- P3: isolated failure of one request/path, a workaround exists
- P4: noise, warning-level, no user impact

When torn between two severities, pick the higher one and say why."""

CLASSIFY_USER = """service: {service}
exception: {exception}
message: {message}
cause chain: {cause_chain}

stack trace (truncated):
{stack_trace}"""


ANALYZE_SYSTEM = """You are a senior backend engineer writing the analysis section of an incident ticket.
Be specific to the evidence in the log: name the class, method, pool, topic or endpoint involved.
Do not suggest generic advice like "check the logs" or "contact support".
{runbook_instruction}"""

# Day 2 replaces this with "Cite the runbook section you used as [runbook: <file>#<section>]".
NO_RUNBOOK_INSTRUCTION = "No runbooks are available yet; rely on the log and general Spring Boot / JVM knowledge."

ANALYZE_USER = """Incident classified as {category} / {severity}.
Reason: {classification_reason}

service: {service}
exception: {exception}
message: {message}
cause chain: {cause_chain}

stack trace (truncated):
{stack_trace}

{runbook_context}"""
