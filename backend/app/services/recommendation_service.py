"""
Recommendation service for ThinkMiles1.

Reads from transfer_partners and simulated_award_prices to return
award recommendations filtered by route, cabin, and optional card program.
"""

from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

try:
    from backend.app.ingestion.seed_loader import SimulatedAwardPrice, TransferPartner
except ImportError:
    from app.ingestion.seed_loader import SimulatedAwardPrice, TransferPartner

RECOMMEND_RESPONSE_FIELDS = [
    "origin",
    "destination",
    "airline_name",
    "airline_program",
    "cabin_class",
    "simulated_points_required",
    "estimated_cash_price_usd",
    "seats_available",
]


def get_airline_programs_for_card(session: Session, card_program: str) -> set[str]:
    """
    Return the set of canonical_partner_name values for the given card_program
    where partner_type is 'airline'. Comparison is case-insensitive:
    LOWER(card_program) = LOWER(:card_program).
    """
    card_program_normalized = (card_program or "").strip().lower()
    if not card_program_normalized:
        return set()
    rows = (
        session.query(TransferPartner.canonical_partner_name)
        .filter(
            func.lower(TransferPartner.card_program) == card_program_normalized,
            TransferPartner.partner_type == "airline",
        )
        .distinct()
        .all()
    )
    return {r[0] for r in rows if r[0]}


def get_recommendations(
    session: Session,
    *,
    origin: str,
    destination: str,
    cabin_class: str,
    card_program: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """
    Return award recommendations for the given route and cabin.

    - Filters simulated_award_prices by origin, destination, cabin_class.
    - If card_program is provided, only keeps rows whose airline_program
      is available for that card (from transfer_partners).
    - Sorts by simulated_points_required ascending and returns the top `limit` results.
    """
    origin = (origin or "").strip().upper()
    destination = (destination or "").strip().upper()
    cabin_class = (cabin_class or "").strip().lower().replace(" ", "_")
    if not origin or not destination or not cabin_class:
        return []

    query = (
        session.query(SimulatedAwardPrice)
        .filter(
            SimulatedAwardPrice.origin == origin,
            SimulatedAwardPrice.destination == destination,
            SimulatedAwardPrice.cabin_class == cabin_class,
        )
        .order_by(SimulatedAwardPrice.simulated_points_required.asc())
    )

    if card_program and (card_program := (card_program or "").strip()):
        allowed = get_airline_programs_for_card(session, card_program)
        if not allowed:
            return []
        query = query.filter(SimulatedAwardPrice.airline_program.in_(allowed))

    rows = query.limit(limit).all()
    return [_to_recommend_item(r) for r in rows]


def _to_recommend_item(row: SimulatedAwardPrice) -> dict[str, Any]:
    """Map a SimulatedAwardPrice row to the response shape."""
    return {
        "origin": row.origin,
        "destination": row.destination,
        "airline_name": row.airline_name,
        "airline_program": row.airline_program,
        "cabin_class": row.cabin_class,
        "simulated_points_required": row.simulated_points_required,
        "estimated_cash_price_usd": row.estimated_cash_price_usd,
        "seats_available": row.seats_available,
    }
