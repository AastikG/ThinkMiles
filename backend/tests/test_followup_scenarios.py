"""
Integration tests for follow-up question scenarios.
Simulates exactly what the frontend sends after a user gets flight results.

Run from project root:
  python -m backend.tests.test_followup_scenarios
"""

import os
import sys
import traceback
from pathlib import Path

# Path setup
PROJECT_ROOT = Path(__file__).parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(BACKEND_DIR))

# Load .env exactly as main.py does
try:
    from dotenv import load_dotenv
    for candidate in [
        PROJECT_ROOT / ".env",
        BACKEND_DIR / ".env",
        Path(".env"),
    ]:
        if candidate.exists():
            load_dotenv(candidate, override=False)
            break
except ImportError:
    pass

import os
print("ENV CHECK:")
print(f"  ANTHROPIC_API_KEY : {'SET' if os.environ.get('ANTHROPIC_API_KEY') else 'MISSING'}")
print(f"  OPENAI_API_KEY    : {'SET' if os.environ.get('OPENAI_API_KEY') else 'MISSING'}")
print(f"  PINECONE_API_KEY  : {'SET' if os.environ.get('PINECONE_API_KEY') else 'MISSING'}")
print()

from sqlalchemy.orm import Session
from app.ingestion.seed_loader import get_engine
from app.agents.multi_agent_orchestrator import MultiAgentOrchestrator
from app.rag.rag_service import query_rag
from app.agents.what_if_agent import run_what_if

# Shared context — mirrors what the frontend has after a JFK→LHR business search
CTX = dict(
    origin="JFK",
    destination="LHR",
    cabin_class="business",
    balances={"Amex": 60000, "Chase": 40000},
    limit=10,
)

PASS_COUNT = 0
FAIL_COUNT = 0


def safe_print(s: str):
    """Print stripping non-ASCII chars that crash Windows cp1252 terminal."""
    try:
        print(s)
    except UnicodeEncodeError:
        print(s.encode("ascii", errors="replace").decode("ascii"))


def run(label: str, fn):
    global PASS_COUNT, FAIL_COUNT
    safe_print(f"\n[TEST] {label}")
    try:
        result = fn()
        PASS_COUNT += 1
        result_str = str(result).encode("ascii", errors="replace").decode("ascii")
        safe_print(f"  [PASS] {result_str[:120]}")
    except AssertionError as exc:
        FAIL_COUNT += 1
        safe_print(f"  [FAIL] AssertionError: {exc}")
        traceback.print_exc()
    except Exception as exc:
        FAIL_COUNT += 1
        safe_print(f"  [FAIL] {type(exc).__name__}: {str(exc)[:200]}")
        traceback.print_exc()


# ---------------------------------------------------------------------------
# Section 1: RAG pipeline (used for general knowledge questions)
# ---------------------------------------------------------------------------

def test_rag_why_amex():
    res = query_rag("best way to use Amex points for business class", top_k=3)
    assert res["answer"], "Empty answer"
    return f"answer len={len(res['answer'])}, sources={len(res['sources'])}"

def test_rag_transfer_strategy():
    res = query_rag("how do I transfer Chase points to United Airlines?", top_k=3)
    assert res["answer"], "Empty answer"
    return f"{res['answer'][:80]}..."

def test_rag_sweet_spot():
    res = query_rag("what are the best sweet spots for award travel?", top_k=3)
    assert res["answer"], "Empty answer"
    return f"{res['answer'][:80]}..."

def test_rag_cpp():
    res = query_rag("what is cents per point and is 1.5 cpp good?", top_k=3)
    assert res["answer"], "Empty answer"
    return f"{res['answer'][:80]}..."

# ---------------------------------------------------------------------------
# Section 2: What-if agent (cabin/card/comparison scenarios)
# ---------------------------------------------------------------------------

def test_whatif_economy():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="show me economy class instead", **CTX)
        items = res.get("results", [])
        assert isinstance(items, list) and len(items) > 0, f"No results: {res}"
        assert items[0]["cabin_class"] == "economy", f"Wrong cabin: {items[0]['cabin_class']}"
        return f"{len(items)} economy results"

def test_whatif_first_class():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="show me first class options", **CTX)
        items = res.get("results", [])
        assert isinstance(items, list), f"Expected list, got {type(items)}"
        return f"{len(items)} first class results"

def test_whatif_chase_only():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="use only Chase", **CTX)
        assert res["detected_scenario"]["use_only_card"] == "Chase"
        items = res.get("results", [])
        return f"{len(items)} results, Chase-only scenario confirmed"

def test_whatif_amex_only():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="only Amex", **CTX)
        assert res["detected_scenario"]["use_only_card"] == "Amex"
        return f"Amex-only confirmed, {len(res.get('results', []))} results"

def test_whatif_compare_amex_chase():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="compare Amex vs Chase", **CTX)
        data = res.get("results", {})
        assert isinstance(data, dict), f"Expected dict for comparison, got {type(data)}"
        assert "card_a" in data and "card_b" in data
        return f"Comparison: {len(data['card_a'])} Amex, {len(data['card_b'])} Chase results"

def test_whatif_compare_and_syntax():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="Amex and Chase", **CTX)
        data = res.get("results", {})
        assert isinstance(data, dict), f"Expected comparison dict, got {type(data)}"
        return f"'and' syntax comparison: {len(data.get('card_a', []))} + {len(data.get('card_b', []))} results"

def test_whatif_affordable_only():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="show me affordable only", balances={"Amex": 200000, "Chase": 150000},
                          origin="JFK", destination="LHR", cabin_class="economy", limit=20)
        items = res.get("results", [])
        assert all(r.get("affordable") for r in items), "Found unaffordable items in affordable-only"
        return f"{len(items)} affordable-only results"

def test_whatif_best_value():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="show best value options", **CTX)
        items = res.get("results", [])
        return f"{len(items)} results for best value objective"

# ---------------------------------------------------------------------------
# Section 3: Multi-agent orchestrator — exact frontend follow-up scenarios
# ---------------------------------------------------------------------------

def _orchestrate(message: str, **overrides):
    ctx = {**CTX, **overrides}
    engine = get_engine()
    with Session(engine) as s:
        agent = MultiAgentOrchestrator()
        return agent.run(s, message=message, **ctx)

def test_orchestrate_why_best():
    res = _orchestrate("Why was this the best option?")
    assert res["final_answer"], "Empty answer"
    assert len(res["tools_used"]) > 0, "No tools used"
    return f"tools={res['tools_used']}, answer_len={len(res['final_answer'])}"

def test_orchestrate_explain():
    res = _orchestrate("Explain the recommendation and the transfer path")
    assert res["final_answer"], "Empty answer"
    return f"tools={res['tools_used']}, answer: {res['final_answer'][:80]}..."

def test_orchestrate_points_gap():
    res = _orchestrate("How many more points do I need?", balances={"Amex": 10000})
    assert res["final_answer"], "Empty answer"
    assert "compute_points_gap" in res["tools_used"] or "optimize_cards" in res["tools_used"], \
        f"Wrong tools: {res['tools_used']}"
    return f"tools={res['tools_used']}, answer: {res['final_answer'][:80]}..."

def test_orchestrate_can_i_afford():
    res = _orchestrate("Can I afford this with my current points?", balances={"Amex": 5000})
    assert res["final_answer"], "Empty answer"
    return f"tools={res['tools_used']}, answer: {res['final_answer'][:80]}..."

def test_orchestrate_chase_only():
    res = _orchestrate("What if I only use Chase points?")
    assert res["final_answer"], "Empty answer"
    assert "analyze_what_if" in res["tools_used"], f"analyze_what_if not called: {res['tools_used']}"
    return f"tools={res['tools_used']}"

def test_orchestrate_economy_instead():
    res = _orchestrate("Show me economy class instead")
    assert res["final_answer"], "Empty answer"
    assert "analyze_what_if" in res["tools_used"], f"analyze_what_if not called: {res['tools_used']}"
    intermediate = res.get("intermediate_results", {})
    assert "optimization_results" in intermediate, f"No results in intermediate: {list(intermediate.keys())}"
    return f"tools={res['tools_used']}, {len(intermediate.get('optimization_results', []))} results"

def test_orchestrate_compare_cards():
    res = _orchestrate("Compare Amex vs Chase for this route")
    assert res["final_answer"], "Empty answer"
    return f"tools={res['tools_used']}, answer: {res['final_answer'][:80]}..."

def test_orchestrate_transfer_strategy():
    res = _orchestrate("What's the best way to use my Amex points?")
    assert res["final_answer"], "Empty answer"
    assert len(res["tools_used"]) > 0
    return f"tools={res['tools_used']}, answer: {res['final_answer'][:80]}..."

def test_orchestrate_combined():
    res = _orchestrate(
        "Find best business class options and explain which card gives the most value"
    )
    assert res["final_answer"], "Empty answer"
    assert len(res["tools_used"]) >= 1
    return f"tools={res['tools_used']}"

def test_orchestrate_no_route_context():
    """Test knowledge-only query with no route context."""
    engine = get_engine()
    with Session(engine) as s:
        agent = MultiAgentOrchestrator()
        res = agent.run(s, message="How do transfer bonuses work with credit card points?")
        assert res["final_answer"], "Empty answer"
        assert "query_knowledge" in res["tools_used"], f"Expected knowledge tool: {res['tools_used']}"
        return f"tools={res['tools_used']}, answer: {res['final_answer'][:80]}..."

def test_orchestrate_first_class():
    res = _orchestrate("Show me first class options instead")
    assert res["final_answer"], "Empty answer"
    return f"tools={res['tools_used']}, answer: {res['final_answer'][:80]}..."

def test_orchestrate_seat_availability():
    res = _orchestrate("Which option has the most seats available?")
    assert res["final_answer"], "Empty answer"
    return f"tools={res['tools_used']}, answer: {res['final_answer'][:80]}..."

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("=" * 60)
    print("ThinkMiles Follow-up Scenario Tests")
    print("=" * 60)

    print("\n--- SECTION 1: RAG PIPELINE ---")
    run("RAG: Amex business class strategy", test_rag_why_amex)
    run("RAG: Chase to United transfer", test_rag_transfer_strategy)
    run("RAG: Award travel sweet spots", test_rag_sweet_spot)
    run("RAG: Cents per point explanation", test_rag_cpp)

    print("\n--- SECTION 2: WHAT-IF AGENT ---")
    run("What-if: economy instead", test_whatif_economy)
    run("What-if: first class", test_whatif_first_class)
    run("What-if: Chase only", test_whatif_chase_only)
    run("What-if: Amex only", test_whatif_amex_only)
    run("What-if: Amex vs Chase (vs syntax)", test_whatif_compare_amex_chase)
    run("What-if: Amex and Chase (and syntax)", test_whatif_compare_and_syntax)
    run("What-if: affordable only filter", test_whatif_affordable_only)
    run("What-if: best value objective", test_whatif_best_value)

    print("\n--- SECTION 3: MULTI-AGENT ORCHESTRATOR ---")
    run("Orchestrate: 'Why was this best?'", test_orchestrate_why_best)
    run("Orchestrate: 'Explain the recommendation'", test_orchestrate_explain)
    run("Orchestrate: 'How many more points?'", test_orchestrate_points_gap)
    run("Orchestrate: 'Can I afford this?'", test_orchestrate_can_i_afford)
    run("Orchestrate: 'Only Chase points'", test_orchestrate_chase_only)
    run("Orchestrate: 'Economy instead'", test_orchestrate_economy_instead)
    run("Orchestrate: 'Compare Amex vs Chase'", test_orchestrate_compare_cards)
    run("Orchestrate: 'Best way to use Amex'", test_orchestrate_transfer_strategy)
    run("Orchestrate: combined optimization + knowledge", test_orchestrate_combined)
    run("Orchestrate: no route context (pure knowledge)", test_orchestrate_no_route_context)
    run("Orchestrate: 'Show first class instead'", test_orchestrate_first_class)
    run("Orchestrate: 'Which has most seats?'", test_orchestrate_seat_availability)

    total = PASS_COUNT + FAIL_COUNT
    print("\n" + "=" * 60)
    print(f"RESULT: {PASS_COUNT}/{total} passed, {FAIL_COUNT}/{total} failed")
    print("=" * 60)
    return FAIL_COUNT


if __name__ == "__main__":
    sys.exit(main())
