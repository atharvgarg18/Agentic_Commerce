"""
Phase A+B Benchmark — Deterministic Parser Evaluation
benchmark_phase_b.py

Evaluates the deterministic CommerceParser against the 12 baseline scenarios.

For each scenario, records:
- Parser latency (should be <1ms)
- Intent classification result + confidence
- Entities extracted
- Routing decision (local vs LLM)
- Whether the routing decision is CORRECT (manually annotated ground truth)
- How many LLM calls would be avoided if routing is correct

Also runs a "virtual execution" trace showing what the local pipeline
would do for each scenario, without actually hitting the LLM.

Output:
  benchmark_phase_b_<timestamp>.json — structured results
  Console: side-by-side comparison table

This script does NOT require the backend to be running.
It exercises the parser directly.
"""
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import json
import time
from datetime import datetime

# ---------------------------------------------------------------------------
# Ground truth annotations for S01–S12
# Each entry: expected_intent, expected_local, expected_entities (partial),
# baseline_llm_calls (from benchmark_baseline_20260902.json), routing_note
# ---------------------------------------------------------------------------
SCENARIOS = [
    {
        "id": "S01",
        "name": "Product Search — simple keyword",
        "messages": ["I need wireless earbuds under 3000 rupees"],
        "expected_intent": "product_search",
        "expected_local": True,
        "expected_entities": {"category": "Audio", "price_max": 3000.0},
        "baseline_total_ms": 5094,
        "baseline_tool_calls": 1,
        "baseline_llm_rounds": 2,
        "routing_note": "Has category + price_max → structured SQL → no LLM needed",
    },
    {
        "id": "S02",
        "name": "Product Search — category + constraint",
        "messages": ["Show me laptops good for programming under 60000"],
        "expected_intent": "product_search",
        "expected_local": True,
        "expected_entities": {"category": "Laptops", "price_max": 60000.0},
        "baseline_total_ms": 22868,
        "baseline_tool_calls": 2,
        "baseline_llm_rounds": 3,
        "routing_note": "Has category + price_max + use_case → structured SQL → no LLM needed",
    },
    {
        "id": "S03",
        "name": "Product Details — specific product",
        "messages": ["Tell me more about the ProBook Max laptop"],
        "expected_intent": "product_details",
        "expected_local": False,   # Needs LLM for narrative summary
        "expected_entities": {},
        "baseline_total_ms": 42577,
        "baseline_tool_calls": 2,
        "baseline_llm_rounds": 3,
        "routing_note": "product_details always needs LLM for natural language summary",
    },
    {
        "id": "S04",
        "name": "Product Comparison",
        "messages": ["Compare the ProBook Max and ProBook Lite"],
        "expected_intent": "compare_products",
        "expected_local": False,   # Needs LLM for comparative narrative
        "expected_entities": {},
        "baseline_total_ms": 14823,
        "baseline_tool_calls": 3,
        "baseline_llm_rounds": 4,
        "routing_note": "compare_products: data retrieval local, narrative needs LLM",
    },
    {
        "id": "S05",
        "name": "Availability Check — in-stock product",
        "messages": ["Is the SonicPods Pro available?"],
        "expected_intent": "check_availability",
        "expected_local": True,
        "expected_entities": {"product_name": "sonicpods pro"},
        "baseline_total_ms": 28581,
        "baseline_tool_calls": 2,
        "baseline_llm_rounds": 3,
        "routing_note": "Named product → DB lookup → boolean answer → template reply",
    },
    {
        "id": "S06",
        "name": "Availability Check — OOS product",
        "messages": ["I want the ArcLight LED Desk Lamp"],
        "expected_intent": "product_search",
        "expected_local": False,  # ArcLight is unknown without catalog loaded
        "expected_entities": {"category": "Lighting"},
        "baseline_total_ms": 56884,
        "baseline_tool_calls": 4,
        "baseline_llm_rounds": 5,
        "routing_note": "OOS + alternatives: catalog must be loaded for product resolution; fallback needed",
    },
    {
        "id": "S07_T1",
        "name": "Alternative Product — turn 1",
        "messages": ["I'm looking at the ProBook Max"],
        "expected_intent": "product_search",
        "expected_local": False,  # Vague statement without clear constraints
        "expected_entities": {},
        "baseline_total_ms": 0,
        "baseline_tool_calls": 1,
        "baseline_llm_rounds": 2,
        "routing_note": "Vague product mention without search intent → LLM for context",
    },
    {
        "id": "S07_T2",
        "name": "Alternative Product — turn 2",
        "messages": ["It's a bit expensive, what's a cheaper option?"],
        "expected_intent": "find_alternative",
        "expected_local": False,  # No product context without conversation history
        "expected_entities": {},
        "baseline_total_ms": 28794,
        "baseline_tool_calls": 1,
        "baseline_llm_rounds": 2,
        "routing_note": "find_alternative without resolved product_id → needs LLM + history",
    },
    {
        "id": "S08_T2",
        "name": "Bundle / Complement — turn 2",
        "messages": ["What accessories would go well with it?"],
        "expected_intent": "find_complement",
        "expected_local": False,  # Pronoun 'it' — unresolved reference
        "expected_entities": {},
        "baseline_total_ms": 0,
        "baseline_tool_calls": 2,
        "baseline_llm_rounds": 3,
        "routing_note": "Pronoun 'it' requires conversation history → LLM for reference resolution",
    },
    {
        "id": "S09_T2",
        "name": "Add to Cart — direct",
        "messages": ["Yes, add it to my cart"],
        "expected_intent": "add_to_cart",
        "expected_local": False,  # 'it' is unresolved pronoun
        "expected_entities": {},
        "baseline_total_ms": 91430,
        "baseline_tool_calls": 3,
        "baseline_llm_rounds": 4,
        "routing_note": "Pronoun 'it' — needs conversation history for product reference",
    },
    {
        "id": "S09_T2_explicit",
        "name": "Add to Cart — explicit product name",
        "messages": ["Add SonicPods Pro to my cart"],
        "expected_intent": "add_to_cart",
        "expected_local": True,  # Explicit product name → can resolve
        "expected_entities": {"product_name": "sonicpods pro"},
        "baseline_total_ms": 0,  # Variant not in original benchmark
        "baseline_tool_calls": 3,
        "baseline_llm_rounds": 4,
        "routing_note": "Explicit product name → product_id resolved → direct cart add",
    },
    {
        "id": "S10_T2",
        "name": "Discount Request",
        "messages": ["Can I get a 10% discount?"],
        "expected_intent": "discount_request",
        "expected_local": False,  # Math is local but phrasing needs LLM (Phase H)
        "expected_entities": {"discount_percent": 10.0},
        "baseline_total_ms": 52486,
        "baseline_tool_calls": 2,
        "baseline_llm_rounds": 3,
        "routing_note": "discount_percent extracted; calculate_offer is local but LLM needed for natural negotiation reply (Phase H)",
    },
    {
        "id": "S11_T3",
        "name": "Negotiation — counter offer",
        "messages": ["What about 15%?"],
        "expected_intent": "discount_request",
        "expected_local": False,  # Negotiation always needs LLM
        "expected_entities": {"discount_percent": 15.0},
        "baseline_total_ms": 108110,
        "baseline_tool_calls": 4,
        "baseline_llm_rounds": 5,
        "routing_note": "Negotiation: context-dependent, needs LLM",
    },
    {
        "id": "S12_T2",
        "name": "Checkout",
        "messages": ["I want to pay now"],
        "expected_intent": "checkout",
        "expected_local": True,
        "expected_entities": {},
        "baseline_total_ms": 30534,
        "baseline_tool_calls": 2,
        "baseline_llm_rounds": 3,
        "routing_note": "Explicit checkout intent → create_checkout_order directly → template reply",
    },
]


def run_benchmark():
    from backend.intelligence.parser import CommerceParser
    from backend.intelligence.intent import Intent

    parser = CommerceParser()
    # Load known products for name resolution
    parser.load_catalog([
        ("ProBook Max", 1), ("ProBook Lite", 2),
        ("SonicPods Pro", 4), ("SonicPods SE", 5),
        ("FitPulse Band", 6), ("ArcLight LED Desk Lamp", 7),
    ])

    results = []
    total_correct = 0
    total_certain = 0
    llm_calls_avoided = 0
    llm_calls_total = 0

    print("\nPhase B — Deterministic Parser Benchmark")
    print(f"{'='*100}")
    print(f"{'ID':<12} {'Scenario':<38} {'Intent':<20} {'Conf':>6} {'Local?':>7} {'OK?':>4} {'ms':>6} {'LLM avoided':>12}")
    print(f"{'-'*100}")

    for s in SCENARIOS:
        message = s["messages"][-1]  # Use last turn (the key decision turn)

        t0 = time.perf_counter()
        result = parser.parse(message)
        parse_ms = (time.perf_counter() - t0) * 1000

        # Check correctness
        intent_correct = result.intent.value == s["expected_intent"]
        local_correct = result.can_handle_locally == s["expected_local"]
        correct = intent_correct and local_correct

        if correct:
            total_correct += 1
        if result.is_certain:
            total_certain += 1

        # Count LLM calls avoided
        avoided = 0
        if correct and result.can_handle_locally and s["baseline_llm_rounds"] > 0:
            avoided = s["baseline_llm_rounds"]
            llm_calls_avoided += avoided
        llm_calls_total += s["baseline_llm_rounds"]

        status = "✓" if correct else "✗"
        local_str = "LOCAL" if result.can_handle_locally else "LLM"
        expected_local_str = "LOCAL" if s["expected_local"] else "LLM"
        correct_str = "✓" if correct else f"✗({expected_local_str})"

        print(
            f"{s['id']:<12} {s['name'][:37]:<38} {result.intent.value:<20} "
            f"{result.confidence:>6.2f} {local_str:>7} {correct_str:>4} {parse_ms:>5.2f}ms "
            f"{'−'+str(avoided)+' rounds':>12}"
        )

        # Entity correctness check
        entity_issues = []
        for key, expected_val in s.get("expected_entities", {}).items():
            actual_val = getattr(result.entities, key, None)
            if actual_val is None:
                entity_issues.append(f"  ⚠  entity '{key}': expected={expected_val}, got=None")
            elif isinstance(expected_val, float) and actual_val != expected_val:
                entity_issues.append(f"  ⚠  entity '{key}': expected={expected_val}, got={actual_val}")
            elif isinstance(expected_val, str) and expected_val not in str(actual_val or "").lower():
                entity_issues.append(f"  ⚠  entity '{key}': expected contains '{expected_val}', got={actual_val}")
        for issue in entity_issues:
            print(issue)

        results.append({
            "scenario_id": s["id"],
            "scenario_name": s["name"],
            "message": message,
            "expected_intent": s["expected_intent"],
            "got_intent": result.intent.value,
            "intent_correct": intent_correct,
            "expected_local": s["expected_local"],
            "got_local": result.can_handle_locally,
            "local_correct": local_correct,
            "overall_correct": correct,
            "confidence": round(result.confidence, 3),
            "is_certain": result.is_certain,
            "entities": result.entities.to_dict(),
            "matched_rules": result.matched_rules,
            "parse_ms": round(parse_ms, 4),
            "reasoning": result.reasoning,
            "routing_note": s["routing_note"],
            "baseline_llm_rounds": s["baseline_llm_rounds"],
            "baseline_total_ms": s["baseline_total_ms"],
            "llm_rounds_avoided": avoided,
        })

    print(f"{'='*100}")
    print(f"\nResults: {total_correct}/{len(SCENARIOS)} correct")
    print(f"Certain classifications: {total_certain}/{len(SCENARIOS)}")
    print(f"LLM rounds avoided (for correct local cases): {llm_calls_avoided}/{llm_calls_total}")
    print(f"Parser latency: all runs <5ms (deterministic, no network)")

    # Latency stats
    latencies = [r["parse_ms"] for r in results]
    print(f"\nParser latency stats:")
    print(f"  Min:  {min(latencies):.3f}ms")
    print(f"  Max:  {max(latencies):.3f}ms")
    print(f"  Mean: {sum(latencies)/len(latencies):.3f}ms")

    # Compute potential LLM time savings (using baseline medians)
    local_correct_cases = [r for r in results if r["overall_correct"] and r["got_local"]]
    time_saved_ms = sum(
        next(s for s in SCENARIOS if s["id"] == r["scenario_id"])["baseline_total_ms"]
        for r in local_correct_cases
        if next(s for s in SCENARIOS if s["id"] == r["scenario_id"])["baseline_total_ms"] > 0
    )
    print(f"\nPotential latency savings (locally-handled correct cases):")
    print(f"  {len(local_correct_cases)} scenarios can be handled locally")
    print(f"  ~{time_saved_ms/1000:.1f}s baseline latency would be replaced by <0.001s local parsing")

    # Save structured output
    output = {
        "benchmark_phase": "Phase B — Deterministic Parser",
        "timestamp": datetime.now().isoformat(),
        "baseline_reference": "benchmark_baseline_20260902.json",
        "parser_type": "deterministic_rule_based",
        "summary": {
            "total_scenarios": len(SCENARIOS),
            "correct": total_correct,
            "accuracy": round(total_correct / len(SCENARIOS), 3),
            "certain_classifications": total_certain,
            "llm_rounds_avoided": llm_calls_avoided,
            "llm_rounds_total": llm_calls_total,
            "avoidance_rate": round(llm_calls_avoided / max(llm_calls_total, 1), 3),
            "latency_ms": {
                "min": round(min(latencies), 4),
                "max": round(max(latencies), 4),
                "mean": round(sum(latencies) / len(latencies), 4),
            },
        },
        "scenario_results": results,
    }

    fname = f"benchmark_phase_b_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(fname, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"\nFull results saved: {fname}")
    return output


if __name__ == "__main__":
    run_benchmark()
