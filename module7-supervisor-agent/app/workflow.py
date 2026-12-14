from langgraph.graph import (
    StateGraph,
    START,
    END
)

from app.state import ResearchState

from app.nodes.supervisor_node import (
    supervisor_node
)

from app.nodes.agent_nodes import (
    make_agent_node,
    make_risk_node
)

from app.nodes.validation import (
    validate_results,
    route_after_validation,
    handle_failures
)

from app.nodes.conflict_node import (
    identify_conflicts
)

from app.nodes.consolidate_node import (
    consolidate_results
)


from app.services.agent_executor import (
    AgentRunners
)


def build_workflow(
    runners: AgentRunners
):

    graph = StateGraph(ResearchState)

    # Register nodes

    graph.add_node(
        "supervisor",
        supervisor_node
    )

    graph.add_node(
        "fundamental",
        make_agent_node(
            "fundamental",
            runners.fundamental
        )
    )

    graph.add_node(
        "technical",
        make_agent_node(
            "technical",
            runners.technical
        )
    )

    graph.add_node(
        "news",
        make_agent_node(
            "news",
            runners.news
        )
    )

    graph.add_node(
        "risk",
        make_risk_node(
            runners.risk
        )
    )

    graph.add_node(
        "validate",
        validate_results
    )

    graph.add_node(
        "handle_failures",
        handle_failures
    )

    graph.add_node(
        "identify_conflicts",
        identify_conflicts
    )

    graph.add_node(
        "consolidate",
        consolidate_results
    )

    # Starting point

    graph.add_edge(
        START,
        "supervisor"
    )

    # Run independent agents in parallel

    graph.add_edge(
        "supervisor",
        "fundamental"
    )

    graph.add_edge(
        "supervisor",
        "technical"
    )

    graph.add_edge(
        "supervisor",
        "news"
    )

    # Risk waits for the three independent agents

    graph.add_edge(
        [
            "fundamental",
            "technical",
            "news"
        ],
        "risk"
    )

    # Validation

    graph.add_edge(
        "risk",
        "validate"
    )

    # Conditional routing

    graph.add_conditional_edges(

        "validate",

        route_after_validation,

        {

            "handle_failures": "handle_failures",

            "identify_conflicts": "identify_conflicts"

        }

    )

    graph.add_edge(
        "handle_failures",
        "identify_conflicts"
    )

    graph.add_edge(
        "identify_conflicts",
        "consolidate"
    )

    graph.add_edge(
        "consolidate",
        END
    )

    return graph.compile()