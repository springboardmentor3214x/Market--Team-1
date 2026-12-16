# Supervisor Agent and orchestration (Module 7)

Code: `backend/app/orchestration/` (`graph.py` the LangGraph workflow, `validation.py` output checks, `tools.py` what the agents are called with, `models.py` results).
The API endpoint `POST /research` now runs this workflow. The Supervisor is the only thing that calls the agents; each agent stays in its own module.

## Workflow (generated from the real graph)
```mermaid
graph TD;
	__start__([<p>__start__</p>]):::first
	plan(plan)
	collect_data(collect_data)
	supervisor(supervisor)
	fundamental(fundamental)
	technical(technical)
	news(news)
	risk(risk)
	check(check)
	conflicts(conflicts)
	finalize(finalize)
	__end__([<p>__end__</p>]):::last
	__start__ --> plan;
	check --> supervisor;
	collect_data -.-> finalize;
	collect_data -.-> supervisor;
	conflicts --> finalize;
	fundamental --> check;
	news --> check;
	plan -.-> collect_data;
	plan -.-> finalize;
	risk --> check;
	supervisor -.-> conflicts;
	supervisor -.-> fundamental;
	supervisor -.-> news;
	supervisor -.-> risk;
	supervisor -.-> technical;
	technical --> check;
	finalize --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

| Node | Job |
|---|---|
| plan | Checks the request, picks the agents, adds dependencies (Risk needs Fundamental, Technical and News) and fixes the order |
| collect_data | Gets prices, profile and statements (Module 2). Company not found stops the run; provider errors are retried |
| supervisor | Decides who goes next, or retry, or finish. It does no analysis itself |
| fundamental / technical / news / risk | One node per agent. Risk runs last, after every other agent has a final state |
| check | Validates the result before it is accepted (structure, required content, source links) |
| conflicts | Collects disagreements between agents |
| finalize | Builds the final run record, warnings, limitations and sources |

## Shared state
The graph passes one state object: request, plan, market data package, accepted outputs, per-agent info (attempts, state, errors, validation issues, time),
conflicts and a step-by-step trace. Nodes return updates; the trace is append-only.

## Errors, validation and retries
* Retries are bounded: 1 attempt + 2 retries (`max_retries`) for the data collection and for each agent.
* Retried: provider outages, exceptions, and a News result that failed because its providers failed. Not retried: analysis that has no data (the same data gives the same answer).
* An output is rejected (state `invalid`) if it has the wrong type or structure, the wrong agent label, an empty explanation, missing required content, or a news item without title or link. A rejected output is never passed on.
* After the last attempt the agent is marked `unavailable` or `error` and the run continues with the others. Nothing is generated to fill the gap, and a warning says what is missing.
* Run status: `completed` (every planned agent usable), `partial` (some usable), `failed` (data failure or nothing usable).

## Conflicts
The Risk agent's cross-agent conflicts are kept. If the Risk agent is unavailable the Supervisor runs the same comparison itself and says so (`detected_by`).

## Hand-off to Module 8
`GET /research/{id}/report-input` returns only usable analyses, the list of unavailable ones, conflicts, warnings, limitations, sources and company context.
`GET /research/workflow/diagram` returns the diagram above as Mermaid text.

## Tests
`tests/test_supervisor.py` (14 tests): two different companies, order of execution, retry then success, bounded permanent failure, agent exception, invalid output, wrong type,
company not found, provider outage, dependency rule, selected agents only, conflicts preserved (also when Risk is down), empty request.
