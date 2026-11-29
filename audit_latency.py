"""
Phase 2A Latency Audit — Instrumented Request Profile
Run with: python audit_latency.py
"""
import sys, io, json, time, uuid, threading
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import requests

BASE = "http://localhost:8000"

# ────────────────────────────────────────────────
# 1. Minimal FastAPI overhead: sync vs async
# ────────────────────────────────────────────────

print("\n" + "="*70)
print("EXPERIMENT 1 — FastAPI overhead: sync vs async minimal endpoints")
print("="*70)

# We'll time a known-cheap route as a proxy
# /health is async and trivial
N = 10
def timeit_url(url, label, n=N):
    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        requests.get(url)
        times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    p50 = times[n//2]
    pmin = times[0]
    pmax = times[-1]
    print(f"  {label:<40} p50={p50:6.0f}ms  min={pmin:6.0f}ms  max={pmax:6.0f}ms  (n={n})")
    return p50

p50_health = timeit_url(f"{BASE}/health", "/health (async trivial endpoint)")

# Create a session (sync endpoint - has DB work)
sess = requests.post(f"{BASE}/api/conversation/start").json()
key = sess["session_key"]
p50_cart = timeit_url(f"{BASE}/api/conversation/{key}/cart", "/cart (sync, single DB query)")

print()
print(f"  Pure HTTP+FastAPI floor (async): ~{p50_health:.0f}ms")
print(f"  Sync endpoint with one DB query: ~{p50_cart:.0f}ms")

# ────────────────────────────────────────────────
# 2. Per-step timing inside a message request
# ────────────────────────────────────────────────

print()
print("="*70)
print("EXPERIMENT 2 — Per-step timing via repeated cold-start message calls")
print("="*70)
print("  (Each test creates a fresh session, sends one message, measures total)")
print()

msgs = [
    ("add_to_cart (local)", "Add SonicPods Pro to my cart", True),
    ("product_search (local)", "Show me laptops under 60000", True),
    ("availability (local)", "Is the ProBook Max available?", True),
    ("product_details (llm)", "Tell me about the ProBook Max", False),
]

for label, msg, is_local in msgs:
    samples = []
    for _ in range(3):
        s = requests.post(f"{BASE}/api/conversation/start").json()["session_key"]
        t0 = time.perf_counter()
        r = requests.post(f"{BASE}/api/conversation/{s}/message", json={"content": msg}, timeout=120)
        elapsed = (time.perf_counter() - t0) * 1000
        rj = r.json()
        samples.append({
            "elapsed_ms": elapsed,
            "parse_ms": rj.get("parse_ms", 0),
            "llm_latency_ms": rj.get("llm_latency_ms", 0),
            "routed_locally": rj.get("routed_locally", False),
            "provider": rj.get("provider", "?"),
        })

    avg_elapsed = sum(s["elapsed_ms"] for s in samples) / len(samples)
    avg_parse = sum(s["parse_ms"] for s in samples) / len(samples)
    avg_llm = sum(s["llm_latency_ms"] for s in samples) / len(samples)
    local = samples[0]["routed_locally"]
    provider = samples[0]["provider"]

    overhead_ms = avg_elapsed - avg_llm  # everything except the LLM time
    print(f"  [{label}]")
    print(f"    provider: {provider}  local: {local}")
    print(f"    total HTTP:    {avg_elapsed:7.0f}ms")
    print(f"    parse_ms:      {avg_parse:7.2f}ms")
    print(f"    llm_latency:   {avg_llm:7.0f}ms   (includes tool execution)")
    if local:
        print(f"    non-LLM overhead: {overhead_ms:7.0f}ms  <-- FastAPI+DB without LLM")
    print()

print()
print("CONCLUSION — overhead breakdown for local path:")
print("  Non-LLM overhead = HTTP round-trip + FastAPI thread dispatch + DB work")
print(f"  FastAPI async floor: ~{p50_health:.0f}ms")
print(f"  FastAPI sync+1 DB query: ~{p50_cart:.0f}ms")
