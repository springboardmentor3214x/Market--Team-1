
from typing import Any, Callable

from pydantic import BaseModel, ValidationError

from app.state import ResearchState


MAX_RETRIES = 2


RESULT_KEYS = {
    "fundamental": "fundamental_result",
    "technical": "technical_result",
    "news": "news_result",
    "risk": "risk_result"
}


def _to_plain(value: Any) -> dict:
    """Convert supported agent outputs into dictionaries."""

    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")

    elif hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")

    if not isinstance(value, dict):
        raise TypeError(
            f"Unsupported output type: {type(value).__name__}"
        )

    return value


def make_agent_node(
    name: str,
    runner: Callable
):

    if name not in RESULT_KEYS:
        raise ValueError(f"Unknown agent: {name}")

    result_key = RESULT_KEYS[name]

    def node(state: ResearchState) -> dict:

        attempts = state.get(
            "retry_count", {}
        ).get(name, 0)

        while attempts <= MAX_RETRIES:

            try:

                raw = runner(
                    state.get("agent_inputs", {})
                )

                result = _to_plain(raw)

                if not result:
                    raise ValueError(
                        "Agent returned empty output"
                    )

                reported_status = result.get(
                    "status",
                    "success"
                )

                if reported_status not in (
                    "success",
                    "partial",
                    "failed"
                ):
                    raise ValueError(
                        "Invalid agent status"
                    )

                if reported_status == "failed":
                    raise RuntimeError(
                        result.get("summary")
                        or "Agent reported failure"
                    )

                final_status = (
                    "partial"
                    if reported_status == "partial"
                    else "completed"
                )

                # Return only this agent's updates.
                # Do not return the entire shared dictionaries.
                return {
                    result_key: result,

                    "agent_status": {
                        name: final_status
                    },

                    # None clears a previous error after recovery.
                    "errors": {
                        name: None
                    },

                    "retry_count": {
                        name: attempts
                    }
                }

            except (
                ValueError,
                TypeError,
                ValidationError
            ) as exc:

                return {
                    "agent_status": {
                        name: "failed"
                    },

                    "errors": {
                        name: f"{type(exc).__name__}: {exc}"
                    },

                    "retry_count": {
                        name: attempts
                    }
                }

            except Exception as exc:

                error_message = (
                    f"{type(exc).__name__}: {exc}"
                )

                if attempts >= MAX_RETRIES:

                    return {
                        "agent_status": {
                            name: "unavailable"
                        },

                        "errors": {
                            name: error_message
                        },

                        "retry_count": {
                            name: attempts
                        }
                    }

                attempts += 1

        return {
            "agent_status": {
                name: "unavailable"
            },

            "errors": {
                name: "Maximum retries exceeded"
            },

            "retry_count": {
                name: attempts
            }
        }

    return node


def make_risk_node(runner: Callable):

    def node(state: ResearchState) -> dict:

        enriched = dict(
            state.get("agent_inputs", {})
        )

        enriched["fundamental_result"] = (
            state.get("fundamental_result")
        )

        enriched["technical_result"] = (
            state.get("technical_result")
        )

        enriched["news_result"] = (
            state.get("news_result")
        )

        risk_agent = make_agent_node(
            "risk",
            runner
        )

        return risk_agent({
            **state,
            "agent_inputs": enriched
        })

    return node
