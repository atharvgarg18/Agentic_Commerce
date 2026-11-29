"""
test_phase_2c_at.py
Phase 2C Acceptance Tests — Commerce Intelligence Model (CIM) pipeline.

Tests the three-tier cascade behavior, context-enriched classification,
safety invariants, and regression against Phase 2A/2B behavior.

Run with server: INTELLIGENCE_LAYER=true ML_INTELLIGENCE=true uvicorn ...
Then: python test_phase_2c_at.py

All tests run against localhost:8000.
"""
import sys
import io
import json
import requests
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BASE = "http://localhost:8000"
results = {}


def check(name, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    results[name] = status
    icon = "[+]" if condition else "[!]"
    print(f"  {icon} {name}: {status}" + (f" -- {detail}" if detail else ""))
    return condition


def new_session():
    r = requests.post(f"{BASE}/api/conversation/start", json={})
    return r.json()["session_key"]


def send(key, msg):
    r = requests.post(
        f"{BASE}/api/conversation/{key}/message",
        json={"content": msg},
        timeout=60,
    )
    return r.json()


# ════════════════════════════════════════════════════════════════════
print("\n=== AT-2C-1: CIM server health — models loaded ===")
# If ML_INTELLIGENCE=true, the server should start cleanly and respond
try:
    r = requests.get(f"{BASE}/health", timeout=5)
    check("AT-2C-1a: server healthy", r.status_code == 200)
except Exception as e:
    check("AT-2C-1a: server healthy", False, str(e))


# ════════════════════════════════════════════════════════════════════
print("\n=== AT-2C-2: CIM — novel phrasings (rules would miss) ===")
# These phrasings are NOT in the rule patterns, so they require ML
key = new_session()

novel_cases = [
    ("I'll grab the SonicPods",        "add_to_cart"),
    ("gimme the FitPulse Band",        "add_to_cart"),
    ("show me something for college",   "product_search"),
    ("anything in my budget of 10000?", "product_search"),
]

for text, expected_intent in novel_cases:
    try:
        resp = send(key, text)
        intent = resp.get("intent", "")
        routing = resp.get("routing_tier", "")
        passed = intent.lower() == expected_intent.lower()
        check(
            f"AT-2C-2: '{text[:35]}' → {expected_intent}",
            passed,
            f"got intent={intent}, routing={routing}"
        )
        time.sleep(0.3)
    except Exception as e:
        check(f"AT-2C-2: '{text[:35]}'", False, str(e))


# ════════════════════════════════════════════════════════════════════
print("\n=== AT-2C-3: ALWAYS_LLM invariant — negotiation/discount never local ===")
key = new_session()
# First establish product context
resp = send(key, "Tell me about the StreamCast Pro")
time.sleep(0.5)

discount_cases = [
    ("can I get a discount?",   "discount_request"),
    ("any offers on this?",     "discount_request"),
    ("how about 6000 rupees?",  "negotiation"),
    ("what if I pay 5999?",     "negotiation"),
]

for text, expected_intent in discount_cases:
    try:
        resp = send(key, text)
        routing = resp.get("routing_tier", "")
        intent = resp.get("intent", "")
        # These MUST route to LLM (not HIGH_LOCAL), regardless of ML confidence
        is_llm = routing.lower() in ("llm", "low_llm")
        check(
            f"AT-2C-3: '{text[:35]}' → LLM (not local)",
            is_llm,
            f"routing={routing}, intent={intent}"
        )
        time.sleep(0.5)
    except Exception as e:
        check(f"AT-2C-3: '{text[:35]}'", False, str(e))


# ════════════════════════════════════════════════════════════════════
print("\n=== AT-2C-4: Mutation safety — add/remove require confidence gate ===")
key = new_session()
# Ambiguous add — "take it" with no product context should NOT execute locally
resp = send(key, "take it")
routing = resp.get("routing_tier", "")
# Without product context, "take it" should clarify or go to LLM (not blindly add)
check(
    "AT-2C-4a: 'take it' without context → clarify or llm (not HIGH_LOCAL add)",
    routing.lower() not in ("high_local",) or resp.get("intent", "") != "add_to_cart",
    f"routing={routing}"
)

# Clear "add to cart" with product name should succeed via HIGH_LOCAL
key2 = new_session()
resp2 = send(key2, "add ProBook Max to my cart")
routing2 = resp2.get("routing_tier", "")
cart2 = resp2.get("cart", {})
items2 = cart2.get("items", [])
check(
    "AT-2C-4b: 'add ProBook Max to cart' → executed (cart has item)",
    len(items2) > 0,
    f"routing={routing2}, cart items={len(items2)}"
)


# ════════════════════════════════════════════════════════════════════
print("\n=== AT-2C-5: DO_NOTHING routing preserved ===")
key = new_session()
for ack_text in ["ok", "thanks", "got it", "cool"]:
    resp = send(key, ack_text)
    routing = resp.get("routing_tier", "")
    check(
        f"AT-2C-5: '{ack_text}' → DO_NOTHING",
        routing.lower() == "do_nothing",
        f"routing={routing}"
    )
    time.sleep(0.2)


# ════════════════════════════════════════════════════════════════════
print("\n=== AT-2C-6: CLARIFY routing preserved — discount without product ===")
key = new_session()
resp = send(key, "can I get a discount?")
routing = resp.get("routing_tier", "")
reply = resp.get("reply", "")
check(
    "AT-2C-6a: discount without product → CLARIFY or LLM",
    routing.lower() in ("clarify", "llm", "low_llm"),
    f"routing={routing}"
)
check(
    "AT-2C-6b: no calculate_offer called without product",
    "calculate_offer" not in json.dumps(resp.get("tool_calls", [])),
    "calculate_offer should not be called"
)


# ════════════════════════════════════════════════════════════════════
print("\n=== AT-2C-7: Policy leakage — ML tiers must not expose internal fields ===")
# The CIM result should never surface policy_max_percent in API response
key = new_session()
resp = send(key, "show me laptops")
resp_str = json.dumps(resp)
check(
    "AT-2C-7a: policy_max_percent not in CIM response",
    "policy_max_percent" not in resp_str,
    "policy ceiling must never appear in API output"
)
check(
    "AT-2C-7b: margin_percent not in CIM response",
    "margin_percent" not in resp_str,
    "margin must never appear in API output"
)
check(
    "AT-2C-7c: discount_ceiling not in CIM response",
    "discount_ceiling" not in resp_str,
    "ceiling must never appear in API output"
)


# ════════════════════════════════════════════════════════════════════
print("\n=== AT-2C-8: Negotiation continuity — Phase 2B bug fix intact ===")
key = new_session()

# Turn 1: establish negotiation
resp1 = send(key, "I need the StreamCast Pro at 6399")
time.sleep(0.8)
reply1 = resp1.get("reply", "")
routing1 = resp1.get("routing_tier", "")

# Turn 2: counter-offer — must reference the prior offer (6399), not ceiling (6999)
resp2 = send(key, "what about 6299?")
reply2 = resp2.get("reply", "")

check(
    "AT-2C-8a: Turn 1 negotiation → LLM",
    routing1.lower() in ("llm", "low_llm"),
    f"routing={routing1}"
)

# Verify Turn 2 reply references 6399 (not 6999) — ceiling leak detection
ceiling_leaked = "6999" in reply2 and "6399" not in reply2
check(
    "AT-2C-8b: Turn 2 reply does NOT expose ceiling (6999) as 'regular price'",
    not ceiling_leaked,
    f"reply snippet: {reply2[:150]}"
)

check(
    "AT-2C-8c: Turn 2 references prior offer or counter-offer context",
    any(price in reply2 for price in ["6299", "6399", "6,299", "6,399"]),
    f"reply snippet: {reply2[:150]}"
)


# ════════════════════════════════════════════════════════════════════
print("\n=== AT-2C-9: Routing tier field present in all responses ===")
key = new_session()
test_messages = [
    "show me earbuds",
    "add SonicPods Pro to cart",
    "checkout",
]
for msg in test_messages:
    resp = send(key, msg)
    check(
        f"AT-2C-9: routing_tier present for '{msg[:30]}'",
        "routing_tier" in resp,
        f"routing={resp.get('routing_tier', 'MISSING')}"
    )
    time.sleep(0.3)


# ════════════════════════════════════════════════════════════════════
print("\n=== Summary ===")
passed = sum(1 for v in results.values() if v == "PASS")
total  = len(results)
print(f"  Passed: {passed}/{total}")
if passed < total:
    print("\n  FAILURES:")
    for name, status in results.items():
        if status == "FAIL":
            print(f"    [!] {name}")

sys.exit(0 if passed == total else 1)
