"""
Generates award travel knowledge documents from ThinkMiles CSV data.
Uses GPT-4o-mini to write human-readable tip documents grounded in the data.
"""

import csv
import os
from collections import defaultdict
from pathlib import Path

from openai import OpenAI

DATA_DIR = Path(__file__).parents[3] / "data" / "processed"
TRANSFER_PARTNERS_CSV = DATA_DIR / "transfer_partners_normalized.csv"
AWARD_PRICES_CSV = DATA_DIR / "simulated_award_prices.csv"


def _load_transfer_partners() -> list[dict]:
    with open(TRANSFER_PARTNERS_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _load_award_prices() -> list[dict]:
    with open(AWARD_PRICES_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def generate_transfer_partner_docs(rows: list[dict]) -> list[dict]:
    """One document per card_program → airline_program relationship."""
    docs = []
    for row in rows:
        if row.get("partner_type", "").lower() != "airline":
            continue
        text = (
            f"{row['card_program']} transfers to {row['canonical_partner_name']} "
            f"at a {row['transfer_ratio']} ratio. {row.get('notes', '').capitalize()}"
        ).strip()
        docs.append({
            "id": f"tp_{row['card_program']}_{row['canonical_partner_name']}".replace(" ", "_"),
            "text": text,
            "metadata": {
                "type": "transfer_partner",
                "card_program": row["card_program"],
                "airline_program": row["canonical_partner_name"],
                "transfer_ratio": row["transfer_ratio"],
            },
        })
    return docs


def generate_card_program_summary_docs(rows: list[dict]) -> list[dict]:
    """One overview document per card program listing all its airline partners."""
    by_card: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        if row.get("partner_type", "").lower() == "airline":
            by_card[row["card_program"]].append(row)

    docs = []
    for card, partners in by_card.items():
        partner_list = ", ".join(
            f"{p['canonical_partner_name']} ({p['transfer_ratio']})" for p in partners
        )
        text = (
            f"{card} has {len(partners)} airline transfer partners: {partner_list}. "
            f"Use {card} points to maximize award travel by transferring to the right program "
            f"for your destination."
        )
        docs.append({
            "id": f"card_summary_{card}".replace(" ", "_"),
            "text": text,
            "metadata": {"type": "card_summary", "card_program": card},
        })
    return docs


def generate_route_summary_docs(price_rows: list[dict], top_n: int = 5) -> list[dict]:
    """
    Groups award prices by (origin, destination, cabin_class) and creates
    a summary document listing the best options for that route+cabin combo.
    Only keeps the top_n cheapest options per group.
    """
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in price_rows:
        key = (row["origin"], row["destination"], row["cabin_class"])
        groups[key].append(row)

    docs = []
    for (origin, dest, cabin), rows in groups.items():
        sorted_rows = sorted(rows, key=lambda r: float(r["simulated_points_required"]))[:top_n]
        options = []
        for r in sorted_rows:
            pts = int(float(r["simulated_points_required"]))
            cash = float(r["estimated_cash_price_usd"])
            cpp = round((cash / pts) * 100, 2) if pts else 0
            options.append(
                f"{r['airline_name']} ({r['airline_program']}): "
                f"{pts:,} points (≈${cash:.0f} cash value, {cpp}¢/pt)"
            )
        cabin_display = cabin.replace("_", " ").title()
        text = (
            f"Award flights from {origin} to {dest} in {cabin_display}: "
            + "; ".join(options)
            + "."
        )
        docs.append({
            "id": f"route_{origin}_{dest}_{cabin}",
            "text": text,
            "metadata": {
                "type": "route_summary",
                "origin": origin,
                "destination": dest,
                "cabin_class": cabin,
            },
        })
    return docs


def generate_ai_knowledge_docs(partner_rows: list[dict]) -> list[dict]:
    """
    Uses GPT-4o-mini to write general award travel strategy tips grounded in
    the actual transfer partner data.
    """
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    by_card: dict[str, list[str]] = defaultdict(list)
    for row in partner_rows:
        if row.get("partner_type", "").lower() == "airline":
            by_card[row["card_program"]].append(row["canonical_partner_name"])

    partner_summary = "\n".join(
        f"- {card}: {', '.join(airlines)}" for card, airlines in by_card.items()
    )

    prompt = f"""You are an expert in airline award travel and credit card points optimization.
Based on the following real transfer partner data, write 8 practical award travel strategy tips.
Each tip should be a self-contained paragraph (3-5 sentences) that a traveler can act on.
Focus on: when to use each card program, sweet spots, transfer bonuses, booking strategies.

Transfer partners:
{partner_summary}

Write exactly 8 tips. Format each tip as:
TIP N: [Title]
[Body paragraph]
"""

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
        max_tokens=2000,
    )

    raw = response.choices[0].message.content or ""
    tips = []
    current_title = ""
    current_body: list[str] = []

    for line in raw.strip().split("\n"):
        line = line.strip()
        if line.startswith("TIP ") and ":" in line:
            if current_title and current_body:
                body = " ".join(current_body).strip()
                tips.append({"title": current_title, "body": body})
            current_title = line.split(":", 1)[1].strip()
            current_body = []
        elif line and current_title:
            current_body.append(line)

    if current_title and current_body:
        tips.append({"title": current_title, "body": " ".join(current_body).strip()})

    docs = []
    for i, tip in enumerate(tips, 1):
        text = f"{tip['title']}: {tip['body']}"
        docs.append({
            "id": f"tip_{i:02d}",
            "text": text,
            "metadata": {"type": "travel_tip", "title": tip["title"]},
        })
    return docs


def generate_all_documents() -> list[dict]:
    """Entry point: returns all knowledge documents ready for embedding."""
    print("Loading CSVs...")
    partner_rows = _load_transfer_partners()
    price_rows = _load_award_prices()

    print(f"  {len(partner_rows)} transfer partner rows")
    print(f"  {len(price_rows)} award price rows")

    print("Generating transfer partner docs...")
    tp_docs = generate_transfer_partner_docs(partner_rows)
    print(f"  {len(tp_docs)} transfer partner docs")

    print("Generating card summary docs...")
    card_docs = generate_card_program_summary_docs(partner_rows)
    print(f"  {len(card_docs)} card summary docs")

    print("Generating route summary docs (this may take a moment)...")
    route_docs = generate_route_summary_docs(price_rows)
    print(f"  {len(route_docs)} route summary docs")

    print("Generating AI knowledge tips via GPT-4o-mini...")
    tip_docs = generate_ai_knowledge_docs(partner_rows)
    print(f"  {len(tip_docs)} AI tip docs")

    return tp_docs + card_docs + tip_docs, route_docs
