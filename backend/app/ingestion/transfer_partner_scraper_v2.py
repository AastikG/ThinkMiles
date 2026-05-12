"""
Noisy-but-structured scraper for TPG transfer partner pages.

Collects raw candidate content (tables, lists, headings, paragraphs near
relevant headings) for later AI filtering. Does not finalize partner names.
Uses requests + BeautifulSoup + pandas. Output: data/raw/transfer_partners_tpg_raw.csv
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
    "section_heading",
    "content_type",
    "raw_text",
    "raw_html_snippet",
    "position_index",
]

RELEVANT_HEADING_WORDS = ["transfer", "partner", "airline", "hotel", "loyalty"]
MAX_HTML_SNIPPET_LEN = 500
MAX_PARAGRAPH_LEN = 800  # only keep short paragraph-like content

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


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------


def fetch_html(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> str:
    """Fetch page HTML with polite headers. Raises requests.RequestException on failure."""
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


def find_article_container(soup: BeautifulSoup) -> Tag | None:
    """Return first matching article/main/content-like container, or None."""
    for sel in ARTICLE_SELECTORS:
        el = soup.select_one(sel)
        if el:
            return el
    return None


def clean_text(text: str) -> str:
    """Normalize whitespace; return empty string if nothing left."""
    if not text or not isinstance(text, str):
        return ""
    t = text.strip()
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"[\u200b-\u200d\ufeff]", "", t)
    return t.strip()


def is_relevant_heading(text: str) -> bool:
    """True if heading text contains any of the relevant words (transfer, partner, etc.)."""
    if not text:
        return False
    lower = text.lower()
    return any(w in lower for w in RELEVANT_HEADING_WORDS)


def _trim_snippet(html: str, max_len: int = MAX_HTML_SNIPPET_LEN) -> str:
    """Trim raw HTML to a manageable length."""
    if not html:
        return ""
    s = html.strip()
    if len(s) <= max_len:
        return s
    return s[:max_len] + "…"


# -----------------------------------------------------------------------------
# Extraction (all return list of dicts with output columns)
# -----------------------------------------------------------------------------


def extract_headings(container: Tag) -> list[dict[str, Any]]:
    """Extract h1/h2/h3 as candidates; section_heading = same as raw_text for headings."""
    rows: list[dict[str, Any]] = []
    for i, tag in enumerate(container.find_all(["h1", "h2", "h3"])):
        text = clean_text(tag.get_text(separator=" ", strip=True))
        if not text:
            continue
        snippet = _trim_snippet(str(tag)[:MAX_HTML_SNIPPET_LEN])
        rows.append({
            "section_heading": text,
            "content_type": "heading",
            "raw_text": text,
            "raw_html_snippet": snippet,
            "position_index": i,
        })
    return rows


def extract_table_candidates(container: Tag) -> list[dict[str, Any]]:
    """Extract from tables: each cell and each row's combined text as candidates."""
    rows: list[dict[str, Any]] = []
    idx = 0
    for table in container.select("table"):
        table_heading = ""
        prev_heading = table.find_previous(["h1", "h2", "h3", "h4"])
        if prev_heading:
            table_heading = clean_text(prev_heading.get_text(separator=" ", strip=True))

        for tr in table.select("tr"):
            cells = tr.select("td, th")
            cell_texts = [clean_text(c.get_text(separator=" ", strip=True)) for c in cells]
            row_combined = " | ".join(t for t in cell_texts if t)
            if row_combined:
                rows.append({
                    "section_heading": table_heading,
                    "content_type": "table_row",
                    "raw_text": row_combined,
                    "raw_html_snippet": _trim_snippet(str(tr)),
                    "position_index": idx,
                })
                idx += 1
            for ct in cell_texts:
                if ct:
                    rows.append({
                        "section_heading": table_heading,
                        "content_type": "table_cell",
                        "raw_text": ct,
                        "raw_html_snippet": "",
                        "position_index": idx,
                    })
                    idx += 1
    return rows


def extract_list_candidates(container: Tag) -> list[dict[str, Any]]:
    """Extract list items from ul/ol; section_heading from nearest preceding heading."""
    rows: list[dict[str, Any]] = []
    current_heading = ""
    idx = 0
    for tag in container.find_all(["h1", "h2", "h3", "h4", "ul", "ol"]):
        if tag.name in ("h1", "h2", "h3", "h4"):
            current_heading = clean_text(tag.get_text(separator=" ", strip=True))
            continue
        if tag.name in ("ul", "ol"):
            for li in tag.select(":scope > li"):
                text = clean_text(li.get_text(separator=" ", strip=True))
                if not text:
                    continue
                rows.append({
                    "section_heading": current_heading,
                    "content_type": "list_item",
                    "raw_text": text,
                    "raw_html_snippet": _trim_snippet(str(li)),
                    "position_index": idx,
                })
                idx += 1
    return rows


def extract_paragraph_candidates(container: Tag) -> list[dict[str, Any]]:
    """Extract short paragraph-like content only near relevant headings."""
    rows: list[dict[str, Any]] = []
    idx = 0
    for heading in container.find_all(["h1", "h2", "h3", "h4"]):
        if not is_relevant_heading(heading.get_text(strip=True) or ""):
            continue
        section_heading = clean_text(heading.get_text(separator=" ", strip=True))
        for sib in heading.find_next_siblings():
            if sib.name in ("h1", "h2", "h3", "h4"):
                break
            if sib.name == "p":
                text = clean_text(sib.get_text(separator=" ", strip=True))
                if not text or len(text) > MAX_PARAGRAPH_LEN:
                    continue
                rows.append({
                    "section_heading": section_heading,
                    "content_type": "paragraph",
                    "raw_text": text,
                    "raw_html_snippet": _trim_snippet(str(sib)),
                    "position_index": idx,
                })
                idx += 1
    return rows


# -----------------------------------------------------------------------------
# Pipeline: scrape page -> candidates -> dedupe -> CSV
# -----------------------------------------------------------------------------


def scrape_page(
    url: str,
    source_page: str,
    card_program: str,
    container: Tag,
) -> list[dict[str, Any]]:
    """
    Extract all candidate rows from container; add source_page and card_program.
    Deduplicate by exact raw_text within this page.
    """
    all_rows: list[dict[str, Any]] = []
    for r in extract_headings(container):
        r["source_page"] = source_page
        r["card_program"] = card_program
        all_rows.append(r)
    for r in extract_table_candidates(container):
        r["source_page"] = source_page
        r["card_program"] = card_program
        all_rows.append(r)
    for r in extract_list_candidates(container):
        r["source_page"] = source_page
        r["card_program"] = card_program
        all_rows.append(r)
    for r in extract_paragraph_candidates(container):
        r["source_page"] = source_page
        r["card_program"] = card_program
        all_rows.append(r)

    # Deduplicate exact raw_text within same source_page
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for r in all_rows:
        key = (r.get("source_page") or "", (r.get("raw_text") or "").strip())
        if not key[1]:
            continue
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def get_output_path() -> Path:
    """Path for raw CSV under data/raw."""
    root = Path(__file__).resolve().parent.parent.parent.parent
    return root / "data" / "raw" / "transfer_partners_tpg_raw.csv"


def save_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8", columns=OUTPUT_COLUMNS)


def main() -> None:
    """Fetch each page, extract candidates from article container, save raw CSV, print debug summary."""
    all_rows: list[dict[str, Any]] = []
    output_path = get_output_path()

    for url in TPG_PAGES:
        try:
            html = fetch_html(url)
        except requests.RequestException as e:
            print(f"  Skip {url}: {e}")
            continue

        soup = BeautifulSoup(html, "lxml")
        page_title = soup.title.get_text(strip=True) if soup.title else None
        card_program = detect_card_program(url, page_title)
        container = find_article_container(soup)

        if not container:
            print(f"  [{card_program}] {url}")
            print("    article container: not found")
            print("    headings=0 table=0 list=0 paragraph=0 total_rows=0")
            continue

        n_headings = len(extract_headings(container))
        n_table = len(extract_table_candidates(container))
        n_list = len(extract_list_candidates(container))
        n_paragraph = len(extract_paragraph_candidates(container))

        page_rows = scrape_page(url, url, card_program, container)
        all_rows.extend(page_rows)

        print(f"  [{card_program}] {url}")
        print(f"    headings: {n_headings}  table: {n_table}  list: {n_list}  paragraph: {n_paragraph}")
        print(f"    total rows written: {len(page_rows)}")

    df = pd.DataFrame(all_rows, columns=OUTPUT_COLUMNS)
    save_csv(df, output_path)
    print(f"\n  Saved {len(all_rows)} rows to {output_path}")


if __name__ == "__main__":
    main()
