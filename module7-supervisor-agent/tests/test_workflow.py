
from app.models.workflow_schemas import ResearchRequest

from app.services.agent_executor import AgentRunners

from app.supervisor import run_research


def success(agent, **extra):
    return {
        "agent": agent,
        "status": "success",
        "summary": f"{agent} completed",
        **extra
    }


def test_all_agents_complete():

    runners = AgentRunners(
        fundamental=lambda data: success(
            "fundamental",
            view="mixed"
        ),

        technical=lambda data: success(
            "technical",
            trend="upward"
        ),

        news=lambda data: success(
            "news",
            net_sentiment="positive"
        ),

        risk=lambda data: success(
            "risk",
            risk_level="moderate"
        )
    )

    result = run_research(
        ResearchRequest(
            company_name="Infosys",
            ticker="INFY",
            market="NSE",
            period="1y"
        ),
        runners
    )

    assert result["ticker"] == "INFY"

    assert set(
        result["agent_status"].values()
    ) == {"completed"}

    assert result["fundamental"]["agent"] == "fundamental"
    assert result["technical"]["agent"] == "technical"
    assert result["news"]["agent"] == "news"
    assert result["risk"]["agent"] == "risk"

    assert result["final_data"] is not None


def test_temporary_failure_retries_and_recovers():

    calls = {"news": 0}

    def news(data):

        calls["news"] += 1

        if calls["news"] == 1:
            raise RuntimeError(
                "temporary network issue"
            )

        return success("news")

    runners = AgentRunners(
        fundamental=lambda data: success("fundamental"),
        technical=lambda data: success("technical"),
        news=news,
        risk=lambda data: success("risk")
    )

    result = run_research(
        {
            "company_name": "Infosys",
            "ticker": "INFY",
            "market": "NSE",
            "period": "1y"
        },
        runners
    )

    assert calls["news"] == 2

    assert result["agent_status"]["news"] == "completed"

    assert result["news"]["agent"] == "news"


def test_repeated_failure_is_unavailable():

    calls = {"news": 0}

    def news(data):

        calls["news"] += 1

        raise RuntimeError(
            "provider unavailable"
        )

    runners = AgentRunners(
        fundamental=lambda data: success("fundamental"),
        technical=lambda data: success("technical"),
        news=news,
        risk=lambda data: success("risk")
    )

    result = run_research(
        {
            "company_name": "Infosys",
            "ticker": "INFY",
            "market": "NSE",
            "period": "1y"
        },
        runners
    )

    assert calls["news"] == 3

    assert result["agent_status"]["news"] == "unavailable"

    assert result["news"] is None

    assert result["fundamental"] is not None
    assert result["technical"] is not None
    assert result["risk"] is not None

    assert result["final_data"] is not None
