"""
AI-powered explanation layer for ThinkMiles1 multi-card optimizer results.

Supports deterministic template-based explanations and a placeholder for a future
LLM-based explanation agent. Kept modular for easy upgrade.
"""

from typing import Any, Literal

from pydantic import BaseModel, Field

try:
    # Pydantic v2
    from pydantic import ConfigDict
except Exception:  # pragma: no cover
    ConfigDict = None  # type: ignore[assignment]

# Mode: "template" = deterministic templates; "llm" = placeholder for future LLM agent.
ExplanationMode = Literal["template", "llm"]


# -----------------------------------------------------------------------------
# Request / Response schemas
# -----------------------------------------------------------------------------


class ExplainOptimizationRequest(BaseModel):
    """Request body for POST /explain-optimization."""

    user_request: str = Field(
        ...,
        description="User's original request or question",
        examples=["Find me the best way to book JFK to LHR in business using my card points."],
    )
    optimization_results: list[dict[str, Any]] = Field(
        ...,
        description="List of optimizer result objects (e.g. from /optimize-multi-card)",
        examples=[
            [
                {
                    "origin": "JFK",
                    "destination": "LHR",
                    "airline_name": "British Airways",
                    "airline_program": "British Airways Avios",
                    "cabin_class": "business",
                    "card_program": "Amex",
                    "transfer_ratio": "1:1",
                    "points_required": 60000,
                    "required_source_points": 60000,
                    "available_points": 70000,
                    "affordable": True,
                    "estimated_cash_price_usd": 3200.0,
                    "cents_per_point": 0.0533,
                    "seats_available": 2,
                    "rank_score": 132.45,
                },
                {
                    "origin": "JFK",
                    "destination": "LHR",
                    "airline_name": "Virgin Atlantic",
                    "airline_program": "Virgin Atlantic Flying Club",
                    "cabin_class": "business",
                    "card_program": "Chase",
                    "transfer_ratio": "1:1",
                    "points_required": 65000,
                    "required_source_points": 65000,
                    "available_points": 40000,
                    "affordable": False,
                    "estimated_cash_price_usd": 3100.0,
                    "cents_per_point": 0.0477,
                    "seats_available": 1,
                    "rank_score": 41.9,
                },
            ]
        ],
    )
    balances: dict[str, int] | None = Field(
        default=None,
        description="Optional card program -> point balance for context",
        examples=[{"Amex": 70000, "Chase": 40000, "Citi": 20000}],
    )
    mode: ExplanationMode = Field(
        default="template",
        description="Explanation mode: 'template' (deterministic) or 'llm' (placeholder)",
    )

    # Make Swagger show a realistic full request body example.
    if ConfigDict is not None:  # Pydantic v2
        model_config = ConfigDict(
            json_schema_extra={
                "example": {
                    "user_request": "Find me the best way to book JFK to LHR in business using my card points.",
                    "optimization_results": [
                        {
                            "origin": "JFK",
                            "destination": "LHR",
                            "airline_name": "British Airways",
                            "airline_program": "British Airways Avios",
                            "cabin_class": "business",
                            "card_program": "Amex",
                            "transfer_ratio": "1:1",
                            "points_required": 60000,
                            "required_source_points": 60000,
                            "available_points": 70000,
                            "affordable": True,
                            "estimated_cash_price_usd": 3200.0,
                            "cents_per_point": 0.0533,
                            "seats_available": 2,
                            "rank_score": 132.45,
                        }
                    ],
                    "balances": {"Amex": 70000, "Chase": 40000, "Citi": 20000},
                    "mode": "template",
                }
            }
        )
    else:  # Pydantic v1 fallback
        class Config:  # noqa: D106
            schema_extra = {
                "example": {
                    "user_request": "Find me the best way to book JFK to LHR in business using my card points.",
                    "optimization_results": [
                        {
                            "origin": "JFK",
                            "destination": "LHR",
                            "airline_name": "British Airways",
                            "airline_program": "British Airways Avios",
                            "cabin_class": "business",
                            "card_program": "Amex",
                            "transfer_ratio": "1:1",
                            "points_required": 60000,
                            "required_source_points": 60000,
                            "available_points": 70000,
                            "affordable": True,
                            "estimated_cash_price_usd": 3200.0,
                            "cents_per_point": 0.0533,
                            "seats_available": 2,
                            "rank_score": 132.45,
                        }
                    ],
                    "balances": {"Amex": 70000, "Chase": 40000, "Citi": 20000},
                    "mode": "template",
                }
            }


class ExplainOptimizationResponse(BaseModel):
    """Structured natural-language explanation response."""

    best_option_summary: str
    why_it_was_chosen: str
    backup_option: str
    tradeoffs: str
    transfer_path_summary: str


# -----------------------------------------------------------------------------
# Deterministic template-based explanation
# -----------------------------------------------------------------------------


def _get_top_options(results: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return (best, second_best). Results are assumed sorted by affordable desc, rank_score desc."""
    if not results:
        return None, None
    best = results[0]
    second = results[1] if len(results) > 1 else None
    return best, second


def _fmt_option(opt: dict[str, Any]) -> str:
    """Short label for an option: card_program + airline_program."""
    card = opt.get("card_program") or "Unknown card"
    airline = opt.get("airline_program") or opt.get("airline_name") or "unknown airline"
    return f"{card} → {airline}"


def _fmt_cash(estimated_cash_price_usd: Any) -> str:
    if estimated_cash_price_usd is None:
        return "N/A"
    try:
        return f"${float(estimated_cash_price_usd):,.0f}"
    except (TypeError, ValueError):
        return "N/A"


def _explain_deterministic(
    results: list[dict[str, Any]],
    user_request: str,
    balances: dict[str, int] | None,
) -> ExplainOptimizationResponse:
    """
    Build a structured explanation using templates.
    Chooses top affordable option if any; otherwise top overall, and explains insufficiency.
    Compares with second-best when available; mentions card_program, airline_program,
    required_source_points, available_points, affordability, estimated_cash_price_usd, cents_per_point.
    """
    best, second = _get_top_options(results)

    if not best:
        return ExplainOptimizationResponse(
            best_option_summary="No optimization results were provided.",
            why_it_was_chosen="There are no options to explain.",
            backup_option="None.",
            tradeoffs="N/A",
            transfer_path_summary="N/A",
        )

    card = best.get("card_program") or "Unknown"
    airline = best.get("airline_program") or best.get("airline_name") or "unknown"
    origin = best.get("origin") or "?"
    destination = best.get("destination") or "?"
    cabin = best.get("cabin_class") or "?"
    req_pts = best.get("required_source_points") or 0
    avail_pts = best.get("available_points") or 0
    affordable = best.get("affordable", False)
    cash = best.get("estimated_cash_price_usd")
    cpp = best.get("cents_per_point") or 0.0
    ratio = best.get("transfer_ratio") or "1:1"

    # cents_per_point is stored as dollars/point; multiply by 100 for display in ¢
    cpp_display = cpp * 100

    # Best option summary
    if affordable:
        best_option_summary = (
            f"The best option is {_fmt_option(best)}: {origin}–{destination} in {cabin}. "
            f"It requires {req_pts:,} points from your {card} balance (you have {avail_pts:,}). "
            f"Estimated cash value {_fmt_cash(cash)}; value is {cpp_display:.2f}¢ per point."
        )
    else:
        best_option_summary = (
            f"The top-ranked option is {_fmt_option(best)}: {origin}–{destination} in {cabin}, "
            f"but your current balances are insufficient. It requires {req_pts:,} points from {card} "
            f"(you have {avail_pts:,}). Estimated cash value {_fmt_cash(cash)}; {cpp_display:.2f}¢ per point."
        )

    # Why it was chosen
    if affordable:
        why_it_was_chosen = (
            f"It was chosen because it is affordable (required {req_pts:,} pts ≤ your {avail_pts:,} pts), "
            f"has the best rank score among affordable options, and offers strong value at {cpp_display:.2f}¢ per point "
            f"with transfer ratio {ratio}."
        )
    else:
        gap = max(0, req_pts - avail_pts)
        why_it_was_chosen = (
            f"No option was fully affordable with your current balances. This is the top-ranked overall. "
            f"You need {req_pts:,} pts from {card} but only have {avail_pts:,}. "
            f"Earn or transfer {gap:,} more {card} points to make this bookable."
        )

    # Backup option
    if second:
        s_card = second.get("card_program") or "Unknown"
        s_req = second.get("required_source_points") or 0
        s_aff = second.get("affordable", False)
        s_cpp_display = (second.get("cents_per_point") or 0.0) * 100
        backup_option = (
            f"Runner-up: {_fmt_option(second)} — requires {s_req:,} points, "
            f"{'affordable ✓' if s_aff else 'not affordable with current balance'}, "
            f"{s_cpp_display:.2f}¢ per point."
        )
    else:
        backup_option = "No second option available in the results."

    # Tradeoffs
    if second:
        s_req = second.get("required_source_points") or 0
        s_cpp_display = (second.get("cents_per_point") or 0.0) * 100
        tradeoffs = (
            f"Top option: {card} → {airline} at {req_pts:,} pts ({cpp_display:.2f}¢/pt). "
            f"Runner-up: {second.get('card_program', 'other')} at {s_req:,} pts ({s_cpp_display:.2f}¢/pt). "
            "The rank score weighs affordability, points efficiency, cash value, and seat availability."
        )
    else:
        tradeoffs = (
            f"Only one option found: {card} → {airline}, {req_pts:,} points, {cpp_display:.2f}¢ per point. "
            "No alternatives available for this route and cabin class."
        )

    # Transfer path summary
    transfer_path_summary = (
        f"Transfer path: {card} (you have {avail_pts:,} points) → {airline} at ratio {ratio}. "
        f"Airline points required for this award: {best.get('points_required') or req_pts:,}; "
        f"after applying the transfer ratio, you need {req_pts:,} card points."
    )

    return ExplainOptimizationResponse(
        best_option_summary=best_option_summary,
        why_it_was_chosen=why_it_was_chosen,
        backup_option=backup_option,
        tradeoffs=tradeoffs,
        transfer_path_summary=transfer_path_summary,
    )


# -----------------------------------------------------------------------------
# LLM-based explanation (placeholder)
# -----------------------------------------------------------------------------


def _explain_llm(
    results: list[dict[str, Any]],
    user_request: str,
    balances: dict[str, int] | None,
) -> ExplainOptimizationResponse:
    """
    Placeholder for future LLM-based explanation agent.
    Replace this with a real implementation (e.g. OpenAI/Anthropic API) when ready.
    """
    return ExplainOptimizationResponse(
        best_option_summary=(
            "LLM-based explanation is not implemented yet. "
            "Use mode='template' for deterministic explanations."
        ),
        why_it_was_chosen="N/A",
        backup_option="N/A",
        tradeoffs="N/A",
        transfer_path_summary="N/A",
    )


# -----------------------------------------------------------------------------
# Public API
# -----------------------------------------------------------------------------


def generate_explanation(
    results: list[dict[str, Any]],
    user_request: str,
    balances: dict[str, int] | None = None,
    mode: ExplanationMode = "template",
) -> ExplainOptimizationResponse:
    """
    Generate a structured natural-language explanation for the given optimizer results.

    - mode="template": deterministic, template-based explanation (default).
    - mode="llm": placeholder for future LLM agent; returns a stub message.

    Designed to be easy to upgrade: add a new mode or replace _explain_llm with a real implementation.
    """
    if mode == "llm":
        return _explain_llm(results, user_request, balances)
    return _explain_deterministic(results, user_request, balances)
