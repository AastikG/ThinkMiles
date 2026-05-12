"""
Schemas for the agentic orchestration endpoint.

The orchestrator is rule-based for now, but the schema is designed to remain
stable as we later add an LLM planner.
"""

from typing import Any

from pydantic import BaseModel, Field


class AgentQueryRequest(BaseModel):
    """Request body for POST /agent/query."""

    message: str = Field(
        ...,
        min_length=1,
        description="User's message / request for the agent",
        examples=["I have 60k Amex and 40k Chase. What's the best way to use my points for JFK to LHR in business?"],
    )
    balances: dict[str, int] | None = Field(
        default=None,
        description="Optional card program -> point balance (e.g. {'Amex': 60000})",
        examples=[{"Amex": 60000, "Chase": 40000, "Citi": 20000}],
    )
    origin: str | None = Field(default=None, description="Optional origin airport code (e.g. JFK)", examples=["JFK"])
    destination: str | None = Field(
        default=None, description="Optional destination airport code (e.g. LHR)", examples=["LHR"]
    )
    cabin_class: str | None = Field(
        default=None,
        description="Optional cabin class (economy, premium_economy, business, first)",
        examples=["business"],
    )
    limit: int | None = Field(default=None, ge=1, le=1000, description="Optional max number of results to return")


class AgentQueryResponse(BaseModel):
    """Response for POST /agent/query."""

    interpreted_intent: str
    tools_used: list[str]
    intermediate_results: dict[str, Any]
    final_answer: str

