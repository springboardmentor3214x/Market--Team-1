
from typing import Any

from app.models.workflow_schemas import ResearchRequest
from app.services.agent_executor import AgentRunners
from app.workflow import build_workflow


def run_research(
    request: ResearchRequest | dict[str, Any],
    runners: AgentRunners
) -> dict[str, Any]:

    # Validate the research request
    if isinstance(request, ResearchRequest):
        payload = request.model_dump()
    else:
        payload = ResearchRequest.model_validate(
            request
        ).model_dump()

    payload["agent_inputs"] = {}

    # Build and execute the LangGraph workflow
    graph = build_workflow(runners)

    result = graph.invoke(payload)

    # Preserve the complete workflow state
    response = dict(result)

    # Provide convenient result aliases
    response["fundamental"] = result.get(
        "fundamental_result"
    )

    response["technical"] = result.get(
        "technical_result"
    )

    response["news"] = result.get(
        "news_result"
    )

    response["risk"] = result.get(
        "risk_result"
    )

    # Always preserve final_data in the response
    response["final_data"] = result.get(
        "final_data",
        {}
    )

    return response
