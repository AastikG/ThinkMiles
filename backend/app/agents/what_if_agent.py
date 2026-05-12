"""
Deterministic what-if analysis agent for ThinkMiles1.

Interprets simple scenario changes from a natural-language message and reruns
the multi-card optimizer accordingly. Designed to be extensible for future
LLM-based parsing while keeping core math deterministic.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

try:
    from backend.app.services.explanation_service import generate_explanation
    from backend.app.services.multi_card_optimizer_service import optimize_multi_card
    from backend.app.services.recommendation_service import get_recommendations
except ImportError:  # pragma: no cover
    from app.services.explanation_service import generate_explanation
    from app.services.multi_card_optimizer_service import optimize_multi_card
    from app.services.recommendation_service import get_recommendations


def _recommendations_as_whatif(session: Session, *, origin: str, destination: str,
                                cabin_class: str, limit: int | None) -> list[dict]:
    """
    Fallback for when optimizer returns 0 results (e.g. no balances).
    Transforms recommendation_service rows into what-if-compatible dicts.
    """
    recs = get_recommendations(session, origin=origin, destination=destination,
                               cabin_class=cabin_class,
                               limit=limit if limit else 20)
    out = []
    for r in recs:
        pts = int(float(r.get("simulated_points_required") or 0))
        cash = float(r.get("estimated_cash_price_usd") or 0)
        cpp = (cash / pts) if pts > 0 else 0.0
        out.append({
            "origin": r["origin"], "destination": r["destination"],
            "airline_name": r.get("airline_name"),
            "airline_program": r.get("airline_program"),
            "cabin_class": r.get("cabin_class"),
            "card_program": "Any", "transfer_ratio": "varies",
            "points_required": pts, "required_source_points": pts,
            "available_points": 0, "affordable": False,
            "estimated_cash_price_usd": cash,
            "cents_per_point": round(cpp, 4),
            "seats_available": r.get("seats_available"),
            "rank_score": 0.0,
        })
    return out


ScenarioType = str  # keep flexible for future extension


class WhatIfRequest(BaseModel):
    """Request body for POST /agent/what-if."""

    message: str = Field(..., min_length=1, description="What-if scenario message")
    balances: dict[str, int] = Field(..., description="Card program -> point balance")
    origin: str = Field(..., min_length=1)
    destination: str = Field(..., min_length=1)
    cabin_class: str = Field(..., min_length=1)
    limit: int | None = Field(default=None, ge=1, le=1000)


class WhatIfResponse(BaseModel):
    """Response for POST /agent/what-if."""

    detected_scenario: dict[str, Any]
    modified_inputs: dict[str, Any]
    tools_used: list[str]
    results: Any
    explanation: Any


@dataclass(frozen=True)
class ParsedWhatIf:
    scenario_types: list[ScenarioType]
    use_only_card: str | None = None
    cabin_override: str | None = None
    objective: str | None = None  # "lowest_points" | "best_value"
    affordable_only: bool = False
    compare_cards: tuple[str, str] | None = None


_CABIN_SYNONYMS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bpremium\s+economy\b", re.IGNORECASE), "premium_economy"),
    (re.compile(r"\beconomy\b", re.IGNORECASE), "economy"),
    (re.compile(r"\bbusiness\b", re.IGNORECASE), "business"),
    (re.compile(r"\bfirst\b", re.IGNORECASE), "first"),
]


def _normalize_message(message: str) -> str:
    return (message or "").strip().lower()


def _parse_use_only_card(message: str) -> str | None:
    msg = _normalize_message(message)
    for card in ["amex", "chase", "citi"]:
        canonical = "Amex" if card == "amex" else card.title()
        if (
            f"use only {card}" in msg
            or f"only {card}" in msg
            or f"just {card}" in msg
            or f"{card} only" in msg
            or f"using only {card}" in msg
            or f"switch to {card}" in msg
            or f"with only {card}" in msg
            or f"using {card}" in msg
            or f"with {card}" in msg
        ):
            return canonical
    return None


def _parse_cabin_override(message: str) -> str | None:
    for pat, cabin in _CABIN_SYNONYMS:
        if pat.search(message or ""):
            return cabin
    return None


def _parse_objective(message: str) -> str | None:
    msg = _normalize_message(message)
    if "lowest points" in msg:
        return "lowest_points"
    if "best value" in msg:
        return "best_value"
    return None


def _parse_affordable_only(message: str) -> bool:
    return "affordable only" in _normalize_message(message)


def _parse_compare_cards(message: str) -> tuple[str, str] | None:
    msg = _normalize_message(message)
    pairs = [
        ("Amex", "Chase"),
        ("Chase", "Citi"),
        ("Amex", "Citi"),
    ]
    connectors = ["vs", "versus", "and", "or", "against"]
    for a, b in pairs:
        al, bl = a.lower(), b.lower()
        for conn in connectors:
            if f"{al} {conn} {bl}" in msg:
                return (a, b)
            if f"{bl} {conn} {al}" in msg:
                return (b, a)
    return None


def parse_what_if(message: str) -> ParsedWhatIf:
    """
    Parse scenario changes from the message.

    Supported scenario types:
    - use_only_card
    - change_cabin
    - objective_switch
    - affordable_only
    - compare_cards
    """
    types: list[str] = []

    use_only = _parse_use_only_card(message)
    if use_only:
        types.append("use_only_card")

    cabin = _parse_cabin_override(message)
    if cabin:
        types.append("change_cabin")

    objective = _parse_objective(message)
    if objective:
        types.append("objective_switch")

    affordable_only = _parse_affordable_only(message)
    if affordable_only:
        types.append("affordable_only")

    compare = _parse_compare_cards(message)
    if compare:
        types.append("compare_cards")

    return ParsedWhatIf(
        scenario_types=types,
        use_only_card=use_only,
        cabin_override=cabin,
        objective=objective,
        affordable_only=affordable_only,
        compare_cards=compare,
    )


def _apply_use_only_card(balances: dict[str, int], *, only_card: str) -> dict[str, int]:
    """Set balances for non-matching cards to 0 (case-insensitive match by key)."""
    only_lower = (only_card or "").strip().lower()
    out: dict[str, int] = {}
    for k, v in (balances or {}).items():
        out[k] = int(v or 0) if k.strip().lower() == only_lower else 0
    return out


def _post_process_results(
    results: list[dict[str, Any]],
    *,
    objective: str | None,
    affordable_only: bool,
) -> list[dict[str, Any]]:
    out = list(results or [])
    if affordable_only:
        out = [r for r in out if r.get("affordable") is True]
    if objective == "lowest_points":
        out.sort(key=lambda r: (r.get("required_source_points") or 0, -(r.get("cents_per_point") or 0.0)))
    elif objective == "best_value":
        out.sort(key=lambda r: (-(r.get("cents_per_point") or 0.0), r.get("required_source_points") or 0))
    return out


def run_what_if(
    session: Session,
    *,
    message: str,
    balances: dict[str, int],
    origin: str,
    destination: str,
    cabin_class: str,
    limit: int | None = None,
) -> dict[str, Any]:
    parsed = parse_what_if(message)
    tools_used: list[str] = ["optimize_multi_card", "explain_optimization"]

    cabin_effective = parsed.cabin_override or cabin_class

    if parsed.compare_cards:
        a, b = parsed.compare_cards
        bal_a = _apply_use_only_card(balances, only_card=a)
        bal_b = _apply_use_only_card(balances, only_card=b)

        res_a = optimize_multi_card(
            session,
            origin=origin,
            destination=destination,
            cabin_class=cabin_effective,
            balances=bal_a,
            limit=limit,
        )
        res_b = optimize_multi_card(
            session,
            origin=origin,
            destination=destination,
            cabin_class=cabin_effective,
            balances=bal_b,
            limit=limit,
        )

        res_a = _post_process_results(res_a, objective=parsed.objective, affordable_only=parsed.affordable_only)
        res_b = _post_process_results(res_b, objective=parsed.objective, affordable_only=parsed.affordable_only)

        exp_a = generate_explanation(results=res_a, user_request=message, balances=bal_a, mode="template")
        exp_b = generate_explanation(results=res_b, user_request=message, balances=bal_b, mode="template")
        exp_a_d = exp_a.model_dump() if hasattr(exp_a, "model_dump") else exp_a.dict()
        exp_b_d = exp_b.model_dump() if hasattr(exp_b, "model_dump") else exp_b.dict()

        top_a = res_a[0] if res_a else None
        top_b = res_b[0] if res_b else None
        comparison = {
            "card_a": a,
            "card_b": b,
            "top_a": top_a,
            "top_b": top_b,
            "notes": "Compared two what-if optimizations by restricting balances to each card program.",
        }

        return {
            "detected_scenario": {
                "types": parsed.scenario_types,
                "compare_cards": {"card_a": a, "card_b": b},
                "cabin_override": parsed.cabin_override,
                "objective": parsed.objective,
                "affordable_only": parsed.affordable_only,
            },
            "modified_inputs": {
                "origin": origin,
                "destination": destination,
                "cabin_class": cabin_effective,
                "balances_card_a": bal_a,
                "balances_card_b": bal_b,
                "limit": limit,
            },
            "tools_used": tools_used + ["optimize_multi_card", "explain_optimization"],
            "results": {"card_a": res_a, "card_b": res_b, "comparison": comparison},
            "explanation": {"card_a": exp_a_d, "card_b": exp_b_d},
        }

    balances_effective = balances
    if parsed.use_only_card:
        balances_effective = _apply_use_only_card(balances, only_card=parsed.use_only_card)

    results = optimize_multi_card(
        session,
        origin=origin,
        destination=destination,
        cabin_class=cabin_effective,
        balances=balances_effective,
        limit=limit,
    )
    results = _post_process_results(results, objective=parsed.objective, affordable_only=parsed.affordable_only)

    # No results from optimizer (likely no balances) — fall back to recommendation search
    if not results:
        results = _recommendations_as_whatif(
            session, origin=origin, destination=destination,
            cabin_class=cabin_effective, limit=limit,
        )

    explanation = generate_explanation(results=results, user_request=message, balances=balances_effective, mode="template")
    explanation_d = explanation.model_dump() if hasattr(explanation, "model_dump") else explanation.dict()

    return {
        "detected_scenario": {
            "types": parsed.scenario_types,
            "use_only_card": parsed.use_only_card,
            "cabin_override": parsed.cabin_override,
            "objective": parsed.objective,
            "affordable_only": parsed.affordable_only,
        },
        "modified_inputs": {
            "origin": origin,
            "destination": destination,
            "cabin_class": cabin_effective,
            "balances": balances_effective,
            "limit": limit,
        },
        "tools_used": tools_used,
        "results": results,
        "explanation": explanation_d,
    }

