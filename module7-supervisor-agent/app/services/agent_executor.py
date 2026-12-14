from dataclasses import dataclass
from typing import Any, Callable


AgentCallable = Callable[
    [dict[str, Any]],
    Any
]


@dataclass
class AgentRunners:

    fundamental: AgentCallable

    technical: AgentCallable

    news: AgentCallable

    risk: AgentCallable


    def as_dict(self):

        return {

            "fundamental": self.fundamental,

            "technical": self.technical,

            "news": self.news,

            "risk": self.risk

        }