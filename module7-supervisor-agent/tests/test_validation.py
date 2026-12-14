from app.nodes.validation import (
    validate_results,
    route_after_validation
)


def test_missing_result_is_flagged():

    state = {

        "agent_status": {

            "fundamental": "completed",

            "technical": "completed",

            "news": "completed",

            "risk": "completed"

        },

        "fundamental_result": {
            "agent": "fundamental"
        },

        "technical_result": {},

        "news_result": {
            "agent": "news"
        },

        "risk_result": {
            "agent": "risk"
        }

    }

    update = validate_results(state)

    assert update["agent_status"]["technical"] == "failed"

    assert "technical" in update["validation_errors"]


def test_failed_agent_routes_to_failure_handler():

    state = {

        "agent_status": {

            "fundamental": "failed"

        }

    }

    assert (
        route_after_validation(state)
        == "handle_failures"
    )