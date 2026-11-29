"""
Phase 2A Parser Audit + Token Count Measurement
Run with: python audit_parser_tokens.py
"""
import sys, io, json, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# ── Token counting ─────────────────────────────────────────────────────────────
def approx_tokens(text: str) -> int:
    """Rough GPT tokenizer approximation: ~4 chars per token."""
    return max(1, len(text) // 4)

from backend.agent.commerce_prompts import build_commerce_system_prompt
from backend.agent.commerce_tools import COMMERCE_TOOL_DECLARATIONS
from backend.intelligence import get_parser
from backend.db.database import SessionLocal
from backend.db.models import Product
import google.generativeai as genai

system_prompt = build_commerce_system_prompt()
sp_tokens = approx_tokens(system_prompt)

# Serialize tool declarations to JSON for token count
# GROQ tools is a separate format
from groq import Groq as _Groq
from backend.config import settings

# Build GROQ_TOOLS to measure size
import importlib, types
commerce_agent = importlib.import_module("backend.agent.commerce_agent")
groq_tools = getattr(commerce_agent, "GROQ_TOOLS", [])
tools_json = json.dumps(groq_tools, default=str)
tools_tokens = approx_tokens(tools_json)

print("\n" + "="*70)
print("TOKEN BUDGET ANALYSIS")
print("="*70)
print(f"\n  System prompt:        {len(system_prompt):>6} chars  ~{sp_tokens:>5} tokens")
print(f"  Tool manifest (JSON): {len(tools_json):>6} chars  ~{tools_tokens:>5} tokens")
print(f"  Subtotal (per turn):  {'':>6}        ~{sp_tokens + tools_tokens:>5} tokens  <-- sent every turn")

# A typical 3-turn conversation history
sample_history = [
    {"role": "user", "content": "Show me laptops under 60000"},
    {"role": "assistant", "content": "Here are some great laptops under ₹60,000! I found 3 matches: ProBook Lite (₹52,999), ThinkStation Go (₹49,999), and VibeBook Air (₹54,999). Which would you like more details on?"},
    {"role": "user", "content": "Tell me about the ProBook Lite"},
    {"role": "assistant", "content": "The ProBook Lite is a solid mid-range laptop at ₹52,999 with 8GB RAM, 512GB SSD, and a 14-inch FHD display. It runs on an Intel Core i5 processor and has a battery life of around 8 hours. Would you like to add it to your cart?"},
    {"role": "user", "content": "Can I get a 15% discount?"},
]
history_json = json.dumps(sample_history)
history_tokens = approx_tokens(history_json)
print(f"  Typical 5-msg history:{len(history_json):>6} chars  ~{history_tokens:>5} tokens")
print(f"  Tool result (1 call): {'~800':>6} chars  ~{200:>5} tokens  (search_catalog result)")
print(f"  Full turn total:      {'':>6}        ~{sp_tokens + tools_tokens + history_tokens + 200:>5} tokens  (conservative estimate)")
print()
print(f"  NOTE: Groq max_tokens=512 for RESPONSE only.")
print(f"  NOTE: Full context can exceed 6k tokens on a 5-turn negotiation session.")

# ── Parser failure analysis ────────────────────────────────────────────────────
print("\n" + "="*70)
print("PARSER FAILURE ANALYSIS — 3 known benchmark failures")
print("="*70)

db = SessionLocal()
rows = db.query(Product.name, Product.id).all()
db.close()

p = get_parser()
p.load_catalog([(n, i) for n, i in rows])

failures = [
    # (scenario_id, message, expected_intent, note)
    ("S06", "I want the ArcLight LED Lamp", "product_search",
     "Lamp catalog page: OOS product. Expected search, got uncertain."),
    ("S07_T1", "I'm looking at the ProBook Max", "product_search",
     "Browsing intent. 'looking at' not in search patterns."),
    ("S11_T3", "What about 15%?", "negotiation",
     "Pronoun-only negotiation counter-offer. Needs prior context."),
]

for sid, msg, expected, note in failures:
    r = p.parse(msg)
    classifier = p._classifier
    top = classifier.top_intents(msg, n=5)
    extractor = p._extractor
    entities = extractor.extract(msg)

    print(f"\n  [{sid}] '{msg}'")
    print(f"    Expected intent:   {expected}")
    print(f"    Got intent:        {r.intent.value}  (conf={r.confidence:.2f}  certain={r.is_certain})")
    print(f"    Matched rules:     {r.matched_rules}")
    print(f"    Entities:          {entities.to_dict()}")
    print(f"    Top-5 intents:")
    for intent, score in top:
        bar = "#" * int(score * 20)
        print(f"      {intent.value:<25} {score:.2f} {bar}")
    print(f"    Root cause: {note}")
    print()
    print(f"    Fix analysis:")
    if sid == "S06":
        print(f"      - 'I want the X' matches PRODUCT_SEARCH 'i_need_a' rule?")
        m = p._classifier._classifier if hasattr(p._classifier, '_classifier') else p._classifier
        i_need_score = 0
        import re
        for pat, conf, label in [(re.compile(r"\\bi\\s+(?:need|want)\\s+(?:a|an|some)\\b", re.I), 0.80, "i_need_a")]:
            if pat.search(msg.lower()):
                i_need_score = conf
        print(f"        'i want the' does NOT match 'i need/want a/an/some' (requires article 'a/an/some')")
        print(f"        FIX: Add 'i want the X' pattern OR 'I want [product_name]' → add_to_cart if product_id resolves")
        print(f"        RISK: 'I want the discount' would false-positive as add_to_cart")
        print(f"        BETTER: Context-aware resolution. If product_id extracted → add_to_cart, else → product_search")
    elif sid == "S07_T1":
        print(f"      - 'I'm looking at' is BROWSE intent, not in any rule")
        print(f"        FIX: Add 'looking at' → product_details (not search — user already knows the product)")
        print(f"        entity product_id resolved: {entities.product_id}")
        print(f"        BETTER: 'looking at [named product]' → PRODUCT_DETAILS with product_id resolved")
    elif sid == "S11_T3":
        print(f"      - 'What about 15%?' needs conversation context to be NEGOTIATION")
        print(f"        discount_percent extracted: {entities.discount_percent}")
        print(f"        Without context: could be DISCOUNT_REQUEST, NEGOTIATION, or GENERAL_QUESTION")
        print(f"        FIX: Stateless rule alone is INSUFFICIENT — needs conversation state")
        print(f"        CORRECT approach: If prior_intent == NEGOTIATION and discount_percent extracted → NEGOTIATION counter-offer")
