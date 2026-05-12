"""
Generate a realistic simulated award pricing dataset for ThinkMiles1.

Uses transfer partners (airline only), OpenFlights routes, and optional
airports seed. Deterministic rule-based logic. Output: data/processed/simulated_award_prices.csv
"""

from pathlib import Path
from typing import Any

import pandas as pd

# -----------------------------------------------------------------------------
# Paths
# -----------------------------------------------------------------------------

def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent.parent


def get_transfer_partners_path() -> Path:
    return _project_root() / "data" / "processed" / "transfer_partners_normalized.csv"


def get_routes_path() -> Path:
    return _project_root() / "data" / "raw" / "openflights_routes.csv"


def get_airports_seed_path() -> Path:
    return _project_root() / "data" / "seed" / "airports.csv"


def get_output_path() -> Path:
    return _project_root() / "data" / "processed" / "simulated_award_prices.csv"


# -----------------------------------------------------------------------------
# Output schema and constants
# -----------------------------------------------------------------------------

OUTPUT_COLUMNS = [
    "origin",
    "destination",
    "airline_name",
    "airline_program",
    "cabin_class",
    "simulated_points_required",
    "estimated_cash_price_usd",
    "seats_available",
    "pricing_model_version",
]

PRICING_MODEL_VERSION = "1.0"
CABIN_CLASSES = ["economy", "premium_economy", "business", "first"]

# OpenFlights IATA airline code -> (airline_display_name, loyalty_program_name)
# Only carriers that can appear in transfer partners (airline programs).
AIRLINE_CODE_TO_PROGRAM: dict[str, tuple[str, str]] = {
    "EI": ("Aer Lingus", "Aer Lingus AerClub"),
    "AC": ("Air Canada", "Air Canada Aeroplan"),
    "AA": ("American Airlines", "American Airlines AAdvantage"),
    "BA": ("British Airways", "British Airways Executive Club"),
    "CX": ("Cathay Pacific", "Cathay Pacific Asia Miles"),
    "DL": ("Delta Air Lines", "Delta SkyMiles"),
    "EK": ("Emirates", "Emirates Skywards"),
    "EY": ("Etihad Airways", "Etihad Guest"),
    "IB": ("Iberia", "Iberia Plus"),
    "B6": ("JetBlue", "JetBlue TrueBlue"),
    "QF": ("Qantas", "Qantas Frequent Flyer"),
    "QR": ("Qatar Airways", "Qatar Airways Privilege Club"),
    "SQ": ("Singapore Airlines", "Singapore KrisFlyer"),
    "WN": ("Southwest Airlines", "Southwest Rapid Rewards"),
    "UA": ("United Airlines", "United MileagePlus"),
    "VS": ("Virgin Atlantic", "Virgin Atlantic Flying Club"),
    "AF": ("Air France", "Air France-KLM Flying Blue"),
    "KL": ("KLM", "Air France-KLM Flying Blue"),
    "NH": ("ANA", "ANA Mileage Club"),
    "AV": ("Avianca", "Avianca LifeMiles"),
    "AM": ("Aeromexico", "Aeromexico Rewards"),
    "BR": ("EVA Air", "EVA Air Infinity MileageLands"),
    "TG": ("Thai Airways", "Thai Airways Royal Orchid Plus"),
    "TK": ("Turkish Airlines", "Turkish Miles&Smiles"),
}

# Premium factor by program (key = normalized: lower, spaces -> underscore)
AIRLINE_PREMIUM: dict[str, float] = {
    "emirates_skywards": 1.4,
    "singapore_krisflyer": 1.35,
    "qatar_airways_privilege_club": 1.3,
    "british_airways_executive_club": 1.15,
    "air_france_klm_flying_blue": 1.15,
    "cathay_pacific_asia_miles": 1.2,
    "etihad_guest": 1.2,
    "delta_skymiles": 1.05,
    "virgin_atlantic_flying_club": 1.1,
    "southwest_rapid_rewards": 0.9,
    "jetblue_trueblue": 0.95,
}

# Cabin multipliers (economy = 1.0)
CABIN_POINTS_MULTIPLIER = {"economy": 1.0, "premium_economy": 1.5, "business": 2.5, "first": 4.0}
CABIN_CASH_MULTIPLIER = {"economy": 1.0, "premium_economy": 1.4, "business": 2.2, "first": 3.5}

# Base points and cash by distance bucket (economy)
BASE_POINTS = {"short_haul": 8_000, "medium_haul": 25_000, "long_haul": 60_000}
BASE_CASH_USD = {"short_haul": 200.0, "medium_haul": 600.0, "long_haul": 1200.0}
DEFAULT_PREMIUM = 1.0


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------


def classify_route_distance_bucket(
    origin: str,
    destination: str,
    airports_df: pd.DataFrame | None = None,
) -> str:
    """
    Classify route as short_haul, medium_haul, or long_haul.
    If airports_df is provided and has lat/lon, could use great-circle; else heuristic.
    """
    o = (origin or "").strip().upper()
    d = (destination or "").strip().upper()
    if len(o) != 3 or len(d) != 3:
        return "medium_haul"
    # Deterministic bucket from airport pair (no RNG)
    n = sum(ord(c) for c in o + d)
    bucket_idx = n % 3
    if bucket_idx == 0:
        return "short_haul"
    if bucket_idx == 1:
        return "medium_haul"
    return "long_haul"


def map_airline_code_to_program(
    airline_code: str,
    allowed_programs: set[str],
) -> tuple[str, str] | None:
    """
    Map OpenFlights airline_code to (airline_name, airline_program) if the
    program is in allowed_programs (airline partners). Otherwise return None.
    """
    code = (airline_code or "").strip().upper()
    if not code or code not in AIRLINE_CODE_TO_PROGRAM:
        return None
    airline_name, program = AIRLINE_CODE_TO_PROGRAM[code]
    if program not in allowed_programs:
        return None
    return (airline_name, program)


def _program_premium(program: str) -> float:
    key = program.strip().lower().replace(" ", "_").replace("-", "_")
    return AIRLINE_PREMIUM.get(key, DEFAULT_PREMIUM)


def estimate_points_required(
    distance_bucket: str,
    cabin_class: str,
    airline_program: str,
) -> int:
    """Deterministic points estimate from distance bucket, cabin, and program premium."""
    base = BASE_POINTS.get(distance_bucket, BASE_POINTS["medium_haul"])
    mult = CABIN_POINTS_MULTIPLIER.get(cabin_class, 1.0)
    premium = _program_premium(airline_program)
    return int(base * mult * premium)


def estimate_cash_price(
    distance_bucket: str,
    cabin_class: str,
    airline_program: str,
) -> float:
    """Deterministic cash estimate (USD) from distance bucket, cabin, and program premium."""
    base = BASE_CASH_USD.get(distance_bucket, BASE_CASH_USD["medium_haul"])
    mult = CABIN_CASH_MULTIPLIER.get(cabin_class, 1.0)
    premium = _program_premium(airline_program)
    return round(base * mult * premium, 2)


def estimate_seats_available(
    origin: str,
    destination: str,
    airline_code: str,
    cabin_class: str,
) -> int:
    """Deterministic seats (1–6) from route and cabin. No RNG."""
    s = f"{(origin or '').upper()}|{(destination or '').upper()}|{(airline_code or '').upper()}|{cabin_class}"
    n = sum(ord(c) for c in s)
    return (n % 6) + 1


def build_simulated_rows(
    routes_df: pd.DataFrame,
    allowed_programs: set[str],
    airports_df: pd.DataFrame | None = None,
) -> list[dict[str, Any]]:
    """
    Build one simulated award row per (route, cabin_class) where the route's
    airline maps to an allowed airline program. Excludes hotel partners.
    """
    rows: list[dict[str, Any]] = []
    for _, r in routes_df.iterrows():
        airline_code = (r.get("airline_code") or "").strip()
        origin = (r.get("source_airport") or "").strip().upper()
        dest = (r.get("destination_airport") or "").strip().upper()
        if not origin or not dest or len(origin) != 3 or len(dest) != 3:
            continue
        mapped = map_airline_code_to_program(airline_code, allowed_programs)
        if not mapped:
            continue
        airline_name, airline_program = mapped
        bucket = classify_route_distance_bucket(origin, dest, airports_df)
        for cabin in CABIN_CLASSES:
            rows.append({
                "origin": origin,
                "destination": dest,
                "airline_name": airline_name,
                "airline_program": airline_program,
                "cabin_class": cabin,
                "simulated_points_required": estimate_points_required(bucket, cabin, airline_program),
                "estimated_cash_price_usd": estimate_cash_price(bucket, cabin, airline_program),
                "seats_available": estimate_seats_available(origin, dest, airline_code, cabin),
                "pricing_model_version": PRICING_MODEL_VERSION,
            })
    return rows


# -----------------------------------------------------------------------------
# Load data
# -----------------------------------------------------------------------------


def load_airline_partners(path: Path) -> set[str]:
    """Load transfer partners CSV; return set of canonical_partner_name for partner_type == 'airline'."""
    if not path.is_file():
        return set()
    df = pd.read_csv(path, encoding="utf-8", on_bad_lines="skip")
    if "canonical_partner_name" not in df.columns or "partner_type" not in df.columns:
        return set()
    airline = df[df["partner_type"].astype(str).str.strip().str.lower() == "airline"]
    return set(airline["canonical_partner_name"].astype(str).str.strip().dropna().unique())


def load_routes(path: Path) -> pd.DataFrame:
    """Load OpenFlights routes CSV."""
    if not path.is_file():
        return pd.DataFrame()
    return pd.read_csv(path, encoding="utf-8", on_bad_lines="skip")


def load_airports_if_available(path: Path) -> pd.DataFrame | None:
    """Load airports seed if present (optional for distance bucket)."""
    if not path.is_file():
        return None
    return pd.read_csv(path, encoding="utf-8", on_bad_lines="skip")


# -----------------------------------------------------------------------------
# Pipeline and main
# -----------------------------------------------------------------------------


def run_pipeline(
    transfer_partners_path: Path | None = None,
    routes_path: Path | None = None,
    airports_path: Path | None = None,
    output_path: Path | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """
    Load inputs, build simulated rows, return (DataFrame, stats).
    stats: routes_loaded, eligible_routes_used, airline_programs_used, rows_generated.
    """
    transfer_partners_path = transfer_partners_path or get_transfer_partners_path()
    routes_path = routes_path or get_routes_path()
    airports_path = airports_path or get_airports_seed_path()
    output_path = output_path or get_output_path()

    allowed = load_airline_partners(transfer_partners_path)
    routes_df = load_routes(routes_path)
    airports_df = load_airports_if_available(airports_path)

    routes_loaded = len(routes_df)
    # Eligible = routes whose airline_code maps to an allowed program
    eligible_count = 0
    programs_used: set[str] = set()
    for _, r in routes_df.iterrows():
        code = (r.get("airline_code") or "").strip()
        mapped = map_airline_code_to_program(code, allowed)
        if mapped:
            eligible_count += 1
            programs_used.add(mapped[1])

    rows = build_simulated_rows(routes_df, allowed, airports_df)
    df = pd.DataFrame(rows, columns=OUTPUT_COLUMNS)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False, encoding="utf-8")

    stats = {
        "routes_loaded": routes_loaded,
        "eligible_routes_used": eligible_count,
        "airline_programs_used": sorted(programs_used),
        "rows_generated": len(df),
    }
    return df, stats


def main() -> None:
    """Run pipeline and print summary."""
    df, stats = run_pipeline()
    print("Summary:")
    print(f"  Routes loaded: {stats['routes_loaded']}")
    print(f"  Eligible airline routes used: {stats['eligible_routes_used']}")
    print(f"  Airline programs used: {len(stats['airline_programs_used'])}")
    for p in stats["airline_programs_used"]:
        print(f"    - {p}")
    print(f"  Rows generated: {stats['rows_generated']}")
    print(f"  Output: {get_output_path()}")


if __name__ == "__main__":
    main()
