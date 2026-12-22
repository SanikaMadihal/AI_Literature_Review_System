# ADR 0005: Celery for Async Tasks

## Context
PDF parsing, embedding, external metadata retrieval, analysis, and review generation can take long enough that running them in an API request would delay the response. Dispatching this work to a worker process separates task execution from the FastAPI request process.

## Decision
We use Celery with Redis as both broker and result backend. API routes dispatch task messages, and the worker loads the ingestion, embedding, analysis, and review task modules. The Compose configuration runs a separate worker container. The current Celery configuration uses the default queue; it does not define custom queue routing or task-level retry policies.

## Consequences
- Routes that enqueue work can return a job identifier before the task finishes; clients can poll the job-status endpoint for task state. This does not guarantee successful or exactly-once execution.
- Redis and a running Celery worker are additional service dependencies, and task state is retained according to the configured result expiry.
- Retries, dedicated queue routing, stronger delivery guarantees, and associated operational monitoring are possible future improvements; they are not configured by this decision's current implementation.
