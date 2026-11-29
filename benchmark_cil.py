"""
Commerce Intelligence Layer — Baseline Benchmark Suite
Measures real latency, LLM calls, tool calls, token usage per interaction type.
Run against the live backend at localhost:8000.

Output: benchmark_results_<timestamp>.json
"""
import requests
import time
import json
import sys
import os
from datetime import datetime
from statistics import mean, median, quantiles

BASE = "http://localhost:8000"
OUT_FILE = f"benchmark_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

SCENARIOS = [
    {
        "id": "S01",
        "name": "Product Search — simple keyword",
        "messages": ["I need wireless earbuds under 3000 rupees"],
        "expected_tools": ["search_catalog"],
        "category": "search",
    },
    {
        "id": "S02",
        "name": "Product Search — category + constraint",
        "messages": ["Show me laptops good for programming under 60000"],
        "expected_tools": ["search_catalog"],
        "category": "search",
    },
    {
        "id": "S03",
        "name": "Product Details — specific product",
        "messages": ["Tell me more about the ProBook Max laptop"],
        "expected_tools": ["search_catalog", "get_product"],
        "category": "details",
    },
    {
        "id": "S04",
        "name": "Product Comparison",
        "messages": ["Compare the ProBook Max and ProBook Lite"],
        "expected_tools": ["search_catalog", "compare_products"],
        "category": "comparison",
    },
    {
        "id": "S05",
        "name": "Availability Check — in-stock product",
        "messages": ["Is the SonicPods Pro available?"],
        "expected_tools": ["check_inventory"],
        "category": "availability",
    },
    {
        "id": "S06",
        "name": "Availability Check — OOS product",
        "messages": ["I want the ArcLight LED Desk Lamp"],
        "expected_tools": ["check_inventory", "get_product_alternatives"],
        "category": "availability",
    },
    {
        "id": "S07",
        "name": "Alternative Product",
        "messages": [
            "I'm looking at the ProBook Max",
            "It's a bit expensive, what's a cheaper option?"
        ],
        "expected_tools": ["search_catalog", "get_product_alternatives"],
        "category": "alternatives",
    },
    {
        "id": "S08",
        "name": "Complementary Product / Bundle",
        "messages": [
            "I want to buy the ProBook Max",
            "What accessories would go well with it?"
        ],
        "expected_tools": ["add_to_cart", "get_product_bundle"],
        "category": "cross_sell",
    },
    {
        "id": "S09",
        "name": "Add to Cart — direct",
        "messages": [
            "I want to buy SonicPods Pro",
            "Yes, add it to my cart"
        ],
        "expected_tools": ["search_catalog", "add_to_cart"],
        "category": "cart",
    },
    {
        "id": "S10",
        "name": "Discount Request — simple",
        "messages": [
            "Show me the ProBook Max",
            "Can I get a 10% discount?"
        ],
        "expected_tools": ["search_catalog", "calculate_offer"],
        "category": "discount",
    },
    {
        "id": "S11",
        "name": "Negotiation — customer asks high, agent negotiates",
        "messages": [
            "I want the ProBook Max",
            "Give me 30% off",
            "What about 15%?",
        ],
        "expected_tools": ["search_catalog", "calculate_offer", "apply_discount_to_cart"],
        "category": "negotiation",
    },
    {
        "id": "S12",
        "name": "Checkout Flow",
        "messages": [
            "Add SonicPods Pro to my cart",
            "I want to pay now"
        ],
        "expected_tools": ["search_catalog", "add_to_cart", "create_checkout_order"],
        "category": "checkout",
    },
]


def create_session():
    r = requests.post(f"{BASE}/api/conversation/start", json={"customer_name": "BenchmarkUser"}, timeout=10)
    r.raise_for_status()
    return r.json()["session_key"]


def send_message(session_key: str, message: str) -> dict:
    t0 = time.perf_counter()
    r = requests.post(
        f"{BASE}/api/conversation/{session_key}/message",
        json={"content": message},
        timeout=90
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000
    r.raise_for_status()
    data = r.json()
    return {
        "reply": data.get("reply", ""),
        "tool_calls": data.get("tool_calls", []),
        "provider": data.get("provider", "unknown"),
        "checkout_order": data.get("checkout_order"),
        "latency_ms": round(elapsed_ms, 1),
    }


def estimate_tokens(text: str) -> int:
    """Rough estimate: 1 token ≈ 4 chars (English/code average)."""
    return max(1, len(text) // 4)


def run_scenario(scenario: dict) -> dict:
    session_key = create_session()
    turns = []
    total_tool_calls = 0
    all_tools_called = []
    total_latency_ms = 0.0
    error = None

    for i, message in enumerate(scenario["messages"]):
        try:
            result = send_message(session_key, message)
        except Exception as e:
            error = str(e)
            break

        tool_count = len(result["tool_calls"])
        total_tool_calls += tool_count
        all_tools_called.extend([tc["tool_name"] for tc in result["tool_calls"]])
        total_latency_ms += result["latency_ms"]

        # Estimate token usage
        input_chars = len(message)  # user message
        output_chars = len(result["reply"])
        tool_result_chars = sum(len(json.dumps(tc.get("result", {}))) for tc in result["tool_calls"])

        turn_data = {
            "turn": i + 1,
            "user_message": message,
            "latency_ms": result["latency_ms"],
            "tool_calls": [tc["tool_name"] for tc in result["tool_calls"]],
            "tool_count": tool_count,
            "reply_length_chars": output_chars,
            "provider": result["provider"],
            "estimated_input_tokens": estimate_tokens(message),
            "estimated_output_tokens": estimate_tokens(result["reply"]),
            "estimated_tool_result_tokens": estimate_tokens(tool_result_chars * "x"),
        }
        turns.append(turn_data)

    return {
        "scenario_id": scenario["id"],
        "scenario_name": scenario["name"],
        "category": scenario["category"],
        "turns": len(turns),
        "total_latency_ms": round(total_latency_ms, 1),
        "avg_latency_ms_per_turn": round(total_latency_ms / max(len(turns), 1), 1),
        "total_tool_calls": total_tool_calls,
        "tools_called": all_tools_called,
        "avg_tool_calls_per_turn": round(total_tool_calls / max(len(turns), 1), 2),
        "provider": turns[-1]["provider"] if turns else "unknown",
        "error": error,
        "turn_details": turns,
    }


def main():
    print(f"Commerce Intelligence Layer — Baseline Benchmark")
    print(f"Backend: {BASE}")
    print(f"Scenarios: {len(SCENARIOS)}")
    print(f"{'='*60}")

    # Quick health check
    try:
        r = requests.get(f"{BASE}/health", timeout=5)
        print(f"Backend health: {r.json()}")
    except Exception as e:
        print(f"Backend not available: {e}")
        sys.exit(1)

    results = []
    for scenario in SCENARIOS:
        sys.stdout.buffer.write(f"\n[{scenario['id']}] {scenario['name']}...\n".encode("utf-8"))
        sys.stdout.flush()

        result = run_scenario(scenario)
        results.append(result)

        status = "ERROR" if result["error"] else "OK"
        msg = (
            f"  {status} | {result['total_latency_ms']:.0f}ms total | "
            f"{result['total_tool_calls']} tools | "
            f"provider={result['provider']}\n"
        )
        sys.stdout.buffer.write(msg.encode("utf-8"))
        sys.stdout.flush()

    # Aggregate stats
    successful = [r for r in results if not r["error"]]
    all_latencies = [r["total_latency_ms"] for r in successful]
    all_tools_per_turn = [r["avg_tool_calls_per_turn"] for r in successful]

    # Build summary
    tool_frequency = {}
    for r in results:
        for tool in r["tools_called"]:
            tool_frequency[tool] = tool_frequency.get(tool, 0) + 1

    sorted_tools = sorted(tool_frequency.items(), key=lambda x: -x[1])

    summary = {
        "benchmark_timestamp": datetime.now().isoformat(),
        "backend_url": BASE,
        "total_scenarios": len(SCENARIOS),
        "successful_scenarios": len(successful),
        "failed_scenarios": len(results) - len(successful),
        "latency_stats_ms": {
            "min": round(min(all_latencies), 1) if all_latencies else 0,
            "max": round(max(all_latencies), 1) if all_latencies else 0,
            "mean": round(mean(all_latencies), 1) if all_latencies else 0,
            "median": round(median(all_latencies), 1) if all_latencies else 0,
            "p95": round(quantiles(all_latencies, n=20)[18], 1) if len(all_latencies) >= 20 else (max(all_latencies) if all_latencies else 0),
        },
        "avg_tool_calls_per_turn": round(mean(all_tools_per_turn), 2) if all_tools_per_turn else 0,
        "tool_call_frequency": dict(sorted_tools),
        "providers_seen": list(set(r["provider"] for r in results if r.get("provider"))),
    }

    output = {
        "summary": summary,
        "scenario_results": results,
    }

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"\n{'='*60}")
    print(f"BENCHMARK COMPLETE")
    print(f"{'='*60}")
    print(f"Scenarios: {summary['successful_scenarios']}/{summary['total_scenarios']} passed")
    print(f"Latency (total per scenario):")
    print(f"  Min:    {summary['latency_stats_ms']['min']:.0f}ms")
    print(f"  Median: {summary['latency_stats_ms']['median']:.0f}ms")
    print(f"  Mean:   {summary['latency_stats_ms']['mean']:.0f}ms")
    print(f"  Max:    {summary['latency_stats_ms']['max']:.0f}ms")
    print(f"Avg tool calls/turn: {summary['avg_tool_calls_per_turn']}")
    print(f"Tool frequency: {dict(sorted_tools[:5])}")
    print(f"\nFull results: {OUT_FILE}")

if __name__ == "__main__":
    main()
