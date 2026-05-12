"""
Normalize the cleaned transfer partner dataset into a canonical dataset for ThinkMiles1.

Reads data/raw/transfer_partners_tpg_clean.csv, applies name standardization
and deduplication, writes data/processed/transfer_partners_normalized.csv.
"""

import re
from pathlib import Path
from typing import Any

import pandas as pd

# -----------------------------------------------------------------------------
# Paths
# -----------------------------------------------------------------------------

def get_input_path() -> Path:
    root = Path(__file__).resolve().parent.parent.parent.parent
    return root / "data" / "raw" / "transfer_partners_tpg_clean.csv"


def get_output_path() -> Path:
    root = Path(__file__).resolve().parent.parent.parent.parent
    return root / "data" / "processed" / "transfer_partners_normalized.csv"


# -----------------------------------------------------------------------------
# Canonical name mapping (key = normalized for match, value = canonical name)
# -----------------------------------------------------------------------------

CANONICAL_MAPPING = {
    "british airways club": "British Airways Executive Club",
    "british airways club (avios)": "British Airways Executive Club",
    "cathay pacific cathay": "Cathay Pacific Asia Miles",
    "etihad airways guest": "Etihad Guest",
    "singapore airlines krisflyer": "Singapore KrisFlyer",
    "thai royal orchid plus": "Thai Airways Royal Orchid Plus",
    "aer lingus aerclub (avios)": "Aer Lingus AerClub",
    "iberia club (avios)": "Iberia Plus",
    "iberia club": "Iberia Plus",
    "qatar airways privilege club (avios)": "Qatar Airways Privilege Club",
    # Secondary mapping (cleanup / likely variants)
    "alaska airlines atmos rewards": "Alaska Airlines Mileage Plan",
    "cathay asia miles": "Cathay Pacific Asia Miles",
    "i prefer hotel rewards": "I Prefer Rewards",
    "virgin red (airlines + hotels)": "Virgin Red",
    "virgin red (airlines and hotels)": "Virgin Red",
}

OUTPUT_COLUMNS = [
    "source_page",
    "card_program",
    "partner_name",
    "canonical_partner_name",
    "partner_type",
    "transfer_ratio",
    "notes",
]


def normalize_whitespace(text: str) -> str:
    if not text or not isinstance(text, str):
        return ""
    t = text.strip()
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def to_canonical(partner_name: str) -> str:
    """Return canonical name if in mapping, else return trimmed original."""
    trimmed = normalize_whitespace(partner_name)
    if not trimmed:
        return trimmed
    key = trimmed.lower()
    return CANONICAL_MAPPING.get(key, trimmed)


def load_input(path: Path) -> pd.DataFrame:
    if not path.is_file():
        return pd.DataFrame()
    return pd.read_csv(path, encoding="utf-8", on_bad_lines="skip")


def run_normalize(df: pd.DataFrame) -> tuple[pd.DataFrame, int, int, set[str]]:
    """
    Apply trimming, canonical mapping, and dedupe by (card_program, canonical_partner_name).
    Returns (result_df, names_normalized_count, unchanged_count, preserved_names_set).
    """
    if df.empty or "partner_name" not in df.columns:
        return pd.DataFrame(columns=OUTPUT_COLUMNS), 0, 0, set()

    normalized_count = 0
    unchanged_count = 0
    preserved: set[str] = set()
    rows: list[dict[str, Any]] = []

    for _, r in df.iterrows():
        raw_name = (r.get("partner_name") or "")
        trimmed = normalize_whitespace(raw_name)
        if not trimmed:
            continue
        canonical = to_canonical(trimmed)
        if canonical != trimmed:
            normalized_count += 1
        else:
            unchanged_count += 1
            preserved.add(trimmed)

        rows.append({
            "source_page": r.get("source_page"),
            "card_program": r.get("card_program"),
            "partner_name": trimmed,
            "canonical_partner_name": canonical,
            "partner_type": r.get("partner_type"),
            "transfer_ratio": r.get("transfer_ratio"),
            "notes": r.get("notes"),
        })

    # Deduplicate by card_program + canonical_partner_name (keep first occurrence)
    seen: set[tuple[str, str]] = set()
    deduped: list[dict[str, Any]] = []
    for row in rows:
        key = (str(row.get("card_program") or "").strip(), (row.get("canonical_partner_name") or "").strip().lower())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(row)

    result = pd.DataFrame(deduped, columns=OUTPUT_COLUMNS)
    return result, normalized_count, unchanged_count, preserved


def save_output(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8", columns=OUTPUT_COLUMNS)


def main() -> None:
    input_path = get_input_path()
    output_path = get_output_path()

    df_in = load_input(input_path)
    n_in = len(df_in)

    if df_in.empty:
        save_output(pd.DataFrame(columns=OUTPUT_COLUMNS), output_path)
        print("Input:  no data")
        print("Output: 0 rows (empty)")
        print("Names normalized: 0")
        print("Unchanged names: 0")
        print("Names preserved without explicit normalization mapping: (none)")
        return

    df_out, names_normalized, unchanged_count, preserved = run_normalize(df_in)
    n_out = len(df_out)
    save_output(df_out, output_path)

    print(f"Input:  {input_path}  ({n_in} rows)")
    print(f"Output: {output_path}  ({n_out} rows)")
    print(f"Names normalized: {names_normalized}")
    print(f"Unchanged names: {unchanged_count}")
    print("Names preserved without explicit normalization mapping:")
    for name in sorted(preserved):
        print(f"  - {name}")


if __name__ == "__main__":
    main()
