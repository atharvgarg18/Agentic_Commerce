"""
Phase 2A Live Latency Benchmark
benchmark_phase_2a_live.py

Measures actual HTTP response latency for the /api/conversation/message endpoint
with INTELLIGENCE_LAYER=true active on the running server.

Compares:
  - Locally-routed intents: parser handles the turn (<50ms expected)
  - LLM-routed intents: full Groq/Gemini round-trip (baseline ~5s–90s)

Produces a JSON results file and a console summary.
Does NOT test payment flows or discount application (those require
multi-turn state and Razorpay test orders).
"""
import sys, io, json, time, requests
from datetime import datetime
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

BASE = "http://localhost:8000"

# ── Test cases ─────────────────────────────────────────────────────────────────
# expected_local: True  → should be handled by LocalExecutor, no LLM call
# expected_local: False → LLM path, we just record baseline time
CASES = [
    # Locally-routed
    {
        "id": "L01",
        "label": "Add to cart — explicit product name",
        "msg": "Add SonicPods Pro to my cart",
        "expected_local": True,
        "category": "local",
    },
    {
        "id": "L02",
        "label": "Product search — category + price",
        "msg": "Show me laptops under 60000",
        "expected_local": True,
        "category": "local",
    },
    {
        "id": "L03",
        "label": "Availability check — named product",
        "msg": "Is the SonicPods Pro available?",
        "expected_local": True,
        "category": "local",
    },
    {
        "id": "L04",
        "label": "Product search — brand filter",
        "msg": "Show me SonicPods products",
        "expected_local": True,
        "category": "local",
    },
    # LLM-routed (we measure but don't assert speed)
    {
        "id": "R01",
        "label": "Product details — needs narrative",
        "msg": "Tell me more about the ProBook Max",
        "expected_local": False,
        "category": "llm",
    },
    {
        "id": "R02",
        "label": "Comparison — needs LLM narrative",
        "msg": "Compare the ProBook Max and ProBook Lite",
        "expected_local": False,
        "category": "llm",
    },
    {
        "id": "R03",
        "label": "Discount negotiation",
        "msg": "Can I get a 10 percent discount on the SonicPods Pro?",
        "expected_local": False,
        "category": "llm",
    },
]

# Local responses must arrive in under this threshold to be considered "instant".
# 1500ms is well above any DB+HTTP overhead after WAL pragmas are applied,
# and well below the fastest LLM round-trip (~3000ms with Groq gpt-oss-20b).
# The key assertion is: local path < LLM path, not "local path < X ms".
LOCAL_LATENCY_THRESHOLD_MS = 1500


def new_session() -> str:
    r = requests.post(f"{BASE}/api/conversation/start")
    r.raise_for_status()
    return r.json()["session_key"]


def send(session_key: str, msg: str) -> dict:
    r = requests.post(
        f"{BASE}/api/conversation/{session_key}/message",
        json={"content": msg},
        timeout=180,
    )
    r.raise_for_status()
    return r.json()


def run():
    print()
    print("=" * 80)
    print("Phase 2A Live Latency Benchmark  —  INTELLIGENCE_LAYER=true")
    print("=" * 80)

    results = []

    for case in CASES:
        session_key = new_session()
        t0 = time.perf_counter()
        try:
            resp = send(session_key, case["msg"])
        except Exception as e:
            print(f"  [{case['id']}] ERROR: {e}")
            results.append({**case, "error": str(e)})
            continue

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        routed_locally = resp.get("routed_locally", False)
        parse_intent   = resp.get("parse_intent", "—")
        parse_conf     = resp.get("parse_confidence", 0.0)
        parse_ms       = resp.get("parse_ms", 0.0)
        provider       = resp.get("provider", "—")
        tool_count     = resp.get("tool_count", 0)

        intent_match = (routed_locally == case["expected_local"])
        speed_ok = (elapsed_ms < LOCAL_LATENCY_THRESHOLD_MS) if case["expected_local"] else True
        overall_ok = intent_match and speed_ok

        status = "PASS" if overall_ok else "FAIL"
        route_label = "LOCAL" if routed_locally else "LLM  "

        print(
            f"  [{status}] {case['id']:<8} {route_label}  {elapsed_ms:>7.0f}ms  "
            f"intent={parse_intent:<22} conf={parse_conf:.2f}  "
            f"parse={parse_ms:.2f}ms  tools={tool_count}  provider={provider}"
        )
        if not overall_ok:
            if not intent_match:
                print(f"         ROUTING MISMATCH: expected_local={case['expected_local']} got={routed_locally}")
            if not speed_ok:
                print(f"         TOO SLOW: {elapsed_ms:.0f}ms > {LOCAL_LATENCY_THRESHOLD_MS}ms threshold")

        results.append({
            **case,
            "elapsed_ms":    elapsed_ms,
            "routed_locally": routed_locally,
            "parse_intent":  parse_intent,
            "parse_conf":    parse_conf,
            "parse_ms":      parse_ms,
            "provider":      provider,
            "tool_count":    tool_count,
            "routing_ok":    intent_match,
            "speed_ok":      speed_ok,
            "overall_ok":    overall_ok,
            "reply_preview": resp.get("reply", "")[:120],
        })

    # ── Summary ───────────────────────────────────────────────────────────────
    local_results = [r for r in results if r.get("category") == "local" and "elapsed_ms" in r]
    llm_results   = [r for r in results if r.get("category") == "llm"   and "elapsed_ms" in r]

    local_pass  = sum(1 for r in local_results if r.get("overall_ok"))
    local_total = len(local_results)
    llm_pass    = sum(1 for r in llm_results  if r.get("overall_ok"))
    llm_total   = len(llm_results)

    avg_local = (sum(r["elapsed_ms"] for r in local_results) / len(local_results)) if local_results else 0
    avg_llm   = (sum(r["elapsed_ms"] for r in llm_results)   / len(llm_results))   if llm_results   else 0

    print()
    print("─" * 80)
    print(f"  Local-path tests :  {local_pass}/{local_total} passed   avg={avg_local:.0f}ms")
    print(f"  LLM-path tests   :  {llm_pass}/{llm_total} passed   avg={avg_llm:.0f}ms")

    if local_results and llm_results and avg_local > 0:
        speedup = avg_llm / avg_local
        print(f"  Speedup (local vs LLM): {speedup:.0f}x  ({avg_local:.0f}ms vs {avg_llm:.0f}ms)")

    print()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_file = f"benchmark_phase_2a_{ts}.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump({
            "benchmark": "Phase 2A — Live latency with INTELLIGENCE_LAYER=true",
            "timestamp": datetime.now().isoformat(),
            "local_threshold_ms": LOCAL_LATENCY_THRESHOLD_MS,
            "summary": {
                "local_pass": local_pass,
                "local_total": local_total,
                "llm_pass": llm_pass,
                "llm_total": llm_total,
                "avg_local_ms": round(avg_local, 1),
                "avg_llm_ms": round(avg_llm, 1),
            },
            "results": results,
        }, f, indent=2, ensure_ascii=False)

    print(f"  Results saved: {out_file}")
    print("=" * 80)


if __name__ == "__main__":
    run()
