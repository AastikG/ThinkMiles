"""
Comprehensive real-user scenario tests for all ThinkMiles agents.
Simulates actual user journeys end-to-end.

Run from project root:
  python -m backend.tests.test_real_user_scenarios
"""
import os, sys, math, traceback
from pathlib import Path

PROJECT_ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

try:
    from dotenv import load_dotenv
    for cand in [PROJECT_ROOT / ".env", PROJECT_ROOT / "backend" / ".env", Path(".env")]:
        if cand.exists():
            load_dotenv(cand, override=False); break
except ImportError:
    pass

from sqlalchemy.orm import Session
from app.ingestion.seed_loader import get_engine
from app.services.multi_card_optimizer_service import optimize_multi_card, parse_transfer_ratio
from app.services.recommendation_service import get_recommendations
from app.services.explanation_service import generate_explanation
from app.agents.orchestrator_agent import OrchestratorAgent
from app.agents.what_if_agent import run_what_if, parse_what_if
from app.rag.rag_service import query_rag
from app.agents.multi_agent_orchestrator import MultiAgentOrchestrator

PASS = 0; FAIL = 0
issues: list[str] = []

def safe(s):
    return str(s).encode("ascii", errors="replace").decode("ascii")

def run(label, fn):
    global PASS, FAIL
    print(f"\n  >> {safe(label)}")
    try:
        note = fn()
        PASS += 1
        print(f"     [PASS] {safe(note or '')[:120]}")
    except AssertionError as e:
        FAIL += 1
        msg = f"{label}: {e}"
        issues.append(msg)
        print(f"     [FAIL] {safe(str(e))[:200]}")
    except Exception as e:
        FAIL += 1
        msg = f"{label}: {type(e).__name__}: {e}"
        issues.append(msg)
        print(f"     [ERROR] {type(e).__name__}: {safe(str(e))[:200]}")

def section(title):
    t = title.encode("ascii", errors="replace").decode("ascii")
    print(f"\n{'='*60}\n  {t}\n{'='*60}")

# ─────────────────────────────────────────────
# PART 1: MULTI-CARD OPTIMIZER
# ─────────────────────────────────────────────

section("PART 1: MULTI-CARD OPTIMIZER — Real User Scenarios")

def t_transfer_ratio_math():
    """1:1.6 means 1 card pt = 1.6 airline miles → need fewer card pts."""
    m = parse_transfer_ratio("1:1.6")
    assert abs(m - 0.625) < 0.001, f"Expected 0.625 got {m}"
    m2 = parse_transfer_ratio("5:4")
    assert abs(m2 - 1.25) < 0.001, f"Expected 1.25 got {m2}"
    m3 = parse_transfer_ratio("1:1")
    assert m3 == 1.0, f"Expected 1.0 got {m3}"
    m4 = parse_transfer_ratio(None)
    assert m4 == 1.0, f"Expected 1.0 for None got {m4}"
    return "1:1.6=0.625, 5:4=1.25, 1:1=1.0, None=1.0"

def t_cpp_calculation():
    """cents_per_point: stored as dollars/point, frontend multiplies by 100."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="business",
                                   balances={"Amex": 100000}, limit=5)
        assert res, "No results"
        for r in res:
            pts = r["required_source_points"]
            cash = r.get("estimated_cash_price_usd") or 0
            cpp_stored = r["cents_per_point"]
            if pts > 0 and cash > 0:
                expected = cash / pts
                assert abs(cpp_stored - round(expected, 4)) < 0.001, \
                    f"cpp mismatch: stored={cpp_stored} expected={round(expected,4)} cash={cash} pts={pts}"
        return f"{len(res)} results, cpp values verified"

def t_affordability_correct():
    """Item is affordable iff required_source_points <= available_points."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="business",
                                   balances={"Amex": 60000, "Chase": 40000}, limit=20)
        for r in res:
            expected = r["required_source_points"] <= r["available_points"]
            assert r["affordable"] == expected, \
                f"Affordability wrong: required={r['required_source_points']} available={r['available_points']} affordable={r['affordable']}"
        return f"{len(res)} items, all affordability flags correct"

def t_sorting_affordable_first():
    """Affordable items must all come before unaffordable items."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="business",
                                   balances={"Amex": 60000, "Chase": 40000}, limit=30)
        seen_unaffordable = False
        for r in res:
            if not r["affordable"]:
                seen_unaffordable = True
            elif seen_unaffordable:
                assert False, "Affordable item appears after unaffordable item — sort broken"
        return f"{len(res)} items sorted correctly"

def t_three_cards_jfk_lhr():
    """All 3 cards: results should come from Amex, Chase, and Citi."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="business",
                                   balances={"Amex": 80000, "Chase": 50000, "Citi": 30000}, limit=50)
        cards = set(r["card_program"] for r in res)
        assert len(cards) >= 2, f"Expected results from 2+ cards, got {cards}"
        return f"{len(res)} results from cards: {cards}"

def t_high_balance_all_affordable():
    """With 999k points, all results for a cheap cabin should be affordable."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="economy",
                                   balances={"Amex": 999000}, limit=20)
        unaffordable = [r for r in res if not r["affordable"]]
        assert len(unaffordable) == 0, \
            f"With 999k pts, {len(unaffordable)} items still unaffordable: {[r['required_source_points'] for r in unaffordable[:3]]}"
        return f"All {len(res)} economy results affordable with 999k pts"

def t_low_balance_none_affordable():
    """With 1000 points, nothing should be affordable."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="business",
                                   balances={"Amex": 1000}, limit=10)
        affordable = [r for r in res if r["affordable"]]
        assert len(affordable) == 0, f"{len(affordable)} items affordable with only 1000 pts"
        return f"Correct: 0 affordable with 1000 pts, {len(res)} total results"

def t_aeromexico_1_to_1_6_ratio():
    """Aeromexico is 1:1.6 with Amex — verify required_source_points < points_required."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="MEX",
                                   cabin_class="business",
                                   balances={"Amex": 100000}, limit=20)
        aeromex = [r for r in res if "aeromexico" in (r.get("airline_program") or "").lower()]
        if aeromex:
            r = aeromex[0]
            assert r["required_source_points"] < r["points_required"], \
                f"1:1.6 should give fewer source pts: required={r['required_source_points']} airline_pts={r['points_required']}"
            return f"Aeromexico ratio correct: {r['transfer_ratio']}, airline_pts={r['points_required']}, source_pts={r['required_source_points']}"
        return "Aeromexico not available on JFK-MEX (route not in dataset)"

def t_asian_route():
    """User searching JFK → SIN (Singapore) in business."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="SIN",
                                   cabin_class="business",
                                   balances={"Amex": 100000, "Chase": 80000}, limit=10)
        return f"JFK-SIN business: {len(res)} results"

def t_domestic_route():
    """User searching JFK → LAX economy (domestic)."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LAX",
                                   cabin_class="economy",
                                   balances={"Amex": 30000, "Chase": 20000}, limit=10)
        assert len(res) > 0, "Expected results for JFK-LAX economy"
        return f"JFK-LAX economy: {len(res)} results, top: {res[0]['airline_program']}"

def t_no_results_invalid_route():
    """Invalid route must return empty list, not crash."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="ZZZ", destination="QQQ",
                                   cabin_class="business",
                                   balances={"Amex": 50000}, limit=5)
        assert res == [], f"Expected [], got {len(res)} results"
        return "Invalid route returns []"

def t_empty_balances_returns_empty():
    """Empty balances dict must return [] immediately."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="business",
                                   balances={}, limit=10)
        assert res == [], f"Expected [] for empty balances, got {len(res)}"
        return "Empty balances returns []"

def t_citi_only():
    """User with only Citi card."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="business",
                                   balances={"Citi": 100000}, limit=10)
        assert len(res) > 0, "Citi should have transfer partners for JFK-LHR"
        cards = set(r["card_program"] for r in res)
        assert "Citi" in cards, f"Expected Citi in results, got {cards}"
        return f"Citi-only: {len(res)} results"

def t_first_class_expensive():
    """First class should require more points than business."""
    engine = get_engine()
    with Session(engine) as s:
        biz = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="business",
                                   balances={"Amex": 500000}, limit=5)
        first = optimize_multi_card(s, origin="JFK", destination="LHR",
                                    cabin_class="first",
                                    balances={"Amex": 500000}, limit=5)
        if biz and first:
            avg_biz = sum(r["required_source_points"] for r in biz) / len(biz)
            avg_first = sum(r["required_source_points"] for r in first) / len(first)
            assert avg_first >= avg_biz, \
                f"First class avg pts ({avg_first:.0f}) should be >= business ({avg_biz:.0f})"
            return f"First ({avg_first:.0f} avg pts) > Business ({avg_biz:.0f} avg pts)"
        return f"biz={len(biz)} first={len(first)} results"

def t_rank_score_bounded():
    """rank_score must be between 0 and 150 for all results."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="business",
                                   balances={"Amex": 80000, "Chase": 60000}, limit=50)
        bad = [r for r in res if not (0 <= r["rank_score"] <= 150)]
        assert not bad, f"rank_score out of range: {[(r['rank_score']) for r in bad[:3]]}"
        return f"All {len(res)} rank_scores in [0,150]"

def t_no_duplicate_airline_card_pairs():
    """Same airline+card pair must not appear twice in results."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="business",
                                   balances={"Amex": 80000, "Chase": 60000}, limit=100)
        seen = set()
        for r in res:
            key = (r["airline_program"], r["card_program"])
            assert key not in seen, f"Duplicate (airline, card) pair: {key}"
            seen.add(key)
        return f"No duplicates across {len(res)} results"

for fn in [t_transfer_ratio_math, t_cpp_calculation, t_affordability_correct,
           t_sorting_affordable_first, t_three_cards_jfk_lhr, t_high_balance_all_affordable,
           t_low_balance_none_affordable, t_aeromexico_1_to_1_6_ratio, t_asian_route,
           t_domestic_route, t_no_results_invalid_route, t_empty_balances_returns_empty,
           t_citi_only, t_first_class_expensive, t_rank_score_bounded,
           t_no_duplicate_airline_card_pairs]:
    run(fn.__doc__.strip().split("\n")[0], fn)

# ─────────────────────────────────────────────
# PART 2: EXPLANATION SERVICE
# ─────────────────────────────────────────────

section("PART 2: EXPLANATION SERVICE")

def t_explain_has_all_fields():
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="business",
                                   balances={"Amex": 80000, "Chase": 60000}, limit=10)
        exp = generate_explanation(results=res, user_request="best option",
                                   balances={"Amex": 80000}, mode="template")
        d = exp.model_dump() if hasattr(exp, "model_dump") else exp.dict()
        for field in ["best_option_summary", "why_it_was_chosen", "backup_option", "tradeoffs", "transfer_path_summary"]:
            assert d.get(field), f"Missing field: {field}"
        return f"All 5 fields present. Summary: {safe(d['best_option_summary'][:80])}"

def t_explain_empty_graceful():
    exp = generate_explanation(results=[], user_request="test", balances={}, mode="template")
    d = exp.model_dump() if hasattr(exp, "model_dump") else exp.dict()
    assert d.get("best_option_summary"), "Empty results explanation must still return a message"
    return f"Empty results handled: {safe(d['best_option_summary'][:60])}"

def t_explain_unaffordable_mentioned():
    """When nothing is affordable, explanation should mention it."""
    engine = get_engine()
    with Session(engine) as s:
        res = optimize_multi_card(s, origin="JFK", destination="LHR",
                                   cabin_class="business",
                                   balances={"Amex": 1000}, limit=10)
        exp = generate_explanation(results=res, user_request="best", balances={"Amex": 1000}, mode="template")
        d = exp.model_dump() if hasattr(exp, "model_dump") else exp.dict()
        summary = (d.get("best_option_summary") or "").lower()
        assert "current" in summary or "balance" in summary or "afford" in summary or "not" in summary, \
            f"Unaffordable case not mentioned in summary: {safe(summary[:120])}"
        return f"Unaffordable case mentioned correctly"

for fn in [t_explain_has_all_fields, t_explain_empty_graceful, t_explain_unaffordable_mentioned]:
    run(fn.__doc__.strip().split("\n")[0] if fn.__doc__ else fn.__name__, fn)

# ─────────────────────────────────────────────
# PART 3: WHAT-IF AGENT — Full scenario matrix
# ─────────────────────────────────────────────

section("PART 3: WHAT-IF AGENT — All Scenarios")

BASE = dict(origin="JFK", destination="LHR", cabin_class="business",
            balances={"Amex": 60000, "Chase": 40000}, limit=10)

def t_wif_economy():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="show me economy", **BASE)
        items = res["results"]
        assert isinstance(items, list) and items, "No economy results"
        cabins = set(r["cabin_class"] for r in items)
        assert cabins == {"economy"}, f"Expected economy only, got {cabins}"
        return f"{len(items)} economy results"

def t_wif_business():
    engine = get_engine()
    with Session(engine) as s:
        base = {**BASE, "cabin_class": "economy"}
        res = run_what_if(s, message="show me business class", **base)
        items = res["results"]
        assert isinstance(items, list) and items, "No business results"
        cabins = set(r["cabin_class"] for r in items)
        assert cabins == {"business"}, f"Expected business, got {cabins}"
        return f"{len(items)} business results"

def t_wif_first():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="show first class", **BASE)
        items = res["results"]
        assert isinstance(items, list) and items
        cabins = set(r["cabin_class"] for r in items)
        assert cabins == {"first"}, f"Expected first, got {cabins}"
        return f"{len(items)} first class results"

def t_wif_premium_economy():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="show premium economy", **BASE)
        items = res["results"]
        assert isinstance(items, list) and items
        cabins = set(r["cabin_class"] for r in items)
        assert cabins == {"premium_economy"}, f"Expected premium_economy, got {cabins}"
        return f"{len(items)} premium economy results"

def t_wif_chase_only():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="use only Chase", **BASE)
        assert res["detected_scenario"]["use_only_card"] == "Chase"
        items = res["results"]
        assert isinstance(items, list) and items, "No Chase-only results"
        return f"{len(items)} Chase-only results"

def t_wif_amex_only():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="only Amex", **BASE)
        assert res["detected_scenario"]["use_only_card"] == "Amex"
        return f"Amex-only: {len(res['results'])} results"

def t_wif_citi_only():
    engine = get_engine()
    with Session(engine) as s:
        base3 = {**BASE, "balances": {"Amex": 60000, "Chase": 40000, "Citi": 30000}}
        res = run_what_if(s, message="just Citi", **base3)
        assert res["detected_scenario"]["use_only_card"] == "Citi", \
            f"Expected Citi, got {res['detected_scenario']['use_only_card']}"
        return f"Citi-only: {len(res['results'])} results"

def t_wif_compare_amex_chase():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="compare Amex vs Chase", **BASE)
        data = res["results"]
        assert isinstance(data, dict) and "card_a" in data and "card_b" in data
        return f"Comparison: {len(data['card_a'])} Amex, {len(data['card_b'])} Chase"

def t_wif_compare_chase_citi():
    engine = get_engine()
    with Session(engine) as s:
        base3 = {**BASE, "balances": {"Amex": 60000, "Chase": 40000, "Citi": 30000}}
        res = run_what_if(s, message="Chase and Citi", **base3)
        data = res["results"]
        assert isinstance(data, dict), f"Expected comparison dict, got {type(data)}"
        return f"Chase vs Citi comparison: {len(data.get('card_a',[]))} + {len(data.get('card_b',[]))}"

def t_wif_affordable_only():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="affordable only",
                          origin="JFK", destination="LHR", cabin_class="economy",
                          balances={"Amex": 300000}, limit=20)
        items = res["results"]
        if isinstance(items, list):
            unaffordable = [r for r in items if not r.get("affordable")]
            assert not unaffordable, f"{len(unaffordable)} unaffordable in affordable-only result"
        return f"{len(items)} affordable-only results"

def t_wif_best_value():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="show best value options", **BASE)
        items = res["results"]
        assert isinstance(items, list), "Expected list for best value"
        if len(items) > 1:
            cpps = [r.get("cents_per_point", 0) for r in items]
            assert cpps[0] >= cpps[-1], \
                f"Best value not sorted by cpp desc: first={cpps[0]}, last={cpps[-1]}"
        return f"{len(items)} results sorted by best value"

def t_wif_lowest_points():
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="lowest points options", **BASE)
        items = res["results"]
        assert isinstance(items, list)
        if len(items) > 1:
            pts = [r["required_source_points"] for r in items]
            assert pts == sorted(pts), f"Lowest points not sorted asc: {pts[:5]}"
        return f"{len(items)} results sorted by lowest points"

def t_wif_no_balances_fallback():
    """What-if with empty balances should still return results via fallback."""
    engine = get_engine()
    with Session(engine) as s:
        res = run_what_if(s, message="show economy class",
                          origin="JFK", destination="LHR", cabin_class="business",
                          balances={}, limit=10)
        items = res["results"]
        assert isinstance(items, list) and items, \
            "What-if with empty balances returned no results — fallback broken"
        return f"Empty balances fallback: {len(items)} results"

def t_wif_parser_accuracy():
    """Parser must detect all scenario types correctly."""
    cases = [
        ("show me economy class", "economy", None, None),
        ("show business instead", "business", None, None),
        ("show me first class", "first", None, None),
        ("show premium economy", "premium_economy", None, None),
        ("use only Chase", None, "Chase", None),
        ("just amex please", None, "Amex", None),
        ("Citi only", None, "Citi", None),
        ("lowest points option", None, None, "lowest_points"),
        ("best value redemption", None, None, "best_value"),
        ("affordable only please", None, None, None),
    ]
    failures = []
    for msg, expect_cabin, expect_card, expect_obj in cases:
        p = parse_what_if(msg)
        if expect_cabin and p.cabin_override != expect_cabin:
            failures.append(f"'{msg}' cabin: got {p.cabin_override!r} want {expect_cabin!r}")
        if expect_card and p.use_only_card != expect_card:
            failures.append(f"'{msg}' card: got {p.use_only_card!r} want {expect_card!r}")
        if expect_obj and p.objective != expect_obj:
            failures.append(f"'{msg}' objective: got {p.objective!r} want {expect_obj!r}")
        if "affordable only" in msg and not p.affordable_only:
            failures.append(f"'{msg}' affordable_only not detected")
    assert not failures, "Parser failures:\n" + "\n".join(failures)
    return f"All {len(cases)} parser cases correct"

for fn in [t_wif_economy, t_wif_business, t_wif_first, t_wif_premium_economy,
           t_wif_chase_only, t_wif_amex_only, t_wif_citi_only,
           t_wif_compare_amex_chase, t_wif_compare_chase_citi,
           t_wif_affordable_only, t_wif_best_value, t_wif_lowest_points,
           t_wif_no_balances_fallback, t_wif_parser_accuracy]:
    run(fn.__doc__.strip().split("\n")[0] if fn.__doc__ else fn.__name__, fn)

# ─────────────────────────────────────────────
# PART 4: RULE-BASED ORCHESTRATOR
# ─────────────────────────────────────────────

section("PART 4: RULE-BASED ORCHESTRATOR")

def t_orch_optimize_explain():
    engine = get_engine()
    with Session(engine) as s:
        res = OrchestratorAgent().run(s, message="what is the best option?",
                                      balances={"Amex": 80000}, origin="JFK",
                                      destination="LHR", cabin_class="business", limit=5)
        assert res["final_answer"] and res["final_answer"] != "Done.", \
            f"Bad answer: {res['final_answer'][:80]}"
        return f"Intent={res['interpreted_intent']}, answer_len={len(res['final_answer'])}"

def t_orch_points_gap_low_balance():
    engine = get_engine()
    with Session(engine) as s:
        res = OrchestratorAgent().run(s, message="how many more points do I need?",
                                      balances={"Amex": 5000}, origin="JFK",
                                      destination="LHR", cabin_class="business", limit=10)
        ans = res["final_answer"].lower()
        assert "done" not in ans, f"Unhelpful 'Done.' response: {safe(res['final_answer'][:80])}"
        assert any(w in ans for w in ["points", "need", "more", "closest", "gap"]), \
            f"Points gap answer lacks relevant content: {safe(ans[:120])}"
        return f"Gap answer: {safe(res['final_answer'][:80])}"

def t_orch_points_gap_enough_balance():
    engine = get_engine()
    with Session(engine) as s:
        res = OrchestratorAgent().run(s, message="do I have enough points?",
                                      balances={"Amex": 500000}, origin="JFK",
                                      destination="LHR", cabin_class="economy", limit=10)
        assert res["final_answer"] and "Done." not in res["final_answer"]
        return f"High-balance gap answer: {safe(res['final_answer'][:80])}"

def t_orch_transfer_partners():
    engine = get_engine()
    with Session(engine) as s:
        res = OrchestratorAgent().run(s, message="what are the transfer partners?")
        assert res["interpreted_intent"] == "get_transfer_partners"
        return "Transfer partners intent routed correctly"

def t_orch_explain_why():
    engine = get_engine()
    with Session(engine) as s:
        res = OrchestratorAgent().run(s, message="why was this the best option?",
                                      balances={"Amex": 80000}, origin="JFK",
                                      destination="LHR", cabin_class="business", limit=5)
        assert "optimize_multi_card_then_explain" == res["interpreted_intent"]
        assert len(res["final_answer"]) > 100, "Explanation too short"
        return f"Explain intent correct, answer_len={len(res['final_answer'])}"

def t_orch_unknown_returns_helpful():
    engine = get_engine()
    with Session(engine) as s:
        res = OrchestratorAgent().run(s, message="xyz abc 123 random gibberish")
        assert res["final_answer"], "No answer for unknown intent"
        assert res["interpreted_intent"] == "unknown"
        return f"Unknown intent handled: {safe(res['final_answer'][:60])}"

for fn in [t_orch_optimize_explain, t_orch_points_gap_low_balance,
           t_orch_points_gap_enough_balance, t_orch_transfer_partners,
           t_orch_explain_why, t_orch_unknown_returns_helpful]:
    run(fn.__doc__.strip().split("\n")[0] if fn.__doc__ else fn.__name__, fn)

# ─────────────────────────────────────────────
# PART 5: RAG PIPELINE
# ─────────────────────────────────────────────

section("PART 5: RAG PIPELINE")

def t_rag_answer_and_sources():
    res = query_rag("best way to use Amex points for business class to Europe", top_k=3)
    assert res["answer"] and len(res["answer"]) > 50, "Answer too short"
    assert len(res["sources"]) > 0, "No sources returned"
    return f"answer_len={len(res['answer'])}, sources={len(res['sources'])}"

def t_rag_transfer_bonus():
    res = query_rag("how do transfer bonuses work?", top_k=3)
    assert res["answer"] and len(res["answer"]) > 30
    return f"Transfer bonus: {safe(res['answer'][:80])}"

def t_rag_cpp_meaning():
    res = query_rag("what does cents per point mean?", top_k=3)
    assert res["answer"]
    assert any(w in res["answer"].lower() for w in ["cent", "point", "value", "cpp"])
    return f"CPP explanation: {safe(res['answer'][:80])}"

def t_rag_route_knowledge():
    res = query_rag("award flights from JFK to London in business", top_k=3)
    assert res["answer"]
    return f"Route knowledge: {safe(res['answer'][:80])}"

def t_rag_card_comparison():
    res = query_rag("is Amex or Chase better for award travel?", top_k=4)
    assert res["answer"]
    return f"Card comparison: {safe(res['answer'][:80])}"

def t_rag_sources_have_score():
    res = query_rag("sweet spots for business class awards", top_k=3)
    for src in res["sources"]:
        assert "score" in src, "Source missing score"
        assert 0 <= src["score"] <= 1, f"Score out of range: {src['score']}"
    return f"All {len(res['sources'])} sources have valid scores"

for fn in [t_rag_answer_and_sources, t_rag_transfer_bonus, t_rag_cpp_meaning,
           t_rag_route_knowledge, t_rag_card_comparison, t_rag_sources_have_score]:
    run(fn.__doc__.strip().split("\n")[0] if fn.__doc__ else fn.__name__, fn)

# ─────────────────────────────────────────────
# PART 6: MULTI-AGENT ORCHESTRATOR — Full journey
# ─────────────────────────────────────────────

section("PART 6: MULTI-AGENT ORCHESTRATOR — Real User Journeys")

CTX = dict(origin="JFK", destination="LHR", cabin_class="business",
           balances={"Amex": 60000, "Chase": 40000}, limit=10)

def orch(msg, **kw):
    engine = get_engine()
    ctx = {**CTX, **kw}
    with Session(engine) as s:
        res = MultiAgentOrchestrator().run(s, message=msg, **ctx)
    return res

def t_mao_why_best():
    res = orch("Why was this the best option?")
    assert res["final_answer"] and len(res["final_answer"]) > 100
    assert len(res["tools_used"]) > 0
    return f"tools={res['tools_used']}, answer_len={len(res['final_answer'])}"

def t_mao_economy_with_balances():
    res = orch("Show me economy options instead")
    opt = res["intermediate_results"].get("optimization_results", [])
    assert opt, "No results for economy what-if"
    cabins = set(r.get("cabin_class") for r in opt)
    assert cabins == {"economy"}, f"Expected economy only, got {cabins}"
    assert all("required_source_points" in r for r in opt), "Missing required_source_points"
    return f"Economy what-if: {len(opt)} results, cabin={cabins}"

def t_mao_economy_no_balances():
    res = orch("Show me economy instead", balances={})
    opt = res["intermediate_results"].get("optimization_results", [])
    assert opt, "No results for economy with no balances"
    cabins = set(r.get("cabin_class") for r in opt)
    assert cabins == {"economy"}, f"Expected economy, got {cabins}"
    return f"Economy no-balance: {len(opt)} results"

def t_mao_first_class():
    res = orch("Show me first class options")
    opt = res["intermediate_results"].get("optimization_results", [])
    assert opt, "No first class results"
    cabins = set(r.get("cabin_class") for r in opt)
    assert cabins == {"first"}, f"Expected first, got {cabins}"
    return f"First class: {len(opt)} results"

def t_mao_premium_economy():
    res = orch("Try premium economy instead")
    opt = res["intermediate_results"].get("optimization_results", [])
    assert opt, "No premium economy results"
    cabins = set(r.get("cabin_class") for r in opt)
    assert cabins == {"premium_economy"}, f"Expected premium_economy, got {cabins}"
    return f"Premium economy: {len(opt)} results"

def t_mao_chase_only():
    res = orch("What if I only use Chase?")
    opt = res["intermediate_results"].get("optimization_results", [])
    assert opt, "No Chase-only results"
    assert "analyze_what_if" in res["tools_used"]
    return f"Chase-only: {len(opt)} results, tools={res['tools_used']}"

def t_mao_amex_only():
    res = orch("Show me options using just my Amex card")
    opt = res["intermediate_results"].get("optimization_results", [])
    assert opt, "No Amex-only results"
    return f"Amex-only: {len(opt)} results"

def t_mao_compare_cards():
    res = orch("Compare Amex vs Chase for this route")
    assert res["final_answer"] and len(res["final_answer"]) > 50
    assert "analyze_what_if" in res["tools_used"]
    return f"Comparison answer: {safe(res['final_answer'][:80])}"

def t_mao_points_gap_low():
    res = orch("How many more points do I need?", balances={"Amex": 5000})
    assert res["final_answer"]
    assert any(t in res["tools_used"] for t in ["compute_points_gap", "optimize_cards"])
    return f"Gap: {safe(res['final_answer'][:80])}"

def t_mao_can_i_afford():
    res = orch("Can I afford this trip?", balances={"Amex": 999000})
    assert res["final_answer"]
    return f"Afford check: {safe(res['final_answer'][:80])}"

def t_mao_knowledge_only():
    engine = get_engine()
    with Session(engine) as s:
        res = MultiAgentOrchestrator().run(s, message="How do transfer bonuses work with credit card points?")
    assert res["final_answer"]
    assert "query_knowledge" in res["tools_used"]
    return f"Knowledge: {safe(res['final_answer'][:80])}"

def t_mao_results_have_required_fields():
    """Verify optimization_results always contains required frontend fields."""
    res = orch("Show me business class options")
    opt = res["intermediate_results"].get("optimization_results", [])
    REQUIRED = {"required_source_points", "available_points", "affordable",
                "airline_program", "card_program", "cents_per_point", "estimated_cash_price_usd"}
    for r in opt:
        missing = REQUIRED - set(r.keys())
        assert not missing, f"Result missing fields: {missing}"
    return f"{len(opt)} results all have required frontend fields"

def t_mao_what_if_results_not_overwritten():
    """analyze_what_if economy results must not be overwritten by optimize_cards."""
    res = orch("Show economy class please")
    opt = res["intermediate_results"].get("optimization_results", [])
    assert opt, "No results"
    cabins = set(r.get("cabin_class") for r in opt)
    assert "business" not in cabins, \
        f"Economy what-if results were overwritten with business results! Got: {cabins}"
    return f"No overwrite: cabins={cabins}"

for fn in [t_mao_why_best, t_mao_economy_with_balances, t_mao_economy_no_balances,
           t_mao_first_class, t_mao_premium_economy, t_mao_chase_only, t_mao_amex_only,
           t_mao_compare_cards, t_mao_points_gap_low, t_mao_can_i_afford,
           t_mao_knowledge_only, t_mao_results_have_required_fields,
           t_mao_what_if_results_not_overwritten]:
    run(fn.__doc__.strip().split("\n")[0] if fn.__doc__ else fn.__name__, fn)

# ─────────────────────────────────────────────
# SUMMARY
# ─────────────────────────────────────────────

total = PASS + FAIL
print(f"\n{'='*60}")
print(f"  FINAL RESULTS: {PASS}/{total} passed, {FAIL}/{total} failed")
print(f"{'='*60}")
if issues:
    print("\nFAILED TESTS:")
    for i, iss in enumerate(issues, 1):
        print(f"  {i}. {safe(iss[:200])}")
else:
    print("\n  All tests passed.")
sys.exit(FAIL)
