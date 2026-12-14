
from fastapi import FastAPI, HTTPException

from app.models.workflow_schemas import ResearchRequest
from app.supervisor import run_research
from app.services.marketai_adapter import create_marketai_runners


app = FastAPI(
    title="Module 7 Supervisor Agent",
    version="1.0.0"
)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "module": "module7-supervisor-agent"
    }


@app.post("/api/research")
def research(request: ResearchRequest):

    try:
        # Create runners connected to the existing
        # Fundamental, Technical, News and Risk agents.
        runners = create_marketai_runners(request)

        # Execute the LangGraph Supervisor workflow.
        result = run_research(
            request,
            runners
        )

        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"MarketAI backend configuration error: {exc}"
        )

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=(
                f"Supervisor workflow failed: "
                f"{type(exc).__name__}: {exc}"
            )
        )
