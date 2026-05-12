"""
Rule-based orchestration agent for ThinkMiles1.

This is a lightweight agentic layer that:
- Interprets user intent from a message + optional structured inputs
- Chooses which internal deterministic tools/services to call
- Returns intermediate results + a final natural-language answer

Designed so a future LLM planner can replace/augment the routing logic while
reusing the same ToolAction interface.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.agents.tool_registry import (
    ToolAction,
    get_tool_function,
)


def _normalize_text(s: str | None) -> str:
    return (s or "").strip().lower()


def _has_any(text: str, needles: list[str]) -> bool:
    return any(n in text for n in needles)


def _looks_like_optimize_request(message: str) -> bool:
    msg = _normalize_text(message)
    return _has_any(
        msg,
        [
            "best",
            "optimize",
            "use my points",
            "use points",
            "available card points",
            "my balances",
            "points balance",
            "maximize",
        ],
    )


def _looks_like_explain_request(message: str) -> bool:
    msg = _normalize_text(message)
    return _has_any(msg, ["why", "explain", "compare", "break down", "reason"])


def _looks_like_transfer_partner_request(message: str) -> bool:
    msg = _normalize_text(message)
    return _has_any(msg, ["transfer partner", "transfer partners", "transfer to", "which programs can i transfer"])


def _looks_like_rules_request(message: str) -> bool:
    msg = _normalize_text(message)
    return _has_any(msg, ["rule", "rules", "policy", "policies", "cancellation", "change fee", "award chart"])


def _looks_like_points_gap_request(message: str) -> bool:
    msg = _normalize_text(message)
    return _has_any(msg, [
        "more points", "points needed", "points short", "need more",
        "how many points", "enough points", "points do i", "points away",
        "points gap", "how much more", "afford this", "can i afford",
        "have enough", "points to book",
    ])


def _has_route_inputs(origin: str | None, destination: str | None, cabin_class: str | None) -> bool:
    return bool((origin or "").strip()) and bool((destination or "").strip()) and bool((cabin_class or "").strip())


@dataclass(frozen=True)
class AgentPlan:
    interpreted_intent: str
    tools: list[ToolAction]


class OrchestratorAgent:
    """
    Rule-based orchestrator that calls internal tools/services.

    Public methods:
    - plan(...) -> AgentPlan
    - run(...) -> dict response fields for AgentQueryResponse
    """

    def plan(
        self,
        *,
        message: str,
        balances: dict[str, int] | None,
        origin: str | None,
        destination: str | None,
        cabin_class: str | None,
    ) -> AgentPlan:
        msg = _normalize_text(message)

        if _looks_like_transfer_partner_request(msg):
            return AgentPlan(interpreted_intent="get_transfer_partners", tools=["get_transfer_partners"])

        if _looks_like_rules_request(msg):
            return AgentPlan(interpreted_intent="lookup_program_rules", tools=["lookup_program_rules"])

        # Points gap / affordability analysis — runs optimizer then computes gap
        if _looks_like_points_gap_request(msg) and balances and _has_route_inputs(origin, destination, cabin_class):
            return AgentPlan(
                interpreted_intent="points_gap_analysis",
                tools=["optimize_multi_card"],
            )

        # If balances are provided and user is asking for best/optimize/use points: optimize then explain
        if balances and _looks_like_optimize_request(msg):
            return AgentPlan(
                interpreted_intent="optimize_multi_card_then_explain",
                tools=["optimize_multi_card", "explain_optimization"],
            )

        # If route details provided but no balances: recommend awards
        if _has_route_inputs(origin, destination, cabin_class) and not balances:
            return AgentPlan(interpreted_intent="recommend_awards", tools=["recommend_awards"])

        # If user asks to explain/compare but we don't have optimization_results in this schema,
        # we can still run optimize->explain when balances+route are present; otherwise respond clearly.
        if _looks_like_explain_request(msg) and balances and _has_route_inputs(origin, destination, cabin_class):
            return AgentPlan(
                interpreted_intent="optimize_multi_card_then_explain",
                tools=["optimize_multi_card", "explain_optimization"],
            )

        return AgentPlan(interpreted_intent="unknown", tools=[])

    def run(
        self,
        session: Session,
        *,
        message: str,
        balances: dict[str, int] | None = None,
        origin: str | None = None,
        destination: str | None = None,
        cabin_class: str | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        plan = self.plan(
            message=message,
            balances=balances,
            origin=origin,
            destination=destination,
            cabin_class=cabin_class,
        )

        tools_used: list[str] = []
        intermediate: dict[str, Any] = {}

        if not plan.tools:
            final_answer = (
                "I couldn't confidently route your request to a tool. "
                "Provide route details (origin, destination, cabin_class) and optionally balances, "
                "or ask about transfer partners or program rules."
            )
            return {
                "interpreted_intent": plan.interpreted_intent,
                "tools_used": tools_used,
                "intermediate_results": intermediate,
                "final_answer": final_answer,
            }

        optimization_results: list[dict[str, Any]] | None = None

        for action in plan.tools:
            tools_used.append(action)
            fn = get_tool_function(action)

            if action == "recommend_awards":
                recs = fn(  # type: ignore[misc]
                    session,
                    origin=origin or "",
                    destination=destination or "",
                    cabin_class=cabin_class or "",
                    limit=limit,
                )
                intermediate["recommendations"] = recs

            elif action == "optimize_multi_card":
                optimization_results = fn(  # type: ignore[misc]
                    session,
                    origin=origin or "",
                    destination=destination or "",
                    cabin_class=cabin_class or "",
                    balances=balances or {},
                    limit=limit,
                )
                intermediate["optimization_results"] = optimization_results

            elif action == "explain_optimization":
                explanation = fn(  # type: ignore[misc]
                    user_request=message,
                    optimization_results=optimization_results or intermediate.get("optimization_results") or [],
                    balances=balances,
                    mode="template",
                )
                intermediate["explanation"] = explanation

            elif action == "get_transfer_partners":
                partners = fn(session, limit=limit)  # type: ignore[misc]
                intermediate["transfer_partners"] = partners

            elif action == "lookup_program_rules":
                rules = fn(message=message)  # type: ignore[misc]
                intermediate["program_rules"] = rules

        # Build final answer
        if plan.interpreted_intent == "points_gap_analysis" and "optimization_results" in intermediate:
            results = intermediate["optimization_results"] or []
            affordable = [r for r in results if r.get("affordable")]
            if affordable:
                top = affordable[0]
                final_answer = (
                    f"Good news — you already have enough points for {len(affordable)} option(s)! "
                    f"The cheapest is {top.get('airline_program')} via {top.get('card_program')}: "
                    f"{top.get('required_source_points', 0):,} pts required, "
                    f"you have {top.get('available_points', 0):,} pts. ✓"
                )
            else:
                sorted_gap = sorted(
                    results,
                    key=lambda r: (r.get("required_source_points", 0) - r.get("available_points", 0)),
                )
                if sorted_gap:
                    closest = sorted_gap[0]
                    gap = (closest.get("required_source_points") or 0) - (closest.get("available_points") or 0)
                    final_answer = (
                        f"The closest option is {closest.get('airline_program')} via {closest.get('card_program')}: "
                        f"you need {gap:,} more points "
                        f"({closest.get('required_source_points', 0):,} required, "
                        f"{closest.get('available_points', 0):,} available)."
                    )
                else:
                    final_answer = "No results found to compute points gap for this route."
            return {
                "interpreted_intent": plan.interpreted_intent,
                "tools_used": tools_used,
                "intermediate_results": intermediate,
                "final_answer": final_answer,
            }

        if "explanation" in intermediate:
            exp = intermediate["explanation"]
            final_answer = (
                f"{exp.get('best_option_summary', '')}\n\n"
                f"{exp.get('why_it_was_chosen', '')}\n\n"
                f"{exp.get('backup_option', '')}\n\n"
                f"{exp.get('tradeoffs', '')}\n\n"
                f"{exp.get('transfer_path_summary', '')}"
            ).strip()
        elif "recommendations" in intermediate:
            recs = intermediate["recommendations"]
            if not recs:
                final_answer = "No award recommendations found for that route/cabin."
            else:
                top = recs[0]
                final_answer = (
                    f"Top recommendation: {top.get('airline_program')} ({top.get('airline_name')}) "
                    f"for {top.get('origin')}–{top.get('destination')} in {top.get('cabin_class')}. "
                    f"Estimated points: {top.get('simulated_points_required')}, "
                    f"cash estimate: {top.get('estimated_cash_price_usd')}, "
                    f"seats: {top.get('seats_available')}."
                )
        elif "transfer_partners" in intermediate:
            n = len(intermediate["transfer_partners"] or [])
            final_answer = f"Returned {n} transfer partner rows. Use filters on the client to explore by card program."
        elif "program_rules" in intermediate:
            final_answer = intermediate["program_rules"].get("message", "Program rules lookup placeholder.")
        else:
            final_answer = "Done."

        return {
            "interpreted_intent": plan.interpreted_intent,
            "tools_used": tools_used,
            "intermediate_results": intermediate,
            "final_answer": final_answer,
        }

