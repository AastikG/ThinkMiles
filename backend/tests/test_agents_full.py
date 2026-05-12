"""
Comprehensive test suite for ThinkMiles agents, RAG pipeline, and optimizer.
Run from project root:
  python -m backend.tests.test_agents_full
"""

import os
import sys
import json
import traceback
from pathlib import Path
from typing import Any

# Ensure both project root and backend/ are on the path
PROJECT_ROOT = Path(__file__).parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(BACKEND_DIR))

try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass

from sqlalchemy.orm import Session

from app.ingestion.seed_loader import get_engine
from app.services.recommendation_service import get_recommendations
from app.services.multi_card_optimizer_service import optimize_multi_card
from app.services.explanation_service import generate_explanation
from app.agents.orchestrator_agent import OrchestratorAgent
from app.agents.what_if_agent import run_what_if, parse_what_if
from app.rag.rag_service import query_rag
from app.agents.multi_agent_orchestrator import MultiAgentOrchestrator


PASS = "[PASS]"
FAIL = "[FAIL]"
WARN = "[WARN]"

results: list[dict[str, Any]] = []


def run_test(name: str, fn):
    print(f"\n{'-'*60}")
    print(f"TEST: {name}")
    try:
        outcome = fn()
        if outcome is True or outcome is None:
            print(f"{PASS}")
            results.append({"name": name, "status": "PASS"})
        elif outcome is False:
            print(f"{FAIL} — returned False")
            results.append({"name": name, "status": "FAIL", "detail": "returned False"})
        else:
            print(f"{PASS} — {outcome}")
            results.append({"name": name, "status": "PASS", "detail": str(outcome)})
    except Exception as exc:
        print(f"{FAIL} — {type(exc).__name__}: {exc}")
        traceback.print_exc()
        results.append({"name": name, "status": "FAIL", "detail": f"{type(exc).__name__}: {exc}"})


# ---------------------------------------------------------------------------
# 1. Database / recommendation service
# ---------------------------------------------------------------------------

def test_db_connection():
    from app.ingestion.seed_loader import SimulatedAwardPrice
    engine = get_engine()
    with Session(engine) as s:
        count = s.query(SimulatedAwardPrice).count()
        assert count > 0, f"No rows in simulated_award_prices, got {count}"
        return f"{count:,} award price rows"

def test_recommendation_basic():
    engine = get_engine()
    with Session(engine) as s:
        res = get_recommendations(s, origin="JFK", destination="LHR", cabin_class="business", limit=5)
        assert len(res) > 0, "No recommendations for JFK→LHR business"
        return f"{len(res)} results, top: {res[0]['airline_program']}"

def test_recommendation_economy():
    engine = get_engine()
    with Session(engine) as s:
        res = get_recommendations(s, origin="LAX", destination="NRT", cabin_class="economy", limit=5)
        assert len(res) > 0, "No results for LAX→NRT economy"
        return f"{len(res)} results"

def test_recommendation_no_results():
    engine = get_engine()
    with Session(engine) as s:
        res = get_recommendations(s, origin="ZZZ", destination="QQQ", cabin_class="business", limit=5)
        assert res == [], f"Expected empty list for invalid route, got {res}"
        return "Correctly returns empty for invalid route"

def test_recommendation_card_filter():
    engine = get_engine()
    with Session(engine) as s:
        res = get_recommendations(s, origin="JFK", destination="LHR", cabin_class="business", card_program="Amex", limit=5)
        assert len(res) > 0, "No Amex-filtered results for JFK→LHR"
        return f"{len(res)} results with Amex filter"

# ---------------------------------------------------------------------------
# 2. Multi-card optimizer
# ---------------------------------------------------------------------------

def test_optimizer_basic():
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(
            s,
            origin="JFK", destination="LHR", cabin_class="business",
            balances={"Amex": 60000, "Chase": 40000},
            limit=10,
        )
        assert len(res) > 0, "Optimizer returned no results"
        top = res[0]
        assert "affordable" in top
        assert "required_source_points" in top
        assert "cents_per_point" in top
        return f"{len(res)} results, top: {top['airline_program']} via {top['card_program']}, affordable={top['affordable']}"

def test_optimizer_single_card():
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(
            s,
            origin="JFK", destination="LHR", cabin_class="business",
            balances={"Amex": 150000},
            limit=5,
        )
        assert len(res) > 0
        affordable = [r for r in res if r["affordable"]]
        return f"{len(res)} results, {len(affordable)} affordable with 150k Amex"

def test_optimizer_zero_balance():
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(
            s,
            origin="JFK", destination="LHR", cabin_class="economy",
            balances={"Amex": 0, "Chase": 0},
            limit=5,
        )
        # Should still return results but none affordable
        affordable = [r for r in res if r.get("affordable")]
        assert len(affordable) == 0, "Expected 0 affordable with zero balance"
        return f"{len(res)} results, 0 affordable (correct)"

def test_optimizer_indian_route():
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(
            s,
            origin="BOM", destination="JFK", cabin_class="business",
            balances={"Amex": 80000},
            limit=5,
        )
        return f"{len(res)} results for BOM→JFK business"

# ---------------------------------------------------------------------------
# 3. Explanation service
# ---------------------------------------------------------------------------

def test_explanation_service():
    engine = get_engine()
    with Session(engine) as s:
        results = optimize_multi_card(
            s,
            origin="JFK", destination="LHR", cabin_class="business",
            balances={"Amex": 80000, "Chase": 50000},
            limit=10,
        )
        assert len(results) > 0
        exp = generate_explanation(results=results, user_request="best option", balances={"Amex": 80000}, mode="template")
        d = exp.model_dump() if hasattr(exp, "model_dump") else exp.dict()
        assert d.get("best_option_summary"), "Empty best_option_summary"
        assert d.get("why_it_was_chosen"), "Empty why_it_was_chosen"
        return f"Summary: {d['best_option_summary'][:80]}..."

def test_explanation_empty_results():
    exp = generate_explanation(results=[], user_request="test", balances={}, mode="template")
    d = exp.model_dump() if hasattr(exp, "model_dump") else exp.dict()
    return f"Handles empty results: {d.get('best_option_summary', 'ok')[:60]}"

# ---------------------------------------------------------------------------
# 4. What-if agent parser
# ---------------------------------------------------------------------------

def test_whatif_parser_use_only():
    tests = [
        ("use only Chase", "Chase"),
        ("only amex", "Amex"),
        ("chase only", "Chase"),
        ("just citi", "Citi"),
        ("using chase", "Chase"),
        ("switch to amex", "Amex"),
    ]
    failures = []
    for msg, expected in tests:
        parsed = parse_what_if(msg)
        if parsed.use_only_card != expected:
            failures.append(f"'{msg}' → got '{parsed.use_only_card}', expected '{expected}'")
    if failures:
        raise AssertionError("Parser failures:\n" + "\n".join(failures))
    return f"All {len(tests)} use_only_card patterns parsed correctly"

def test_whatif_parser_cabin():
    tests = [
        ("show economy instead", "economy"),
        ("try business class", "business"),
        ("switch to first", "first"),
        ("premium economy options", "premium_economy"),
    ]
    failures = []
    for msg, expected in tests:
        parsed = parse_what_if(msg)
        if parsed.cabin_override != expected:
            failures.append(f"'{msg}' → got '{parsed.cabin_override}', expected '{expected}'")
    if failures:
        raise AssertionError("Cabin parser failures:\n" + "\n".join(failures))
    return f"All {len(tests)} cabin patterns parsed correctly"

def test_whatif_parser_compare():
    tests = [
        ("compare Amex vs Chase", ("Amex", "Chase")),
        ("Amex and Chase", ("Amex", "Chase")),
        ("Chase vs Citi", ("Chase", "Citi")),
        ("Amex or Citi", ("Amex", "Citi")),
    ]
    failures = []
    for msg, expected in tests:
        parsed = parse_what_if(msg)
        if parsed.compare_cards != expected:
            failures.append(f"'{msg}' → got '{parsed.compare_cards}', expected '{expected}'")
    if failures:
        raise AssertionError("Compare parser failures:\n" + "\n".join(failures))
    return f"All {len(tests)} compare patterns parsed correctly"

# ---------------------------------------------------------------------------
# 5. What-if agent execution
# ---------------------------------------------------------------------------

def test_whatif_cabin_change():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(
            s,
            message="show me economy class instead",
            balances={"Amex": 40000, "Chase": 30000},
            origin="JFK", destination="LHR", cabin_class="business",
            limit=5,
        )
        assert "results" in res
        results_list = res["results"]
        assert isinstance(results_list, list) and len(results_list) > 0
        cabin = results_list[0].get("cabin_class")
        assert cabin == "economy", f"Expected economy, got {cabin}"
        return f"Cabin changed to economy: {len(results_list)} results"

def test_whatif_card_restriction():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(
            s,
            message="use only Chase",
            balances={"Amex": 60000, "Chase": 40000},
            origin="JFK", destination="LHR", cabin_class="business",
            limit=5,
        )
        results_list = res.get("results", [])
        assert isinstance(results_list, list)
        # All results should have Chase as card or 0 Amex balance
        detected = res.get("detected_scenario", {})
        assert detected.get("use_only_card") == "Chase", f"Expected Chase, got {detected.get('use_only_card')}"
        return f"Chase-only: {len(results_list)} results, scenario={detected}"

def test_whatif_card_comparison():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(
            s,
            message="compare Amex vs Chase",
            balances={"Amex": 60000, "Chase": 40000},
            origin="JFK", destination="LHR", cabin_class="business",
            limit=5,
        )
        results_data = res.get("results", {})
        assert isinstance(results_data, dict), f"Expected dict for comparison, got {type(results_data)}"
        assert "card_a" in results_data
        assert "card_b" in results_data
        return f"Comparison: {len(results_data.get('card_a', []))} Amex results, {len(results_data.get('card_b', []))} Chase results"

def test_whatif_affordable_only():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(
            s,
            message="affordable only",
            balances={"Amex": 200000, "Chase": 150000},
            origin="JFK", destination="LHR", cabin_class="economy",
            limit=20,
        )
        results_list = res.get("results", [])
        if isinstance(results_list, list):
            unaffordable = [r for r in results_list if not r.get("affordable")]
            assert len(unaffordable) == 0, f"{len(unaffordable)} unaffordable results in affordable-only"
        return f"{len(results_list)} results, all affordable"

# ---------------------------------------------------------------------------
# 6. Rule-based orchestrator
# ---------------------------------------------------------------------------

def test_orchestrator_explain():
    engine = get_engine()
    with Session(engine) as s:
        agent = OrchestratorAgent()
        res = agent.run(
            s,
            message="why was this the best option?",
            balances={"Amex": 60000},
            origin="JFK", destination="LHR", cabin_class="business",
            limit=5,
        )
        assert res["final_answer"] and res["final_answer"] != "Done.", f"Bad final_answer: {res['final_answer'][:100]}"
        return f"Intent: {res['interpreted_intent']}, answer len: {len(res['final_answer'])}"

def test_orchestrator_points_gap():
    engine = get_engine()
    with Session(engine) as s:
        agent = OrchestratorAgent()
        res = agent.run(
            s,
            message="how many more points do I need?",
            balances={"Amex": 10000},
            origin="JFK", destination="LHR", cabin_class="business",
            limit=5,
        )
        assert res["final_answer"] and "Done." not in res["final_answer"], f"Bad: {res['final_answer']}"
        return f"Points gap answer: {res['final_answer'][:100]}"

def test_orchestrator_transfer_partners():
    engine = get_engine()
    with Session(engine) as s:
        agent = OrchestratorAgent()
        res = agent.run(
            s,
            message="what are the transfer partners for Amex?",
            limit=5,
        )
        assert res["interpreted_intent"] == "get_transfer_partners"
        return f"Transfer partners returned, intent={res['interpreted_intent']}"

# ---------------------------------------------------------------------------
# 7. RAG pipeline
# ---------------------------------------------------------------------------

def test_rag_basic():
    res = query_rag("best way to use Amex points for business class to Europe", top_k=3)
    assert res.get("answer"), "Empty RAG answer"
    assert len(res.get("sources", [])) > 0, "No RAG sources"
    return f"Answer len: {len(res['answer'])}, sources: {len(res['sources'])}"

def test_rag_transfer_question():
    res = query_rag("how do transfer bonuses work with Chase Ultimate Rewards?", top_k=3)
    assert res.get("answer"), "Empty RAG answer"
    return f"Answer: {res['answer'][:80]}..."

def test_rag_route_question():
    res = query_rag("award flights from JFK to LHR in business class", top_k=3)
    assert res.get("answer"), "Empty RAG answer"
    return f"Answer: {res['answer'][:80]}..."

def test_rag_general_strategy():
    res = query_rag("what is cents per point and why does it matter?", top_k=3)
    assert res.get("answer"), "Empty RAG answer"
    return f"Answer: {res['answer'][:80]}..."

# ---------------------------------------------------------------------------
# 8. Multi-agent orchestrator
# ---------------------------------------------------------------------------

def test_multi_agent_optimization():
    engine = get_engine()
    with Session(engine) as s:
        agent = MultiAgentOrchestrator()
        res = agent.run(
            s,
            message="What's the best way to use my points for this route?",
            balances={"Amex": 60000, "Chase": 40000},
            origin="JFK", destination="LHR", cabin_class="business",
            limit=10,
        )
        assert res["final_answer"], "Empty final answer"
        assert len(res["tools_used"]) > 0, "No tools used"
        intermediate = res.get("intermediate_results", {})
        assert "optimization_results" in intermediate or "search_results" in intermediate, \
            f"No results in intermediate: {list(intermediate.keys())}"
        return f"Tools: {res['tools_used']}, answer len: {len(res['final_answer'])}"

def test_multi_agent_knowledge():
    engine = get_engine()
    with Session(engine) as s:
        agent = MultiAgentOrchestrator()
        res = agent.run(
            s,
            message="How do transfer bonuses work and which card has the most airline partners?",
        )
        assert res["final_answer"], "Empty final answer"
        assert "query_knowledge" in res["tools_used"], f"Knowledge tool not used: {res['tools_used']}"
        return f"Tools: {res['tools_used']}, answer: {res['final_answer'][:80]}..."

def test_multi_agent_what_if():
    engine = get_engine()
    with Session(engine) as s:
        agent = MultiAgentOrchestrator()
        res = agent.run(
            s,
            message="What if I only use Chase points?",
            balances={"Amex": 60000, "Chase": 40000},
            origin="JFK", destination="LHR", cabin_class="business",
            limit=10,
        )
        assert res["final_answer"], "Empty final answer"
        assert len(res["tools_used"]) > 0
        return f"Tools: {res['tools_used']}, answer: {res['final_answer'][:80]}..."

def test_multi_agent_combined():
    """Most complex test: optimization + knowledge in one query."""
    engine = get_engine()
    with Session(engine) as s:
        agent = MultiAgentOrchestrator()
        res = agent.run(
            s,
            message="Find me the best business class options and explain which Amex transfer partners are best for this route",
            balances={"Amex": 80000, "Chase": 50000},
            origin="JFK", destination="LHR", cabin_class="business",
            limit=10,
        )
        assert res["final_answer"], "Empty final answer"
        assert len(res["tools_used"]) >= 1
        return f"Tools used: {res['tools_used']}"

def test_multi_agent_points_gap():
    engine = get_engine()
    with Session(engine) as s:
        agent = MultiAgentOrchestrator()
        res = agent.run(
            s,
            message="How many more points do I need to book business class on this route?",
            balances={"Amex": 5000},
            origin="JFK", destination="LHR", cabin_class="business",
            limit=5,
        )
        assert res["final_answer"], "Empty final answer"
        return f"Gap answer: {res['final_answer'][:100]}..."

# ---------------------------------------------------------------------------
# Run all tests
# ---------------------------------------------------------------------------

def main():
    print("=" * 60)
    print("ThinkMiles Full Agent Test Suite")
    print("=" * 60)
    # Force UTF-8 output on Windows
    if hasattr(sys.stdout, 'reconfigure'):
        try:
            sys.stdout.reconfigure(encoding='utf-8')
        except Exception:
            pass

    print("\n[1] DATABASE & RECOMMENDATION SERVICE")
    run_test("DB connection + row count", test_db_connection)
    run_test("Recommendations JFK→LHR business", test_recommendation_basic)
    run_test("Recommendations LAX→NRT economy", test_recommendation_economy)
    run_test("Recommendations invalid route (should return [])", test_recommendation_no_results)
    run_test("Recommendations with Amex card filter", test_recommendation_card_filter)

    print("\n[2] MULTI-CARD OPTIMIZER")
    run_test("Optimizer basic (Amex+Chase, JFK→LHR business)", test_optimizer_basic)
    run_test("Optimizer single card (150k Amex)", test_optimizer_single_card)
    run_test("Optimizer zero balance (expect 0 affordable)", test_optimizer_zero_balance)
    run_test("Optimizer Indian route (BOM→JFK)", test_optimizer_indian_route)

    print("\n[3] EXPLANATION SERVICE")
    run_test("Explanation for optimization results", test_explanation_service)
    run_test("Explanation with empty results (edge case)", test_explanation_empty_results)

    print("\n[4] WHAT-IF PARSER")
    run_test("Parser: use_only_card patterns", test_whatif_parser_use_only)
    run_test("Parser: cabin override patterns", test_whatif_parser_cabin)
    run_test("Parser: compare cards patterns", test_whatif_parser_compare)

    print("\n[5] WHAT-IF AGENT EXECUTION")
    run_test("What-if: cabin change to economy", test_whatif_cabin_change)
    run_test("What-if: card restriction (Chase only)", test_whatif_card_restriction)
    run_test("What-if: card comparison (Amex vs Chase)", test_whatif_card_comparison)
    run_test("What-if: affordable only filter", test_whatif_affordable_only)

    print("\n[6] RULE-BASED ORCHESTRATOR")
    run_test("Orchestrator: explain request", test_orchestrator_explain)
    run_test("Orchestrator: points gap request", test_orchestrator_points_gap)
    run_test("Orchestrator: transfer partners", test_orchestrator_transfer_partners)

    print("\n[7] RAG PIPELINE (Pinecone + OpenAI)")
    run_test("RAG: business class to Europe strategy", test_rag_basic)
    run_test("RAG: transfer bonus question", test_rag_transfer_question)
    run_test("RAG: route-specific question", test_rag_route_question)
    run_test("RAG: general strategy (cents per point)", test_rag_general_strategy)

    print("\n[8] MULTI-AGENT ORCHESTRATOR (Claude API)")
    run_test("Multi-agent: optimization query", test_multi_agent_optimization)
    run_test("Multi-agent: knowledge query", test_multi_agent_knowledge)
    run_test("Multi-agent: what-if scenario", test_multi_agent_what_if)
    run_test("Multi-agent: combined optimization + knowledge", test_multi_agent_combined)
    run_test("Multi-agent: points gap", test_multi_agent_points_gap)

    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    passed = [r for r in results if r["status"] == "PASS"]
    failed = [r for r in results if r["status"] == "FAIL"]
    print(f"✅ Passed: {len(passed)}/{len(results)}")
    print(f"❌ Failed: {len(failed)}/{len(results)}")
    if failed:
        print("\nFailed tests:")
        for r in failed:
            print(f"  ❌ {r['name']}")
            print(f"     {r.get('detail', '')}")
    return len(failed)


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
