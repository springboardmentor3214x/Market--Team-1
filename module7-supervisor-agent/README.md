# Module 7 – Supervisor Agent

## Objective

The Supervisor Agent coordinates the four independent
analysis agents using LangGraph.

The four agents are:

1. Fundamental Analysis Agent
2. Technical Analysis Agent
3. News and Sentiment Analysis Agent
4. Risk Analysis Agent

## Workflow

1. Receive research request.
2. Initialize shared state.
3. Run Fundamental, Technical and News agents in parallel.
4. Run Risk Agent after the other three finish.
5. Validate agent outputs.
6. Handle failures and retries.
7. Identify conflicting findings.
8. Consolidate results.
9. Pass structured output to Module 8.

## Technologies

- Python
- LangGraph
- Pydantic
- FastAPI
- Pytest

## Retry policy

Maximum retries: 2.

A transient failure receives an initial attempt
and up to two additional attempts.

Invalid structures and empty outputs are flagged.

## Testing

Run:

python -m pytest -q

## API

GET /health

POST /api/research

The API requires actual agent runner functions
to be configured before research can execute.

## Module 8

Module 7 produces structured consolidated data.

Module 8 is responsible for generating the
final readable research report.