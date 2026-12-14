from app.state import ResearchState


def identify_conflicts(
    state: ResearchState
) -> dict:

    conflicts = []

    fundamental = (
        state.get("fundamental_result") or {}
    )

    technical = (
        state.get("technical_result") or {}
    )

    news = (
        state.get("news_result") or {}
    )

    f_view = (
        fundamental.get("view")
        or fundamental.get("assessment")
    )

    t_trend = technical.get("trend")

    if f_view and t_trend:

        weak_fundamental = (
            f_view == "weak"
            or (
                isinstance(f_view, list)
                and any(
                    "declin" in str(x).lower()
                    for x in f_view
                )
            )
        )

        positive_technical = (
            t_trend == "upward"
        )

        if weak_fundamental and positive_technical:

            conflicts.append({

                "type": "different_time_horizons_or_signals",

                "agents": [
                    "fundamental",
                    "technical"
                ],

                "finding": (
                    "Fundamental findings appear weak "
                    "while the historical technical trend is upward."
                ),

                "note": (
                    "These analyses measure different aspects "
                    "and are not necessarily factual contradictions."
                )

            })

    reported_conflicts = news.get(
        "conflicting_reports",
        []
    )

    if reported_conflicts:

        conflicts.append({

            "type": "conflicting_news_reports",

            "agents": ["news"],

            "finding": reported_conflicts,

            "note": (
                "The News Agent identified conflicting reports. "
                "Review their cited sources."
            )

        })

    return {

        "conflicts": conflicts

    }