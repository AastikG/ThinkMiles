"""
Multi-agent orchestrator for ThinkMiles using Claude API tool use.

Claude (claude-sonnet-4-6) acts as the planning brain, dispatching work to
specialist tools and synthesizing results into a coherent final answer.

Tool agents:
  - search_routes       → recommendation_service (SQLite, no balances)
  - optimize_cards      → multi_card_optimizer_service (SQLite + balances)
  - query_knowledge     → rag_service (Pinecone + OpenAI)
  - analyze_what_if     → what_if_agent (SQLite + balances, scenario-based)
  - compute_points_gap  → optimizer run → affordability gap computation
"""

from __future__ import annotations

import json
import os
from typing import Any

import anthropic
from sqlalchemy.orm import Session

try:
    from backend.app.agents.what_if_agent import run_what_if
    from backend.app.rag.rag_service import query_rag
    from backend.app.services.explanation_service import generate_explanation
    from backend.app.services.multi_card_optimizer_service import optimize_multi_card
    from backend.app.services.recommendation_service import get_recommendations
except ImportError:
    from app.agents.what_if_agent import run_what_if
    from app.rag.rag_service import query_rag
    from app.services.explanation_service import generate_explanation
    from app.services.multi_card_optimizer_service import optimize_multi_card
    from app.services.recommendation_service import get_recommendations


MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 2048
MAX_TOOL_LOOPS = 6


def _transform_search_result(r: dict[str, Any]) -> dict[str, Any]:
    """Convert a recommendation_service row into an OptimizeResultItem-compatible dict."""
    pts = int(float(r.get("simulated_points_required") or 0))
    cash = float(r.get("estimated_cash_price_usd") or 0)
    cpp = (cash / pts) if pts > 0 else 0.0
    return {
        "origin": r.get("origin", ""),
        "destination": r.get("destination", ""),
        "airline_name": r.get("airline_name"),
        "airline_program": r.get("airline_program"),
        "cabin_class": r.get("cabin_class"),
        "card_program": "Any",
        "transfer_ratio": "varies",
        "points_required": pts,
        "required_source_points": pts,
        "available_points": 0,
        "affordable": False,
        "estimated_cash_price_usd": cash,
        "cents_per_point": cpp,
        "seats_available": r.get("seats_available"),
        "rank_score": 0.0,
    }

# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_routes",
        "description": (
            "Search award flight options on a route without user balances. "
            "Use when the user asks what's available generally, without needing optimization."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "origin": {"type": "string", "description": "IATA code e.g. JFK"},
                "destination": {"type": "string", "description": "IATA code e.g. LHR"},
                "cabin_class": {
                    "type": "string",
                    "enum": ["economy", "premium_economy", "business", "first"],
                },
                "card_program": {
                    "type": "string",
                    "description": "Optional: filter by card program (Amex, Chase, Citi)",
                },
            },
            "required": ["origin", "destination", "cabin_class"],
        },
    },
    {
        "name": "optimize_cards",
        "description": (
            "Optimize award booking across the user's credit card programs. "
            "Use when the user has point balances and wants the best transfer path. "
            "Returns ranked options with affordability, cents-per-point value, and transfer details."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "origin": {"type": "string"},
                "destination": {"type": "string"},
                "cabin_class": {
                    "type": "string",
                    "enum": ["economy", "premium_economy", "business", "first"],
                },
                "balances": {
                    "type": "object",
                    "description": 'Card program → points balance e.g. {"Amex": 60000, "Chase": 40000}',
                },
            },
            "required": ["origin", "destination", "cabin_class", "balances"],
        },
    },
    {
        "name": "query_knowledge",
        "description": (
            "Query the award travel knowledge base for tips, strategies, transfer partner info, "
            "and program rules. Use for how/why/strategy questions like "
            "'best way to use Amex points', 'how do transfer bonuses work', 'what is a sweet spot'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The question or topic to look up"},
                "top_k": {
                    "type": "integer",
                    "description": "Number of knowledge chunks to retrieve (default 4)",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "analyze_what_if",
        "description": (
            "Analyze what-if scenarios: cabin class changes, restricting to one card, "
            "comparing two cards head-to-head, filtering to affordable-only. "
            "Use when the user says 'what if', 'show X instead', 'only Chase', 'compare Amex vs Chase'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "scenario_message": {
                    "type": "string",
                    "description": "The full what-if scenario description from the user",
                },
                "cabin_override": {
                    "type": "string",
                    "enum": ["economy", "premium_economy", "business", "first"],
                    "description": "Override cabin class for this scenario",
                },
                "use_only_card": {
                    "type": "string",
                    "description": "Restrict to one card: Amex, Chase, or Citi",
                },
                "affordable_only": {
                    "type": "boolean",
                    "description": "Only return options the user can currently afford",
                },
            },
            "required": ["scenario_message"],
        },
    },
    {
        "name": "compute_points_gap",
        "description": (
            "Compute exactly how many more points the user needs for their current route. "
            "Use for 'how many more points do I need?', 'can I afford this?', 'points gap' queries."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
]

# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------


class MultiAgentOrchestrator:
    """
    LLM-based orchestrator. Claude decides which specialist agents to call,
    executes them, and synthesizes the results into a final answer.
    """

    def __init__(self) -> None:
        self._client: anthropic.Anthropic | None = None

    def _get_client(self) -> anthropic.Anthropic:
        if self._client is None:
            self._client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        return self._client

    # ------------------------------------------------------------------
    # Tool execution dispatch
    # ------------------------------------------------------------------

    def _execute_tool(
        self,
        session: Session,
        name: str,
        tool_input: dict[str, Any],
        *,
        origin: str,
        destination: str,
        cabin_class: str,
        balances: dict[str, int],
        limit: int,
        last_opt_results: list[dict[str, Any]] | None,
    ) -> dict[str, Any]:
        try:
            if name == "search_routes":
                results = get_recommendations(
                    session,
                    origin=tool_input.get("origin", origin),
                    destination=tool_input.get("destination", destination),
                    cabin_class=tool_input.get("cabin_class", cabin_class),
                    card_program=tool_input.get("card_program"),
                    limit=limit,
                )
                transformed = [_transform_search_result(r) for r in results[:10]]
                return {"results": transformed, "total_found": len(results)}

            if name == "optimize_cards":
                input_balances = tool_input.get("balances") or balances
                results = optimize_multi_card(
                    session,
                    origin=tool_input.get("origin", origin),
                    destination=tool_input.get("destination", destination),
                    cabin_class=tool_input.get("cabin_class", cabin_class),
                    balances=input_balances,
                    limit=limit,
                )
                explanation = generate_explanation(
                    results=results,
                    user_request="optimize",
                    balances=input_balances,
                    mode="template",
                )
                exp_d = (
                    explanation.model_dump()
                    if hasattr(explanation, "model_dump")
                    else explanation.dict()
                )
                affordable = [r for r in results if r.get("affordable")]
                return {
                    "optimization_results": results[:10],
                    "explanation": exp_d,
                    "total_found": len(results),
                    "affordable_count": len(affordable),
                    "best_option_summary": exp_d.get("best_option_summary", ""),
                }

            if name == "query_knowledge":
                rag = query_rag(
                    tool_input.get("query", ""),
                    top_k=int(tool_input.get("top_k", 4)),
                )
                return {
                    "answer": rag["answer"],
                    "sources_count": len(rag.get("sources", [])),
                }

            if name == "analyze_what_if":
                cabin_override = tool_input.get("cabin_override")
                use_only_card = tool_input.get("use_only_card")

                # Build a clean, minimal message so the parser doesn't pick up
                # stray cabin/card words from the verbose scenario_message.
                # Only inject the explicit parameters — never the full user message.
                clean_parts: list[str] = []
                if cabin_override:
                    # Use space not underscore so the what-if regex matches correctly
                    cabin_display = cabin_override.replace("_", " ")
                    clean_parts.append(f"show me {cabin_display}")
                if use_only_card:
                    clean_parts.append(f"use only {use_only_card}")
                if tool_input.get("affordable_only"):
                    clean_parts.append("affordable only")
                # Fall back to the raw scenario message only when no structured params given
                msg = " ".join(clean_parts) if clean_parts else tool_input.get("scenario_message", "")

                result = run_what_if(
                    session,
                    message=msg,
                    balances=balances,
                    origin=origin,
                    destination=destination,
                    cabin_class=cabin_class,
                    limit=limit,
                )
                results_data = result.get("results")
                exp = result.get("explanation", {})

                if isinstance(results_data, list):
                    # If optimizer returned 0 results (typically no balances),
                    # fall back to search_routes with the effective cabin class
                    if len(results_data) == 0:
                        effective_cabin = cabin_override or cabin_class
                        fallback = get_recommendations(
                            session,
                            origin=origin,
                            destination=destination,
                            cabin_class=effective_cabin,
                            limit=limit,
                        )
                        transformed = [_transform_search_result(r) for r in fallback[:10]]
                        return {
                            "what_if_results": transformed,
                            "total_found": len(fallback),
                            "affordable_count": 0,
                            "scenario": result.get("detected_scenario"),
                            "explanation_summary": "",
                            "explanation": {},
                        }

                    affordable = [r for r in results_data if r.get("affordable")]
                    summary = (
                        exp.get("best_option_summary", "")
                        if isinstance(exp, dict)
                        else ""
                    )
                    return {
                        "what_if_results": results_data[:10],
                        "total_found": len(results_data),
                        "affordable_count": len(affordable),
                        "scenario": result.get("detected_scenario"),
                        "explanation_summary": summary,
                        "explanation": exp,
                    }
                # Comparison result
                return {
                    "comparison": results_data,
                    "scenario": result.get("detected_scenario"),
                    "explanation": exp,
                }

            if name == "compute_points_gap":
                results = last_opt_results or optimize_multi_card(
                    session,
                    origin=origin,
                    destination=destination,
                    cabin_class=cabin_class,
                    balances=balances,
                    limit=limit,
                )
                affordable = [r for r in results if r.get("affordable")]
                if affordable:
                    top = affordable[0]
                    return {
                        "already_affordable": True,
                        "affordable_count": len(affordable),
                        "cheapest_option": top.get("airline_program"),
                        "via_card": top.get("card_program"),
                        "required_points": top.get("required_source_points"),
                        "available_points": top.get("available_points"),
                    }
                if results:
                    closest = min(
                        results,
                        key=lambda r: (r.get("required_source_points", 0) - r.get("available_points", 0)),
                    )
                    gap = (closest.get("required_source_points") or 0) - (closest.get("available_points") or 0)
                    return {
                        "already_affordable": False,
                        "closest_option": closest.get("airline_program"),
                        "via_card": closest.get("card_program"),
                        "required_points": closest.get("required_source_points"),
                        "available_points": closest.get("available_points"),
                        "points_gap": gap,
                    }
                return {"error": "No results found to compute gap."}

        except Exception as exc:
            return {"error": str(exc)}

        return {"error": f"Unknown tool: {name}"}

    # ------------------------------------------------------------------
    # Main run loop
    # ------------------------------------------------------------------

    def run(
        self,
        session: Session,
        *,
        message: str,
        balances: dict[str, int] | None = None,
        origin: str = "",
        destination: str = "",
        cabin_class: str = "",
        limit: int = 20,
    ) -> dict[str, Any]:
        client = self._get_client()
        balances = balances or {}

        has_balances = bool(balances)
        system_prompt = (
            "You are ThinkMiles AI — an expert award travel optimization assistant.\n"
            "ALWAYS call tools to get real data before answering. Never fabricate flight or points data.\n\n"
            "TOOL SELECTION RULES (follow these exactly):\n"
            "- Cabin change request ('show economy', 'try business', 'first class instead'): "
            "use analyze_what_if with cabin_override set to the new cabin\n"
            "- Card restriction ('only Chase', 'just Amex', 'use only Citi'): "
            "use analyze_what_if with use_only_card\n"
            "- Card comparison ('Amex vs Chase', 'compare Chase and Citi'): "
            "use analyze_what_if\n"
            "- Points gap / affordability ('how many more points', 'can I afford'): "
            "use compute_points_gap\n"
            "- General knowledge / strategy ('why', 'how does', 'best way to use'): "
            "use query_knowledge\n"
            + (
                "- Best options for current route: use optimize_cards (user has balances)\n"
                if has_balances else
                "- Flight options for current route: use search_routes (no balances provided)\n"
            )
            + "- You may call multiple tools for comprehensive answers.\n\n"
            "When presenting flight results, mention the top 2-3 options with points required and key tradeoffs."
        )

        # Build context block from known trip details
        ctx_parts: list[str] = []
        if origin:
            ctx_parts.append(f"Origin: {origin}")
        if destination:
            ctx_parts.append(f"Destination: {destination}")
        if cabin_class:
            ctx_parts.append(f"Cabin: {cabin_class.replace('_', ' ').title()}")
        if balances:
            bal_str = ", ".join(f"{k}: {v:,} pts" for k, v in balances.items())
            ctx_parts.append(f"Card balances: {bal_str}")

        user_content = message
        if ctx_parts:
            user_content = "[Trip context]\n" + "\n".join(ctx_parts) + f"\n\n[Query]\n{message}"

        messages: list[dict[str, Any]] = [{"role": "user", "content": user_content}]

        tools_used: list[str] = []
        intermediate_results: dict[str, Any] = {}
        last_opt_results: list[dict[str, Any]] | None = None
        final_answer = "I couldn't process that request. Please try again."

        for _ in range(MAX_TOOL_LOOPS):
            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=system_prompt,
                tools=TOOLS,  # type: ignore[arg-type]
                messages=messages,  # type: ignore[arg-type]
            )

            if response.stop_reason == "end_turn":
                final_answer = " ".join(
                    block.text  # type: ignore[union-attr]
                    for block in response.content
                    if hasattr(block, "text")
                ).strip()
                break

            if response.stop_reason == "tool_use":
                messages.append({"role": "assistant", "content": response.content})  # type: ignore[arg-type]
                tool_result_blocks: list[dict[str, Any]] = []

                for block in response.content:
                    if block.type != "tool_use":  # type: ignore[union-attr]
                        continue

                    tools_used.append(block.name)  # type: ignore[union-attr]
                    result = self._execute_tool(
                        session,
                        block.name,  # type: ignore[union-attr]
                        block.input,  # type: ignore[union-attr]
                        origin=origin,
                        destination=destination,
                        cabin_class=cabin_class,
                        balances=balances,
                        limit=limit,
                        last_opt_results=last_opt_results,
                    )
                    intermediate_results[block.name] = result  # type: ignore[union-attr]

                    # Cache optimizer results for compute_points_gap
                    if block.name == "optimize_cards" and isinstance(result.get("optimization_results"), list):  # type: ignore[union-attr]
                        last_opt_results = result["optimization_results"]

                    tool_result_blocks.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,  # type: ignore[union-attr]
                        "content": json.dumps(result, default=str),
                    })

                messages.append({"role": "user", "content": tool_result_blocks})
            else:
                break

        # Flatten with explicit priority:
        # analyze_what_if > optimize_cards > search_routes for optimization_results
        flat: dict[str, Any] = {}

        # Pass 1: non-results tools (always safe to set)
        for tool_name, res in intermediate_results.items():
            if tool_name == "query_knowledge":
                flat["knowledge_answer"] = res.get("answer", "")
            elif tool_name == "compute_points_gap":
                flat["points_gap"] = res

        # Pass 2: analyze_what_if takes highest priority
        for tool_name, res in intermediate_results.items():
            if tool_name == "analyze_what_if":
                if "what_if_results" in res and res["what_if_results"]:
                    flat["optimization_results"] = res["what_if_results"]
                    flat["explanation"] = res.get("explanation") or {}
                elif "comparison" in res:
                    flat["comparison"] = res["comparison"]

        # Pass 3: optimize_cards fills in only if analyze_what_if didn't set results
        for tool_name, res in intermediate_results.items():
            if tool_name == "optimize_cards":
                if not flat.get("optimization_results"):
                    flat["optimization_results"] = res.get("optimization_results")
                    flat["explanation"] = res.get("explanation")
                    flat["affordable_count"] = res.get("affordable_count", 0)

        # Pass 4: search_routes as final fallback
        for tool_name, res in intermediate_results.items():
            if tool_name == "search_routes":
                flat["search_results"] = res.get("results", [])
                if not flat.get("optimization_results"):
                    flat["optimization_results"] = res.get("results", [])

        return {
            "interpreted_intent": "multi_agent_orchestration",
            "tools_used": tools_used,
            "intermediate_results": flat,
            "final_answer": final_answer,
        }
