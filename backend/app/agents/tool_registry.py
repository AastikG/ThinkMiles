"""
Tool registry for ThinkMiles1's orchestrator.

This file defines the supported internal tool actions and thin wrappers around
existing deterministic services. The orchestrator can call these tools by name.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Literal

from sqlalchemy.orm import Session

try:
    from backend.app.ingestion.seed_loader import TransferPartner
    from backend.app.services.explanation_service import generate_explanation
    from backend.app.services.multi_card_optimizer_service import optimize_multi_card
    from backend.app.services.recommendation_service import get_recommendations
except ImportError:  # pragma: no cover
    from app.ingestion.seed_loader import TransferPartner
    from app.services.explanation_service import generate_explanation
    from app.services.multi_card_optimizer_service import optimize_multi_card
    from app.services.recommendation_service import get_recommendations


ToolAction = Literal[
    "recommend_awards",
    "optimize_multi_card",
    "explain_optimization",
    "get_transfer_partners",
    "lookup_program_rules",
]


@dataclass(frozen=True)
class ToolSpec:
    name: ToolAction
    description: str


def list_supported_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="recommend_awards",
            description="Recommend award options for a route + cabin (no balances).",
        ),
        ToolSpec(
            name="optimize_multi_card",
            description="Optimize award options across multiple card balances for a route + cabin.",
        ),
        ToolSpec(
            name="explain_optimization",
            description="Explain optimization results with structured natural language.",
        ),
        ToolSpec(
            name="get_transfer_partners",
            description="List transfer partners (card_program -> airline program mappings).",
        ),
        ToolSpec(
            name="lookup_program_rules",
            description="Placeholder: lookup program rules/policies (future RAG).",
        ),
    ]


def tool_recommend_awards(
    session: Session,
    *,
    origin: str,
    destination: str,
    cabin_class: str,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    return get_recommendations(
        session,
        origin=origin,
        destination=destination,
        cabin_class=cabin_class,
        limit=limit or 20,
    )


def tool_optimize_multi_card(
    session: Session,
    *,
    origin: str,
    destination: str,
    cabin_class: str,
    balances: dict[str, int],
    limit: int | None = None,
) -> list[dict[str, Any]]:
    return optimize_multi_card(
        session,
        origin=origin,
        destination=destination,
        cabin_class=cabin_class,
        balances=balances,
        limit=limit,
    )


def tool_explain_optimization(
    *,
    user_request: str,
    optimization_results: list[dict[str, Any]],
    balances: dict[str, int] | None = None,
    mode: str = "template",
) -> dict[str, Any]:
    explanation = generate_explanation(
        results=optimization_results,
        user_request=user_request,
        balances=balances,
        mode=mode,  # type: ignore[arg-type]
    )
    return explanation.model_dump() if hasattr(explanation, "model_dump") else explanation.dict()


def tool_get_transfer_partners(session: Session, *, limit: int | None = None) -> list[dict[str, Any]]:
    rows = session.query(TransferPartner).limit(limit or 100).all()
    return [{c.key: getattr(r, c.key) for c in r.__table__.columns} for r in rows]


def tool_lookup_program_rules(*, message: str) -> dict[str, Any]:
    # Placeholder only (future: retrieval + program rules / policy knowledge).
    return {
        "status": "not_implemented",
        "message": "Program rules lookup is not implemented yet. This is a placeholder for future RAG.",
        "query": message,
    }


ToolFn = Callable[..., Any]


def get_tool_function(action: ToolAction) -> ToolFn:
    registry: dict[ToolAction, ToolFn] = {
        "recommend_awards": tool_recommend_awards,
        "optimize_multi_card": tool_optimize_multi_card,
        "explain_optimization": tool_explain_optimization,
        "get_transfer_partners": tool_get_transfer_partners,
        "lookup_program_rules": tool_lookup_program_rules,
    }
    return registry[action]

