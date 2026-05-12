"""
Load final ThinkMiles1 datasets into SQLite.

Reads from data/processed and data/raw; creates or replaces tables in
backend/app/db/thinkmiles.db. Uses SQLAlchemy and pandas. Missing CSVs are
skipped with a warning. Run directly: python -m app.ingestion.seed_loader
"""

import re
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import Column, Float, Integer, String, create_engine
from sqlalchemy.orm import Session, declarative_base

# -----------------------------------------------------------------------------
# Paths
# -----------------------------------------------------------------------------

def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent.parent


def get_db_path() -> Path:
    app_dir = Path(__file__).resolve().parent.parent
    return app_dir / "db" / "thinkmiles.db"


def get_data_paths() -> dict[str, Path]:
    root = _project_root()
    return {
        "transfer_partners": root / "data" / "processed" / "transfer_partners_normalized.csv",
        "simulated_award_prices": root / "data" / "processed" / "simulated_award_prices.csv",
        "openflights_routes": root / "data" / "raw" / "openflights_routes.csv",
        "airports": root / "data" / "raw" / "airports.csv",
        "airlines": root / "data" / "raw" / "airlines.csv",
    }


# -----------------------------------------------------------------------------
# SQLAlchemy models (integer PKs, snake_case columns)
# -----------------------------------------------------------------------------

Base = declarative_base()


class Airport(Base):
    __tablename__ = "airports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    iata_code = Column(String(10), nullable=True, index=True)
    icao_code = Column(String(10), nullable=True, index=True)
    name = Column(String(255), nullable=True)
    city = Column(String(255), nullable=True)
    country = Column(String(255), nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    timezone_utc = Column(String(50), nullable=True)


class Airline(Base):
    __tablename__ = "airlines"

    id = Column(Integer, primary_key=True, autoincrement=True)
    iata_code = Column(String(10), nullable=True, index=True)
    icao_code = Column(String(10), nullable=True, index=True)
    name = Column(String(255), nullable=True)
    country = Column(String(255), nullable=True)
    active = Column(String(10), nullable=True)


class Route(Base):
    __tablename__ = "routes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    airline_code = Column(String(10), nullable=True, index=True)
    origin_airport = Column(String(10), nullable=True, index=True)
    destination_airport = Column(String(10), nullable=True, index=True)
    codeshare = Column(String(10), nullable=True)
    stops = Column(Integer, nullable=True)
    equipment = Column(String(100), nullable=True)


class TransferPartner(Base):
    __tablename__ = "transfer_partners"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_page = Column(String(500), nullable=True)
    card_program = Column(String(100), nullable=True)
    partner_name = Column(String(255), nullable=True)
    canonical_partner_name = Column(String(255), nullable=True)
    partner_type = Column(String(50), nullable=True)
    transfer_ratio = Column(String(50), nullable=True)
    notes = Column(String(500), nullable=True)


class SimulatedAwardPrice(Base):
    __tablename__ = "simulated_award_prices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    origin = Column(String(10), nullable=True, index=True)
    destination = Column(String(10), nullable=True, index=True)
    airline_name = Column(String(255), nullable=True)
    airline_program = Column(String(100), nullable=True)
    cabin_class = Column(String(50), nullable=True)
    simulated_points_required = Column(Integer, nullable=True)
    estimated_cash_price_usd = Column(Float, nullable=True)
    seats_available = Column(Integer, nullable=True)
    pricing_model_version = Column(String(20), nullable=True)


# -----------------------------------------------------------------------------
# Column normalization and loading
# -----------------------------------------------------------------------------

def to_snake_case(name: str) -> str:
    """Convert a column name to snake_case."""
    s = re.sub(r"(?<!^)(?=[A-Z])", "_", str(name)).lower()
    return re.sub(r"[-\s]+", "_", s).strip("_")


def normalize_dataframe_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Rename DataFrame columns to snake_case."""
    df = df.rename(columns=lambda c: to_snake_case(c))
    return df


def _read_csv(path: Path) -> pd.DataFrame | None:
    """Read CSV; return None if file missing or unreadable."""
    if not path.is_file():
        return None
    try:
        return pd.read_csv(path, encoding="utf-8", on_bad_lines="skip")
    except Exception:
        return None


def _map_columns(df: pd.DataFrame, column_map: dict[str, str]) -> pd.DataFrame:
    """Rename columns per map; drop columns not in map or not in df."""
    rename = {k: v for k, v in column_map.items() if k in df.columns}
    df = df.rename(columns=rename)
    keep = [c for c in column_map.values() if c in df.columns]
    return df[keep] if keep else pd.DataFrame()


# CSV column name (after snake_case) -> table column name
AIRPORTS_MAP = {
    "iata_code": "iata_code",
    "icao_code": "icao_code",
    "name": "name",
    "city": "city",
    "country": "country",
    "latitude": "latitude",
    "longitude": "longitude",
    "timezone_utc": "timezone_utc",
    "iata": "iata_code",
    "icao": "icao_code",
    "airport_name": "name",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "timezone": "timezone_utc",
}
AIRLINES_MAP = {
    "iata_code": "iata_code",
    "icao_code": "icao_code",
    "name": "name",
    "country": "country",
    "active": "active",
    "iata": "iata_code",
    "icao": "icao_code",
    "airline_name": "name",
}
ROUTES_MAP = {
    "airline_code": "airline_code",
    "source_airport": "origin_airport",
    "destination_airport": "destination_airport",
    "codeshare": "codeshare",
    "stops": "stops",
    "equipment": "equipment",
}
TRANSFER_PARTNERS_MAP = {
    "source_page": "source_page",
    "card_program": "card_program",
    "partner_name": "partner_name",
    "canonical_partner_name": "canonical_partner_name",
    "partner_type": "partner_type",
    "transfer_ratio": "transfer_ratio",
    "notes": "notes",
}
SIMULATED_AWARD_PRICES_MAP = {
    "origin": "origin",
    "destination": "destination",
    "airline_name": "airline_name",
    "airline_program": "airline_program",
    "cabin_class": "cabin_class",
    "simulated_points_required": "simulated_points_required",
    "estimated_cash_price_usd": "estimated_cash_price_usd",
    "seats_available": "seats_available",
    "pricing_model_version": "pricing_model_version",
}


def _load_df_into_table(
    session: Session,
    df: pd.DataFrame,
    model_class: type[Base],
    column_map: dict[str, str],
) -> int:
    """Map columns, normalize, insert rows. Returns count inserted."""
    if df is None or df.empty:
        return 0
    df = normalize_dataframe_columns(df)
    df = _map_columns(df, column_map)
    if df.empty:
        return 0
    df = df.where(pd.notnull(df), None)
    for _, row in df.iterrows():
        record = {k: row.get(k) for k in df.columns if k in row.index}
        obj = model_class(**record)
        session.add(obj)
    return len(df)


def get_engine(url: str | None = None):
    """Create SQLite engine. Default: backend/app/db/thinkmiles.db."""
    path = get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    u = url or f"sqlite:///{path}"
    return create_engine(u, echo=False)


def create_or_replace_tables(engine) -> None:
    """Drop all tables and recreate (replace on each run)."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def load_all(engine) -> dict[str, int]:
    """
    Load each CSV into its table. Skip missing files with a warning.
    Returns dict mapping table name to rows loaded.
    """
    paths = get_data_paths()
    counts: dict[str, int] = {}

    with Session(engine) as session:
        # transfer_partners (processed)
        df = _read_csv(paths["transfer_partners"])
        if df is None:
            print("Warning: transfer_partners_normalized.csv not found; skipping transfer_partners.")
        else:
            n = _load_df_into_table(session, df, TransferPartner, TRANSFER_PARTNERS_MAP)
            counts["transfer_partners"] = n

        # simulated_award_prices (processed)
        df = _read_csv(paths["simulated_award_prices"])
        if df is None:
            print("Warning: simulated_award_prices.csv not found; skipping simulated_award_prices.")
        else:
            n = _load_df_into_table(session, df, SimulatedAwardPrice, SIMULATED_AWARD_PRICES_MAP)
            counts["simulated_award_prices"] = n

        # routes (openflights)
        df = _read_csv(paths["openflights_routes"])
        if df is None:
            print("Warning: openflights_routes.csv not found; skipping routes.")
        else:
            n = _load_df_into_table(session, df, Route, ROUTES_MAP)
            counts["routes"] = n

        # airports (optional)
        df = _read_csv(paths["airports"])
        if df is None:
            print("Warning: airports.csv not found; skipping airports.")
        else:
            n = _load_df_into_table(session, df, Airport, AIRPORTS_MAP)
            counts["airports"] = n

        # airlines (optional)
        df = _read_csv(paths["airlines"])
        if df is None:
            print("Warning: airlines.csv not found; skipping airlines.")
        else:
            n = _load_df_into_table(session, df, Airline, AIRLINES_MAP)
            counts["airlines"] = n

        session.commit()

    return counts


def main() -> None:
    """Create or replace SQLite DB, load CSVs, print row counts per table."""
    engine = get_engine()
    create_or_replace_tables(engine)
    counts = load_all(engine)

    print(f"Database: {get_db_path()}")
    for table in ["airports", "airlines", "routes", "transfer_partners", "simulated_award_prices"]:
        n = counts.get(table, 0)
        print(f"  {table}: {n} rows")
    print(f"  Total: {sum(counts.values())} rows")


if __name__ == "__main__":
    main()
