"""
Scrape transfer partner information from The Points Guy (TPG) pages.

Debugging-first: page inspection (headings, tables, lists), then extraction
from article content only (tables first, then lists near relevant headings).
Fallback to curated partner lists per card program when extraction finds too few.
Uses requests + BeautifulSoup + pandas only.
"""

import re
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from bs4 import BeautifulSoup, Tag

# -----------------------------------------------------------------------------
# Config
# -----------------------------------------------------------------------------

TPG_PAGES = [
    "https://thepointsguy.com/guide/credit-card-transfer-partners/",
    "https://thepointsguy.com/guide/membership-rewards-partner-guide/",
    "https://thepointsguy.com/guide/chase-ultimate-rewards-transfer-partners/",
    "https://thepointsguy.com/loyalty-programs/citi-transfer-partners/",
]

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
DEFAULT_TIMEOUT = 30

OUTPUT_COLUMNS = [
    "source_page",
    "card_program",
    "partner_name",
    "partner_type",
    "transfer_ratio",
    "notes",
]

# Headings that indicate a transfer-partner section (any of these words)
RELEVANT_HEADING_WORDS = ["transfer", "partner", "airline", "hotel"]

# Hotel brands for partner_type
HOTEL_INDICATORS = ["hilton", "marriott", "hyatt", "ihg", "wyndham", "choice"]

TRANSFER_RATIO_PATTERN = re.compile(r"\d+:\d+")
MAX_PARTNER_NAME_LEN = 80
MIN_VALID_EXTRACTED = 3  # below this, use fallback for that card program

# Reject extracted rows that look like ad copy (not partner names)
NOISE_PHRASES = [
    "welcome offer", "earn ", "bonus", "statement credit", "annual fee",
    "travel credit", "top rated", "global entry", "tsa precheck", "book through",
    "account opening", "cardholder year", "member fdic", "premium travel",
    "lost luggage", "trip cancellation", "delivery fees", "dashpass", "spend $",
]

# -----------------------------------------------------------------------------
# Fallback: curated partners per card program (used when extraction finds too few)
# -----------------------------------------------------------------------------

FALLBACK_PARTNERS: dict[str, list[str]] = {
    "Amex": [
        "Aer Lingus AerClub",
        "AeroMexico Rewards",
        "Air Canada Aeroplan",
        "Air France-KLM Flying Blue",
        "ANA Mileage Club",
        "Avianca LifeMiles",
        "British Airways Executive Club",
        "Cathay Pacific Asia Miles",
        "Delta SkyMiles",
        "Emirates Skywards",
        "Etihad Guest",
        "HawaiianMiles",
        "Iberia Plus",
        "JetBlue TrueBlue",
        "Qantas Frequent Flyer",
        "Qatar Airways Privilege Club",
        "Singapore KrisFlyer",
        "Virgin Atlantic Flying Club",
        "Choice Privileges",
        "Hilton Honors",
        "Marriott Bonvoy",
    ],
    "Chase": [
        "Aer Lingus AerClub",
        "Air Canada Aeroplan",
        "Air France-KLM Flying Blue",
        "British Airways Executive Club",
        "Emirates Skywards",
        "Iberia Plus",
        "JetBlue TrueBlue",
        "Singapore KrisFlyer",
        "Southwest Rapid Rewards",
        "United MileagePlus",
        "Virgin Atlantic Flying Club",
        "IHG One Rewards",
        "Marriott Bonvoy",
        "World of Hyatt",
    ],
    "Citi": [
        "Aeromexico Rewards",
        "Air France-KLM Flying Blue",
        "Avianca LifeMiles",
        "Cathay Pacific Asia Miles",
        "Choice Privileges",
        "Emirates Skywards",
        "Etihad Guest",
        "EVA Air Infinity MileageLands",
        "JetBlue TrueBlue",
        "Qantas Frequent Flyer",
        "Qatar Airways Privilege Club",
        "Singapore KrisFlyer",
        "Thai Airways Royal Orchid Plus",
        "Turkish Miles&Smiles",
        "Virgin Atlantic Flying Club",
        "Wyndham Rewards",
    ],
    "General": [],  # empty unless we extract real rows
}

# -----------------------------------------------------------------------------
# Article container selectors (try in order; restrict scraping to article only)
# -----------------------------------------------------------------------------

ARTICLE_SELECTORS = [
    "article",
    "main",
    "[class*='content']",
    "[class*='article']",
    "[class*='post']",
    "[class*='entry']",
    "[class*='prose']",
    "[class*='body']",
    "[id*='content']",
    "[id*='article']",
    "[id*='main']",
]


def fetch_html(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> str:
    """Fetch page HTML. Raises requests.RequestException on failure."""
    h = headers or DEFAULT_HEADERS
    resp = requests.get(url, headers=h, timeout=timeout)
    resp.raise_for_status()
    resp.encoding = resp.encoding or "utf-8"
    return resp.text


def detect_card_program(url: str, page_title: str | None = None) -> str:
    """Infer card program from URL and optional page title."""
    u = url.lower()
    t = (page_title or "").lower()
    if "membership-rewards" in u or "amex" in t or "membership rewards" in t:
        return "Amex"
    if "chase-ultimate-rewards" in u or "chase" in t or "ultimate rewards" in t:
        return "Chase"
    if "citi-transfer" in u or "citi" in t or "thankyou" in t:
        return "Citi"
    return "General"


def get_article_content(soup: BeautifulSoup) -> Tag | None:
    """Return first matching article/main/content container, or None."""
    for sel in ARTICLE_SELECTORS:
        el = soup.select_one(sel)
        if el:
            return el
    return None


# -----------------------------------------------------------------------------
# Page inspection (debug output)
# -----------------------------------------------------------------------------


def inspect_page(soup: BeautifulSoup, url: str, card_program: str) -> Tag | None:
    """
    Print page structure for debugging: title, h1/h2/h3, table/list counts,
    first 10 list items, first few table rows. Returns article content tag or None.
    """
    title = soup.title.get_text(strip=True) if soup.title else ""
    print(f"\n  [inspect] {url}")
    print(f"  page title: {title}")
    print(f"  card_program: {card_program}")

    content = get_article_content(soup)
    scope = content if content else soup

    headings: list[str] = []
    for tag in scope.find_all(["h1", "h2", "h3"]):
        text = tag.get_text(strip=True)
        if text:
            headings.append(f"    <{tag.name}> {text}")
    print("  headings (h1/h2/h3):")
    if headings:
        for h in headings:
            print(h)
    else:
        print("    (none)")

    tables = scope.select("table")
    lists = scope.select("ul, ol")
    print(f"  number of tables: {len(tables)}")
    print(f"  number of ul/ol lists: {len(lists)}")

    list_items = scope.select("ul li, ol li")
    print("  first 10 list items (article body):")
    for i, li in enumerate(list_items[:10]):
        text = li.get_text(separator=" ", strip=True)
        preview = (text[:80] + "…") if len(text) > 80 else text
        print(f"    {i+1}. {preview}")
    if len(list_items) == 0:
        print("    (none)")

    if tables:
        print("  first few table rows (cell text):")
        for ti, table in enumerate(tables[:2]):
            for ri, tr in enumerate(table.select("tr")[:5]):
                cells = tr.select("td, th")
                texts = [c.get_text(strip=True)[:40] for c in cells]
                print(f"    table{ti+1} row{ri+1}: {texts}")

    return content


# -----------------------------------------------------------------------------
# Extraction (tables first, then lists near relevant headings only)
# -----------------------------------------------------------------------------


def _clean(text: str) -> str:
    if not text or not isinstance(text, str):
        return ""
    t = text.strip()
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def _extract_ratio(text: str) -> str | None:
    m = TRANSFER_RATIO_PATTERN.search(text or "")
    return m.group(0) if m else None


def _infer_partner_type(name: str) -> str:
    if not name:
        return "airline"
    lower = name.lower()
    return "hotel" if any(h in lower for h in HOTEL_INDICATORS) else "airline"


def _is_likely_partner_name(name: str) -> bool:
    """Filter out obvious ad copy so we only count real partner-like rows."""
    if not name or len(name) > MAX_PARTNER_NAME_LEN or len(name) < 3:
        return False
    lower = name.lower()
    if any(p in lower for p in NOISE_PHRASES):
        return False
    if name.endswith(".") and len(name.split()) > 6:
        return False
    return True


def extract_from_tables(
    content: Tag,
    source_page: str,
    card_program: str,
) -> list[dict[str, Any]]:
    """Extract partner-like rows from tables (first cell = partner name when plausible)."""
    rows: list[dict[str, Any]] = []
    for table in content.select("table"):
        for tr in table.select("tr"):
            cells = tr.select("td")
            if not cells:
                continue
            first = _clean(cells[0].get_text(separator=" ", strip=True))
            if not first or len(first) > MAX_PARTNER_NAME_LEN:
                continue
            combined = " ".join(_clean(c.get_text(separator=" ", strip=True)) for c in cells)
            rows.append({
                "source_page": source_page,
                "card_program": card_program,
                "partner_name": first,
                "partner_type": _infer_partner_type(first),
                "transfer_ratio": _extract_ratio(combined),
                "notes": None,
            })
    return rows


def extract_from_lists_near_headings(
    content: Tag,
    source_page: str,
    card_program: str,
) -> list[dict[str, Any]]:
    """Extract only from ul/ol that appear under headings containing transfer/partner/airline/hotel."""
    rows: list[dict[str, Any]] = []
    for heading in content.find_all(["h1", "h2", "h3", "h4"]):
        title = (heading.get_text(strip=True) or "").lower()
        if not any(w in title for w in RELEVANT_HEADING_WORDS):
            continue
        for sib in heading.find_next_siblings():
            if sib.name in ("h1", "h2", "h3", "h4"):
                break
            if sib.name in ("ul", "ol"):
                for li in sib.select("li"):
                    text = _clean(li.get_text(separator=" ", strip=True))
                    if not text or len(text) > MAX_PARTNER_NAME_LEN:
                        continue
                    rows.append({
                        "source_page": source_page,
                        "card_program": card_program,
                        "partner_name": text[:MAX_PARTNER_NAME_LEN],
                        "partner_type": _infer_partner_type(text),
                        "transfer_ratio": _extract_ratio(text),
                        "notes": None,
                    })
            if sib.name == "table":
                for tr in sib.select("tr"):
                    cells = tr.select("td")
                    if not cells:
                        continue
                    first = _clean(cells[0].get_text(separator=" ", strip=True))
                    if first and len(first) <= MAX_PARTNER_NAME_LEN:
                        combined = " ".join(_clean(c.get_text(separator=" ", strip=True)) for c in cells)
                        rows.append({
                            "source_page": source_page,
                            "card_program": card_program,
                            "partner_name": first,
                            "partner_type": _infer_partner_type(first),
                            "transfer_ratio": _extract_ratio(combined),
                            "notes": None,
                        })
    return rows


def extract_page_partners(
    soup: BeautifulSoup,
    url: str,
    card_program: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Extract from article content only: tables first, then lists near relevant headings.
    Returns (raw_candidates, valid_partners). raw = all rows; valid = filtered by _is_likely_partner_name.
    """
    content = get_article_content(soup)
    if not content:
        return [], []
    raw_list: list[dict[str, Any]] = []
    raw_list.extend(extract_from_tables(content, url, card_program))
    raw_list.extend(extract_from_lists_near_headings(content, url, card_program))
    seen: set[str] = set()
    valid: list[dict[str, Any]] = []
    for r in raw_list:
        name = (r.get("partner_name") or "").strip()
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        if _is_likely_partner_name(name):
            valid.append(r)
    return raw_list, valid


def fallback_rows(source_page: str, card_program: str) -> list[dict[str, Any]]:
    """Build rows from curated fallback list for the card program."""
    names = FALLBACK_PARTNERS.get(card_program, [])
    return [
        {
            "source_page": source_page,
            "card_program": card_program,
            "partner_name": name,
            "partner_type": _infer_partner_type(name),
            "transfer_ratio": None,
            "notes": None,
        }
        for name in names
    ]


# -----------------------------------------------------------------------------
# Output paths and save
# -----------------------------------------------------------------------------


def get_output_paths() -> tuple[Path, Path]:
    root = Path(__file__).resolve().parent.parent.parent.parent
    raw_dir = root / "data" / "raw"
    return raw_dir / "transfer_partners_tpg_raw.csv", raw_dir / "transfer_partners_tpg_clean.csv"


def save_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8", columns=OUTPUT_COLUMNS)


# -----------------------------------------------------------------------------
# Main pipeline
# -----------------------------------------------------------------------------


def main() -> None:
    """Fetch each page, inspect structure, extract or fallback, save raw + clean CSVs."""
    raw_path, clean_path = get_output_paths()
    all_raw: list[dict[str, Any]] = []
    all_clean: list[dict[str, Any]] = []

    for url in TPG_PAGES:
        try:
            html = fetch_html(url)
        except requests.RequestException as e:
            print(f"  Skip {url}: fetch failed — {e}")
            continue

        soup = BeautifulSoup(html, "lxml")
        page_title = soup.title.get_text(strip=True) if soup.title else None
        card_program = detect_card_program(url, page_title)

        # Page inspection (debug)
        content = inspect_page(soup, url, card_program)

        # Extract only from article content; tables first, then lists near headings
        raw_candidates, extracted = extract_page_partners(soup, url, card_program) if content else ([], [])
        all_raw.extend(raw_candidates)

        # Decide: use extracted if enough valid rows, else fallback
        fallback_list = FALLBACK_PARTNERS.get(card_program, [])
        use_fallback = len(extracted) < MIN_VALID_EXTRACTED and len(fallback_list) > 0
        if use_fallback:
            final = fallback_rows(url, card_program)
        else:
            final = extracted
        all_clean.extend(final)

        # Per-page debug summary
        print(f"  card_program: {card_program}")
        print(f"  extracted partner count: {len(extracted)}")
        print(f"  fallback used: {use_fallback}")
        print(f"  final partner count: {len(final)}")

    # Save
    df_raw = pd.DataFrame(all_raw, columns=OUTPUT_COLUMNS)
    df_clean = pd.DataFrame(all_clean, columns=OUTPUT_COLUMNS)
    save_csv(df_raw, raw_path)
    save_csv(df_clean, clean_path)

    print("\n--- Summary ---")
    print(f"  Raw output:  {raw_path}  ({len(all_raw)} rows)")
    print(f"  Clean output: {clean_path}  ({len(all_clean)} rows)")


if __name__ == "__main__":
    main()
