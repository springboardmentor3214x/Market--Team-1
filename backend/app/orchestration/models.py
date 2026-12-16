from dataclasses import dataclass, field
from typing import Any, Literal
from pydantic import BaseModel

AgentState = Literal["pending", "retry", "ok", "partial", "unavailable", "invalid", "error"]


class AgentRun(BaseModel):
    agent: str
    state: AgentState
    attempts: int
    max_attempts: int
    errors: list[str] = []
    validation_issues: list[str] = []
    duration_s: float = 0.0
    added_by_dependency: bool = False


class SupervisorResult(BaseModel):
    """What the Supervisor reports about one research run (stored with the task and handed to Module 8)."""
    status: Literal["completed", "partial", "failed"]
    query: str
    market: str
    period: str
    symbol: str | None = None
    plan: list[str] = []
    plan_notes: list[str] = []
    agent_runs: list[AgentRun] = []
    conflicts: list[dict] = []
    warnings: list[str] = []
    limitations: dict[str, list[str]] = {}
    trace: list[dict] = []
    failure: dict | None = None
    max_retries: int = 2
    started_at: str = ""
    finished_at: str = ""
    duration_s: float = 0.0
    framework: str = "LangGraph"


@dataclass
class Run:
    supervisor: SupervisorResult
    pkg: dict | None = None
    outputs: dict[str, Any] = field(default_factory=dict)
    sources: list[dict] = field(default_factory=list)

    def report_input(self) -> dict:
        """Validated hand-off for the Module 8 report generator: only usable outputs, plus warnings and sources."""
        usable = {k: v.model_dump(mode="json") for k, v in self.outputs.items()
                  if next((r.state for r in self.supervisor.agent_runs if r.agent == k), "") in ("ok", "partial")}
        return {"symbol": self.supervisor.symbol, "profile": (self.pkg or {}).get("profile"),
                "data_source": (self.pkg or {}).get("source"), "analyses": usable,
                "unavailable": [r.agent for r in self.supervisor.agent_runs if r.state not in ("ok", "partial")],
                "conflicts": self.supervisor.conflicts, "warnings": self.supervisor.warnings,
                "limitations": self.supervisor.limitations, "sources": self.sources}
