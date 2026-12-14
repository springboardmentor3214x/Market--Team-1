from app.state import ResearchState


AGENTS = (
    "fundamental",
    "technical",
    "news",
    "risk"
)


def supervisor_node(state: ResearchState) -> dict:

    """
    Initializes the Supervisor workflow.

    Sets the initial status of all four agents
    and prepares the shared state.
    """

    return {

        "agent_status": {
            agent: "pending"
            for agent in AGENTS
        },

        "errors": {},

        "retry_count": {
            agent: 0
            for agent in AGENTS
        },

        "validation_errors": {},

        "fundamental_result": None,
        "technical_result": None,
        "news_result": None,
        "risk_result": None,

        "conflicts": [],

        "final_data": {}
    }