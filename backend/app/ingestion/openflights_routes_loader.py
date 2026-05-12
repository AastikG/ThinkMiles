"""
Load OpenFlights routes data and normalize to a CSV for ThinkMiles1.

Downloads routes.dat from the public OpenFlights repository, parses the
fixed column format, and writes data/raw/openflights_routes.csv.
Uses requests and pandas. Handles missing fields (e.g. \\N).
"""

from pathlib import Path
from typing import Any

import pandas as pd
import requests

# -----------------------------------------------------------------------------
# OpenFlights routes.dat: no header, comma-separated
# Columns: Airline, Airline ID, Source airport, Source ID, Dest airport, Dest ID, Codeshare, Stops, Equipment
# -----------------------------------------------------------------------------

ROUTES_URL = "https://raw.githubusercontent.com/jpatokal/openflights/master/data/routes.dat"
DEFAULT_TIMEOUT = 60

OUTPUT_COLUMNS = [
    "airline_code",
    "source_airport",
    "destination_airport",
    "codeshare",
    "stops",
    "equipment",
]

# Column indices in routes.dat (0-based)
COL_AIRLINE = 0
COL_SOURCE_AIRPORT = 2
COL_DEST_AIRPORT = 4
COL_CODESHARE = 6
COL_STOPS = 7
COL_EQUIPMENT = 8


def fetch_routes(url: str = ROUTES_URL, timeout: int = DEFAULT_TIMEOUT) -> str:
    """Download routes.dat content. Raises requests.RequestException on failure."""
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    resp.encoding = resp.encoding or "utf-8"
    return resp.text


def _clean(value: Any) -> str | int | None:
    """Replace OpenFlights \\N and empty strings with None; strip whitespace."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    s = str(value).strip()
    if s == "" or s == "\\N":
        return None
    return s


def _safe_int(value: Any) -> int | None:
    """Parse stops as int; return None if missing or invalid."""
    v = _clean(value)
    if v is None:
        return None
    try:
        return int(v)
    except (ValueError, TypeError):
        return None


def load_routes_df(text: str) -> pd.DataFrame:
    """
    Parse routes.dat content into a DataFrame with normalized columns.
    Handles missing fields (\\N, empty) by converting to None/empty string.
    """
    from io import StringIO

    # No header; comma-separated; some fields may contain commas in quotes (e.g. equipment)
    df = pd.read_csv(
        StringIO(text),
        header=None,
        encoding="utf-8",
        on_bad_lines="skip",
        na_values=["", "\\N", "\\\\N"],
        keep_default_na=False,
    )
    # Ensure we have at least 9 columns (pad with empty if needed)
    for i in range(9):
        if i >= len(df.columns):
            df[i] = None
    df = df.iloc[:, :9]

    rows: list[dict[str, Any]] = []
    for _, r in df.iterrows():
        airline = _clean(r.iloc[COL_AIRLINE])
        source = _clean(r.iloc[COL_SOURCE_AIRPORT])
        dest = _clean(r.iloc[COL_DEST_AIRPORT])
        codeshare = _clean(r.iloc[COL_CODESHARE])
        stops = _safe_int(r.iloc[COL_STOPS])
        equipment = _clean(r.iloc[COL_EQUIPMENT])
        # Skip rows with no airline or no route
        if not airline or not source or not dest:
            continue
        rows.append({
            "airline_code": airline,
            "source_airport": source,
            "destination_airport": dest,
            "codeshare": codeshare if codeshare else "",
            "stops": stops if stops is not None else "",
            "equipment": equipment if equipment else "",
        })

    return pd.DataFrame(rows, columns=OUTPUT_COLUMNS)


def get_output_path() -> Path:
    """Output path for normalized routes CSV under data/raw."""
    root = Path(__file__).resolve().parent.parent.parent.parent
    return root / "data" / "raw" / "openflights_routes.csv"


def save_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8", columns=OUTPUT_COLUMNS)


def main() -> None:
    """Download OpenFlights routes, normalize, save CSV, and print summary."""
    print("Fetching OpenFlights routes...")
    text = fetch_routes()
    df = load_routes_df(text)
    out = get_output_path()
    save_csv(df, out)
    print(f"Total rows loaded: {len(df)}")
    print(f"Output: {out}")


if __name__ == "__main__":
    main()
