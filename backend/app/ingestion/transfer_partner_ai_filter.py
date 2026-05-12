"""
LLM-based extraction of transfer partners from noisy scraped candidate rows.

Reads data/raw/transfer_partners_tpg_raw.csv (v2 scraper output), processes in
batches by card_program and source_page, calls the OpenAI API with a strict
extraction prompt (JSON-only output), then post-processes and saves
data/raw/transfer_partners_tpg_clean.csv.
"""

import json
import os
import re
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# -----------------------------------------------------------------------------
# Schema and paths
# -----------------------------------------------------------------------------

RAW_COLUMNS = [
    "source_page",
    "card_program",
    "section_heading",
    "content_type",
    "raw_text",
    "raw_html_snippet",
    "position_index",
]

OUTPUT_COLUMNS = [
    "source_page",
    "card_program",
    "partner_name",
    "partner_type",
    "transfer_ratio",
    "notes",
]

# Promotional phrases: reject rows whose partner_name contains these
PROMO_PHRASES = [
    "welcome offer", "earn ", "bonus", "statement credit", "annual fee",
    "travel credit", "top rated", "global entry", "tsa precheck", "book through",
    "account opening", "cardholder year", "member fdic", "premium travel",
    "lost luggage", "trip cancellation", "delivery fees", "dashpass", "spend $",
]

HOTEL_INDICATORS = ["hilton", "marriott", "hyatt", "ihg", "wyndham", "choice"]
MAX_PARTNER_NAME_LEN = 120


def get_raw_path() -> Path:
    root = Path(__file__).resolve().parent.parent.parent.parent
    return root / "data" / "raw" / "transfer_partners_tpg_raw.csv"


def get_clean_path() -> Path:
    root = Path(__file__).resolve().parent.parent.parent.parent
    return root / "data" / "raw" / "transfer_partners_tpg_clean.csv"


# -----------------------------------------------------------------------------
# OpenAI API call
# -----------------------------------------------------------------------------


def call_llm_for_extraction(
    prompt: str,
    *,
    model: str = "gpt-4o-mini",
    max_tokens: int = 2048,
    temperature: float = 0.0,
) -> str:
    """
    Send the extraction prompt to the OpenAI API. Uses response_format to force
    JSON-only output. Raises if OPENAI_API_KEY is missing or API call fails.
    """
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "OPENAI_API_KEY is not set. Add it to your .env file or environment."
        )
    client = OpenAI(api_key=api_key)
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
        temperature=temperature,
        response_format={"type": "json_object"},
    )
    content = response.choices[0].message.content
    return content if content else "{}"


# -----------------------------------------------------------------------------
# Prompt building
# -----------------------------------------------------------------------------


def build_extraction_prompt(
    card_program: str,
    source_page: str,
    candidates: list[dict[str, Any]],
) -> str:
    """
    Build a strict extraction prompt. The LLM must only output transfer partners
    explicitly named in the candidate text; no hallucination.
    """
    lines = []
    for i, c in enumerate(candidates[:200], 1):  # cap to avoid token limits
        section = c.get("section_heading") or ""
        ctype = c.get("content_type") or ""
        text = (c.get("raw_text") or "").strip()
        if not text:
            continue
        lines.append(f"[{i}] (section: {section}; type: {ctype})\n{text}")
    block = "\n\n".join(lines)
    return f"""You are extracting transfer partner names from scraped web content for a credit card rewards guide.

Card program: {card_program}
Source page: {source_page}

Below are candidate text snippets. Extract ONLY transfer partners (airlines and hotels) that are EXPLICITLY mentioned as transfer partners in this text. Do not invent or assume any names. If no transfer partners are clearly named, return an empty list.

Rules:
- Output a single JSON object with one key "partners" whose value is an array of objects.
- Each object must have: "partner_name" (string), "partner_type" ("airline" or "hotel", optional), "transfer_ratio" (e.g. "1:1", optional), "notes" (string, optional).
- Use the exact program name from the text when possible (e.g. "British Airways Executive Club").
- If you find no transfer partners, return: {{"partners": []}}

Candidate text:

{block}

Respond with only this JSON object (no markdown, no explanation): {{"partners": [...]}}"""


# -----------------------------------------------------------------------------
# Parse LLM response
# -----------------------------------------------------------------------------


def parse_llm_response(response: str) -> list[dict[str, Any]]:
    """
    Parse the LLM reply (expected: JSON object with "partners" array, or raw array).
    Returns empty list on parse error or invalid content.
    """
    if not response or not isinstance(response, str):
        return []
    text = response.strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    # Prefer {"partners": [...]} from JSON mode
    if isinstance(data, dict) and "partners" in data:
        arr = data["partners"]
    elif isinstance(data, list):
        arr = data
    else:
        return []
    if not isinstance(arr, list):
        return []
    out: list[dict[str, Any]] = []
    for item in arr:
        if not isinstance(item, dict):
            continue
        name = item.get("partner_name") or item.get("name")
        if not name or not str(name).strip():
            continue
        out.append({
            "partner_name": str(name).strip(),
            "partner_type": item.get("partner_type"),
            "transfer_ratio": item.get("transfer_ratio"),
            "notes": item.get("notes"),
        })
    return out


# -----------------------------------------------------------------------------
# Post-processing
# -----------------------------------------------------------------------------


def normalize_whitespace(text: str) -> str:
    if not text or not isinstance(text, str):
        return ""
    t = text.strip()
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def is_promotional(text: str) -> bool:
    if not text:
        return True
    lower = text.lower()
    return any(p in lower for p in PROMO_PHRASES)


def infer_partner_type(name: str) -> str:
    if not name:
        return "airline"
    lower = name.lower()
    return "hotel" if any(h in lower for h in HOTEL_INDICATORS) else "airline"


def post_process(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate, normalize whitespace, reject promotional text, infer partner_type when missing."""
    seen: set[tuple[str, str, str]] = set()
    out: list[dict[str, Any]] = []
    for r in rows:
        name = normalize_whitespace(r.get("partner_name") or "")
        if not name or len(name) > MAX_PARTNER_NAME_LEN:
            continue
        if is_promotional(name):
            continue
        source = r.get("source_page") or ""
        program = r.get("card_program") or ""
        key = (source, program, name.lower())
        if key in seen:
            continue
        seen.add(key)
        pt = r.get("partner_type")
        if not pt or not str(pt).strip():
            pt = infer_partner_type(name)
        out.append({
            "source_page": source,
            "card_program": program,
            "partner_name": name,
            "partner_type": pt,
            "transfer_ratio": r.get("transfer_ratio"),
            "notes": r.get("notes"),
        })
    return out


# -----------------------------------------------------------------------------
# Pipeline
# -----------------------------------------------------------------------------


def load_raw_csv(path: Path) -> pd.DataFrame:
    """Load raw candidate CSV; require source_page, card_program, raw_text."""
    if not path.is_file():
        return pd.DataFrame(columns=RAW_COLUMNS)
    df = pd.read_csv(path, encoding="utf-8", on_bad_lines="skip")
    for col in ["source_page", "card_program", "raw_text"]:
        if col not in df.columns:
            df[col] = "" if col == "raw_text" else None
    return df


def run_batch(
    batch_number: int,
    card_program: str,
    source_page: str,
    candidates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Run LLM extraction on one batch; return list of partner rows. On invalid JSON, skip batch and return []."""
    if not candidates:
        print(f"  Batch {batch_number}: 0 candidates sent, 0 partners (skipped empty)")
        return []
    prompt = build_extraction_prompt(card_program, source_page, candidates)
    n_candidates = len([c for c in candidates if (c.get("raw_text") or "").strip()])
    try:
        response = call_llm_for_extraction(prompt)
    except Exception as e:
        print(f"  Batch {batch_number}: {n_candidates} candidates sent, 0 partners (API error: {e})")
        return []
    try:
        partners = parse_llm_response(response)
    except Exception as e:
        print(f"  Batch {batch_number}: {n_candidates} candidates sent, 0 partners (parse error: {e})")
        return []
    for p in partners:
        p["source_page"] = source_page
        p["card_program"] = card_program
    print(f"  Batch {batch_number}: {n_candidates} candidates sent, {len(partners)} partners extracted")
    return partners


def run_pipeline(raw_path: Path | None = None, clean_path: Path | None = None) -> pd.DataFrame:
    """
    Load raw CSV, group by (card_program, source_page), run LLM extraction per batch,
    post-process, and return combined DataFrame. Optionally save to clean_path.
    """
    raw_path = raw_path or get_raw_path()
    clean_path = clean_path or get_clean_path()
    df = load_raw_csv(raw_path)
    if df.empty or "raw_text" not in df.columns:
        result = pd.DataFrame(columns=OUTPUT_COLUMNS)
        clean_path.parent.mkdir(parents=True, exist_ok=True)
        result.to_csv(clean_path, index=False, encoding="utf-8")
        return result

    all_partners: list[dict[str, Any]] = []
    grouped = df.groupby(["card_program", "source_page"], dropna=False)
    batches = list(grouped)
    for batch_number, ((card_program, source_page), group) in enumerate(batches, 1):
        candidates = group.to_dict("records")
        batch = run_batch(batch_number, card_program, source_page, candidates)
        all_partners.extend(batch)

    cleaned = post_process(all_partners)
    result = pd.DataFrame(cleaned, columns=OUTPUT_COLUMNS)
    clean_path.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(clean_path, index=False, encoding="utf-8")
    return result


def main() -> None:
    """Load raw candidates, run OpenAI extraction and post-processing, save clean CSV."""
    raw_path = get_raw_path()
    clean_path = get_clean_path()
    print(f"Input:  {raw_path}")
    print("Batches (candidates sent -> partners extracted):")
    df = run_pipeline(raw_path=raw_path, clean_path=clean_path)
    print(f"\nOutput: {clean_path}  ({len(df)} rows)")


if __name__ == "__main__":
    main()
