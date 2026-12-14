from app.state import ResearchState


REQUIRED_RESULT_KEYS = {

    "fundamental": "fundamental_result",

    "technical": "technical_result",

    "news": "news_result",

    "risk": "risk_result"

}


def validate_results(
    state: ResearchState
) -> dict:

    statuses = dict(
        state.get("agent_status", {})
    )

    errors = dict(
        state.get("validation_errors", {})
    )

    for name, key in REQUIRED_RESULT_KEYS.items():

        result = state.get(key)

        if statuses.get(name) in (
            "completed",
            "partial"
        ):

            if not isinstance(result, dict) or not result:

                errors[name] = (
                    "Expected a non-empty dictionary output."
                )

                statuses[name] = "failed"

    return {

        "agent_status": statuses,

        "validation_errors": errors

    }


def route_after_validation(
    state: ResearchState
) -> str:

    statuses = state.get("agent_status", {})

    for name in REQUIRED_RESULT_KEYS:

        if statuses.get(name) not in (
            "completed",
            "partial"
        ):

            return "handle_failures"

    return "identify_conflicts"


def handle_failures(
    state: ResearchState
) -> dict:

    statuses = dict(
        state.get("agent_status", {})
    )

    for name in REQUIRED_RESULT_KEYS:

        if statuses.get(name) not in (
            "completed",
            "partial"
        ):

            statuses[name] = "unavailable"

    return {

        "agent_status": statuses

    }