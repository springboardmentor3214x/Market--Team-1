
from app.state import ResearchState


def consolidate_results(
    state: ResearchState
) -> dict:

    final_data = {

        "company_name": state.get("company_name"),

        "ticker": state.get("ticker"),

        "market": state.get("market"),

        "period": state.get("period"),

        "fundamental": state.get(
            "fundamental_result"
        ),

        "technical": state.get(
            "technical_result"
        ),

        "news": state.get(
            "news_result"
        ),

        "risk": state.get(
            "risk_result"
        ),

        "agent_status": state.get(
            "agent_status",
            {}
        ),

        "errors": state.get(
            "errors",
            {}
        ),

        "validation_errors": state.get(
            "validation_errors",
            {}
        ),

        "conflicts": state.get(
            "conflicts",
            []
        )

    }

    return {

        "final_data": final_data

    }