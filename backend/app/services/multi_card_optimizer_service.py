"""
Multi-card optimizer service for ThinkMiles1.

Reads from transfer_partners and simulated_award_prices to recommend the best
award options across multiple card programs, with transfer ratios and affordability.
"""

import math
import re
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

try:
    from backend.app.ingestion.seed_loader import SimulatedAwardPrice, TransferPartner
except ImportError:
    from app.ingestion.seed_loader import SimulatedAwardPrice, TransferPartner


# -----------------------------------------------------------------------------
# Request / Response schemas
# -----------------------------------------------------------------------------


class OptimizeMultiCardRequest(BaseModel):
    """Request body for POST /optimize-multi-card."""

    origin: str = Field(..., min_length=1, description="Origin airport code (e.g. JFK)")
    destination: str = Field(..., min_length=1, description="Destination airport code (e.g. LHR)")
    cabin_class: str = Field(..., description="Cabin class: economy, premium_economy, business, first")
    balances: dict[str, int] = Field(
        ...,
        description="Card program name -> point balance (e.g. {'Amex': 60000, 'Chase': 40000})",
    )
    limit: int | None = Field(default=None, ge=1, le=1000, description="Optional max number of results to return")


class OptimizeMultiCardResultItem(BaseModel):
    """Single result row for multi-card optimizer."""

    origin: str
    destination: str
    airline_name: str | None
    airline_program: str | None
    cabin_class: str | None
    card_program: str
    transfer_ratio: str | None
    points_required: int
    required_source_points: int
    available_points: int
    affordable: bool
    estimated_cash_price_usd: float | None
    cents_per_point: float
    seats_available: int | None
    rank_score: float


# -----------------------------------------------------------------------------
# Transfer ratio parsing
# -----------------------------------------------------------------------------

# Supported patterns: 1:1, 1:2, 2:1, 5:4, 250:200, 1:1.6 (source:airline)
# Both sides may be integers or decimals.
_RATIO_PATTERN = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)\s*$")

# When transfer_ratio is null or blank in transfer_partners, we treat it as 1:1.
# Most transferable card–partner mappings are 1:1 when the ratio is not specified.
DEFAULT_TRANSFER_RATIO = "1:1"


def parse_transfer_ratio(ratio_str: str | None) -> float:
    """
    Parse transfer ratio string (source:airline) into a multiplier where:
        required_source_points = airline_points_required * multiplier

    Examples:
        "1:1"   → 1.0   (1 card pt = 1 airline mile, default)
        "5:4"   → 1.25  (5 card pts = 4 airline miles, need more card pts)
        "1:1.6" → 0.625 (1 card pt = 1.6 airline miles, need fewer card pts)
        "1:2"   → 0.5   (1 card pt = 2 airline miles, very efficient)
        "250:200"→ 1.25 (250 card pts = 200 airline miles)

    Returns 1.0 for null/blank/unparseable ratios (assume 1:1).
    """
    if not ratio_str or not isinstance(ratio_str, str):
        return 1.0
    ratio_str = ratio_str.strip()
    if not ratio_str:
        return 1.0
    m = _RATIO_PATTERN.match(ratio_str)
    if not m:
        return 1.0
    try:
        source_side = float(m.group(1))
        airline_side = float(m.group(2))
        if airline_side <= 0:
            return 1.0
        return source_side / airline_side
    except (ValueError, ZeroDivisionError):
        return 1.0


# -----------------------------------------------------------------------------
# Card -> airline partners (with transfer ratio)
# -----------------------------------------------------------------------------


def _get_card_to_airline_partners(session: Session) -> dict[str, dict[str, str | None]]:
    """
    Return map: card_program_lower -> { airline_program_lower -> transfer_ratio }.
    Only airline partners (partner_type == 'airline'). One ratio per (card, airline).
    """
    rows = (
        session.query(
            func.lower(TransferPartner.card_program).label("card"),
            func.lower(TransferPartner.canonical_partner_name).label("airline"),
            TransferPartner.transfer_ratio,
        )
        .filter(
            TransferPartner.partner_type == "airline",
            TransferPartner.canonical_partner_name.isnot(None),
        )
        .distinct()
        .all()
    )
    out: dict[str, dict[str, str | None]] = {}
    for r in rows:
        if not r.card or not r.airline:
            continue
        out.setdefault(r.card, {})[r.airline] = r.transfer_ratio
    return out


def _balances_key(balances: dict[str, int], card_program: str) -> str | None:
    """Return the key in balances that matches card_program case-insensitively, or None."""
    card_lower = (card_program or "").strip().lower()
    if not card_lower:
        return None
    for k in balances:
        if k.strip().lower() == card_lower:
            return k
    return None


# Normalization scales for human-readable rank_score (target range 0–150)
_POINTS_SCALE = 50_000   # points at which points_efficiency is roughly halved
_CPP_FULL_SCORE = 2.5   # cents_per_point at which value_score reaches max
_SEATS_MAX_BONUS = 5.0  # cap for seat availability bonus


def _compute_rank_score(
    affordable: bool,
    required_source_points: int,
    cents_per_point: float,
    seats_available: int,
) -> float:
    """
    Normalized weighted score (higher is better), roughly 0–150.
    Keeps affordable options first (+100), then points efficiency, value, and seats.
    """
    affordable_bonus = 100.0 if affordable else 0.0
    # Points efficiency: lower required_source_points -> higher score (0–25)
    points_efficiency = 25.0 / (1.0 + required_source_points / _POINTS_SCALE)
    # Value: higher cents_per_point -> higher score (0–25)
    value_score = 25.0 * min(cents_per_point / _CPP_FULL_SCORE, 1.0)
    # Small seat availability bonus (0–5)
    seats_bonus = min(float(seats_available) * 0.5, _SEATS_MAX_BONUS)
    raw = affordable_bonus + points_efficiency + value_score + seats_bonus
    return min(raw, 150.0)


# -----------------------------------------------------------------------------
# Main optimizer
# -----------------------------------------------------------------------------


def optimize_multi_card(
    session: Session,
    *,
    origin: str,
    destination: str,
    cabin_class: str,
    balances: dict[str, int],
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """
    Recommend best award options across multiple card programs.

    - Filters simulated_award_prices by origin, destination, cabin_class.
    - Finds airline programs reachable from provided card programs via transfer_partners.
    - For each matching award, determines which card programs can transfer; parses
      transfer_ratio and computes required_source_points, affordability, cents_per_point,
      and rank_score. Sorts by affordable desc, rank_score desc.
    """
    origin = (origin or "").strip().upper()
    destination = (destination or "").strip().upper()
    cabin_class = (cabin_class or "").strip().lower().replace(" ", "_")
    if not origin or not destination or not cabin_class:
        return []
    if not balances:
        return []

    card_to_airlines = _get_card_to_airline_partners(session)
    # Only consider cards that appear in balances (case-insensitive)
    balance_keys_by_lower: dict[str, str] = {}
    for k in balances:
        balance_keys_by_lower[k.strip().lower()] = k

    award_rows = (
        session.query(SimulatedAwardPrice)
        .filter(
            SimulatedAwardPrice.origin == origin,
            SimulatedAwardPrice.destination == destination,
            SimulatedAwardPrice.cabin_class == cabin_class,
        )
        .all()
    )

    results: list[dict[str, Any]] = []

    for row in award_rows:
        points_required = row.simulated_points_required or 0
        airline_prog_lower = (row.airline_program or "").strip().lower()
        estimated_cash = row.estimated_cash_price_usd
        seats_available = row.seats_available or 0

        for card_lower, airline_to_ratio in card_to_airlines.items():
            if card_lower not in balance_keys_by_lower:
                continue
            if airline_prog_lower not in airline_to_ratio:
                continue
            ratio_str = airline_to_ratio[airline_prog_lower]
            # Use 1:1 when ratio is null or blank (see DEFAULT_TRANSFER_RATIO).
            multiplier = parse_transfer_ratio(ratio_str)
            display_ratio = ratio_str if (ratio_str and str(ratio_str).strip()) else DEFAULT_TRANSFER_RATIO
            required_source_points = max(
                0,
                int(math.ceil((points_required * multiplier))),
            )
            balance_key = balance_keys_by_lower[card_lower]
            available_points = balances.get(balance_key, 0) or 0
            affordable = required_source_points <= available_points
            cents_per_point = (
             (estimated_cash / required_source_points)
                if required_source_points > 0 and estimated_cash is not None
                else 0.0
             )
            rank_score = _compute_rank_score(
                affordable,
                required_source_points,
                 cents_per_point,
                 seats_available,
             )
            results.append({
                "origin": row.origin,
                "destination": row.destination,
                "airline_name": row.airline_name,
                "airline_program": row.airline_program,
                "cabin_class": row.cabin_class,
                "card_program": balance_key,  # preserve original case from request
                "transfer_ratio": display_ratio,
                "points_required": points_required,
                "required_source_points": required_source_points,
                "available_points": available_points,
                "affordable": affordable,
                "estimated_cash_price_usd": estimated_cash,
                "cents_per_point": round(cents_per_point, 4),
                "seats_available": row.seats_available,
                "rank_score": round(rank_score, 2),
            })

    # Deduplicate by (airline_program, card_program) — duplicate simulated_award_prices
    # rows for the same airline can produce identical entries; keep the highest rank_score.
    best: dict[tuple, dict[str, Any]] = {}
    for r in results:
        key = (r["airline_program"], r["card_program"])
        if key not in best or r["rank_score"] > best[key]["rank_score"]:
            best[key] = r
    results = list(best.values())

    # Sort: affordable descending, then rank_score descending
    results.sort(key=lambda x: (x["affordable"], x["rank_score"]), reverse=True)

    effective_limit = limit if limit is not None else 1000
    return results[:effective_limit]
