"""
scripts/build_dataset.py
Phase 2C.1 — Dataset builder.

Converts seed examples from test_intent.py + benchmark_phase_b.py into
intent_dataset.jsonl, then generates synthetic examples via template expansion.

Run:
    python scripts/build_dataset.py

Output:
    data/intent_dataset.jsonl   — all examples with train/val/test splits
    data/dataset_stats.txt      — per-class counts and split distribution
"""
import json
import random
import sys
import io
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

random.seed(42)  # Reproducible splits

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# SECTION 1: Seed examples extracted from test_intent.py
# Source: backend/tests/test_intelligence/test_intent.py
# These are manually authored, high-quality examples — never touched by ML training
# if they end up in val/test, but used as primary training signal.
# ---------------------------------------------------------------------------

SEED_EXAMPLES = [
    # add_to_cart — 16 examples
    {"text": "add it to my cart",            "intent": "add_to_cart"},
    {"text": "add this",                      "intent": "add_to_cart"},
    {"text": "add the ProBook Max to my cart","intent": "add_to_cart"},
    {"text": "put it in my cart",             "intent": "add_to_cart"},
    {"text": "I'll take it",                  "intent": "add_to_cart"},
    {"text": "I'll take one",                 "intent": "add_to_cart"},
    {"text": "buy this",                      "intent": "add_to_cart"},
    {"text": "buy it now",                    "intent": "add_to_cart"},
    {"text": "I want to purchase this",       "intent": "add_to_cart"},
    {"text": "order this one",                "intent": "add_to_cart"},
    {"text": "yes, add it",                   "intent": "add_to_cart"},
    {"text": "yes please add to cart",        "intent": "add_to_cart"},
    {"text": "I'll get this one",             "intent": "add_to_cart"},
    {"text": "Add It To My Cart",             "intent": "add_to_cart"},
    {"text": "add ProBook Max to my cart",    "intent": "add_to_cart"},
    {"text": "yeah add it",                   "intent": "add_to_cart"},

    # checkout — 9 examples
    {"text": "pay now",                       "intent": "checkout"},
    {"text": "proceed to payment",            "intent": "checkout"},
    {"text": "place the order",               "intent": "checkout"},
    {"text": "checkout",                      "intent": "checkout"},
    {"text": "confirm my order",              "intent": "checkout"},
    {"text": "complete the purchase",         "intent": "checkout"},
    {"text": "I want to pay",                 "intent": "checkout"},
    {"text": "make the payment",              "intent": "checkout"},
    {"text": "ok I'm ready to pay",           "intent": "checkout"},

    # check_availability — 7 examples
    {"text": "is it available?",              "intent": "check_availability"},
    {"text": "is this in stock?",             "intent": "check_availability"},
    {"text": "do you have it?",               "intent": "check_availability"},
    {"text": "check stock for this",          "intent": "check_availability"},
    {"text": "check availability",            "intent": "check_availability"},
    {"text": "is the SonicPods Pro in stock?","intent": "check_availability"},
    {"text": "is it available?!",             "intent": "check_availability"},

    # compare_products — 6 examples
    {"text": "compare these two laptops",          "intent": "compare_products"},
    {"text": "ProBook Max vs ProBook Lite",         "intent": "compare_products"},
    {"text": "ProBook Max versus the Lite version", "intent": "compare_products"},
    {"text": "which one is better?",               "intent": "compare_products"},
    {"text": "what's the difference between these two?", "intent": "compare_products"},
    {"text": "which should I buy?",                "intent": "compare_products"},

    # discount_request — 8 examples
    {"text": "can I get a discount?",         "intent": "discount_request"},
    {"text": "any offer on this?",            "intent": "discount_request"},
    {"text": "any discount available?",       "intent": "discount_request"},
    {"text": "can you give me 10% off?",      "intent": "discount_request"},
    {"text": "I want 15% discount",           "intent": "discount_request"},
    {"text": "can you reduce the price?",     "intent": "discount_request"},
    {"text": "can I get a better price?",     "intent": "discount_request"},
    {"text": "give me a deal on this",        "intent": "discount_request"},

    # find_alternative — 6 examples
    {"text": "any alternative to this?",      "intent": "find_alternative"},
    {"text": "show me something else",        "intent": "find_alternative"},
    {"text": "any cheaper option?",           "intent": "find_alternative"},
    {"text": "show me other options",         "intent": "find_alternative"},
    {"text": "what can I get instead?",       "intent": "find_alternative"},
    {"text": "is there a substitute for this?","intent": "find_alternative"},

    # find_complement — 5 examples
    {"text": "what accessories go with this?",     "intent": "find_complement"},
    {"text": "what's compatible with this laptop?","intent": "find_complement"},
    {"text": "what goes with this?",               "intent": "find_complement"},
    {"text": "any bundle available?",              "intent": "find_complement"},
    {"text": "what else should I buy?",            "intent": "find_complement"},

    # general_question — 4 examples
    {"text": "what's your return policy?",    "intent": "general_question"},
    {"text": "what warranty do you offer?",   "intent": "general_question"},
    {"text": "what's the delivery time?",     "intent": "general_question"},
    {"text": "return policy please",          "intent": "general_question"},

    # negotiation — 7 examples
    {"text": "how about 50000?",              "intent": "negotiation"},
    {"text": "what if I pay 55000?",          "intent": "negotiation"},
    {"text": "that's too expensive",          "intent": "negotiation"},
    {"text": "that's too much",               "intent": "negotiation"},
    {"text": "can we meet in the middle?",    "intent": "negotiation"},
    {"text": "what's your best price?",       "intent": "negotiation"},
    {"text": "can you do it for Rs 60000?",   "intent": "negotiation"},

    # product_details — 5 examples
    {"text": "tell me more about this",           "intent": "product_details"},
    {"text": "give me more details about the laptop","intent": "product_details"},
    {"text": "what are the specs?",               "intent": "product_details"},
    {"text": "what are the specifications of ProBook Max?","intent": "product_details"},
    {"text": "tell me about the ProBook Max",     "intent": "product_details"},

    # product_search — 12 examples
    {"text": "show me laptops under 70000",       "intent": "product_search"},
    {"text": "I'm looking for wireless earbuds",  "intent": "product_search"},
    {"text": "I need a laptop for programming",   "intent": "product_search"},
    {"text": "find me a good headphone",          "intent": "product_search"},
    {"text": "suggest a good smartwatch",         "intent": "product_search"},
    {"text": "recommend a laptop for students",   "intent": "product_search"},
    {"text": "what laptops do you have?",         "intent": "product_search"},
    {"text": "any good earbuds in your store?",   "intent": "product_search"},
    {"text": "show me laptops under 70k",         "intent": "product_search"},
    {"text": "SHOW ME LAPTOPS",                   "intent": "product_search"},
    {"text": "could you show me some laptops please?","intent": "product_search"},
    {"text": "I need earbuds",                    "intent": "product_search"},

    # remove_from_cart — 5 examples
    {"text": "remove this from my cart",      "intent": "remove_from_cart"},
    {"text": "delete this from cart",         "intent": "remove_from_cart"},
    {"text": "I don't want it",               "intent": "remove_from_cart"},
    {"text": "take it out",                   "intent": "remove_from_cart"},
    {"text": "don't want this anymore",       "intent": "remove_from_cart"},
]

# ---------------------------------------------------------------------------
# SECTION 2: Benchmark scenarios (HELD-OUT — test split ONLY, never train/val)
# Source: benchmark_phase_b.py
# ---------------------------------------------------------------------------

BENCHMARK_EXAMPLES = [
    {"text": "I need wireless earbuds under 3000 rupees",    "intent": "product_search",    "requires_context": False},
    {"text": "Show me laptops good for programming under 60000","intent": "product_search",  "requires_context": False},
    {"text": "Tell me more about the ProBook Max laptop",    "intent": "product_details",   "requires_context": False},
    {"text": "Compare the ProBook Max and ProBook Lite",     "intent": "compare_products",  "requires_context": False},
    {"text": "Is the SonicPods Pro available?",              "intent": "check_availability","requires_context": False},
    {"text": "I want the ArcLight LED Desk Lamp",            "intent": "product_search",    "requires_context": False},
    {"text": "I'm looking at the ProBook Max",               "intent": "product_details",   "requires_context": False},
    {"text": "It's a bit expensive, what's a cheaper option?","intent": "find_alternative", "requires_context": True},
    {"text": "What accessories would go well with it?",       "intent": "find_complement",   "requires_context": True},
    {"text": "Yes, add it to my cart",                       "intent": "add_to_cart",       "requires_context": True},
    {"text": "Add SonicPods Pro to my cart",                 "intent": "add_to_cart",       "requires_context": False},
    {"text": "Can I get a 10% discount?",                    "intent": "discount_request",  "requires_context": False},
    {"text": "What about 15%?",                              "intent": "negotiation",       "requires_context": True},
    {"text": "I want to pay now",                            "intent": "checkout",          "requires_context": False},
]

# ---------------------------------------------------------------------------
# SECTION 3: Synthetic examples — template substitution
# These are carefully authored by hand, NOT LLM-generated.
# Linguistically distinct from seed examples.
# ---------------------------------------------------------------------------

PRODUCTS = [
    "ProBook Max", "ProBook Lite", "SonicPods Pro", "SonicPods SE",
    "FitPulse Band", "StreamCast Pro", "VibeGear Mouse", "TypeX Keyboard",
    "ArcLight Desk Lamp",
]
PRICES = [4999, 6399, 7499, 8999, 12999, 15999, 24999, 34999, 45000, 59999, 74999]
CATEGORIES = ["laptop", "earbuds", "headphones", "smartwatch", "speaker", "mouse", "keyboard"]
BRANDS = ["Apple", "Samsung", "Sony", "JBL", "HP", "Dell", "Lenovo"]

SYNTHETIC = {
    "add_to_cart": [
        # Colloquial / novel phrasings rules miss
        "I'll grab the {product}",
        "gimme the {product}",
        "I think I'll take that one",
        "get me one of those",
        "I want to get this",
        "can you add the {product}",
        "yes, get it for me",
        "I'm going to take the {product}",
        "let me get one",
        "I'll go ahead and order this",
        "put the {product} in my bag",
        "grab this for me please",
        "add one to cart",
        "I'll take the {product} please",
        "cart this",
        "add it please",
        "yep, I'll buy it",
        "go ahead and add it",
        "I want to order this right now",
        "add two of these",
        "please add this product",
        "I'd like to add this to my order",
        "ok let's go with the {product}",
        "take it",
        "I want it",
        "I'll buy the {product}",
        "yes add {product}",
        "put this in my cart",
        "I'll get the {product}",
        "add the {product} to my order",
        "get this",
        "I want to buy the {product}",
        "put it in",
        "I'll pick this up",
    ],

    "product_search": [
        # Semantic / use-case driven — rules miss
        "show me something for college",
        "do you have anything for gaming?",
        "can you find me something cheaper",
        "something around 5k",
        "what do you have for working from home?",
        "show me {category} options",
        "I'm looking for a {category}",
        "find me a {category} under {price}",
        "what {category} do you sell?",
        "any {category} in stock?",
        "got any {brand} products?",
        "what are your cheapest {category}?",
        "show me your best {category}",
        "I need something for music",
        "looking for gifts under 5000",
        "anything in my budget of 10000?",
        "what's popular right now?",
        "show me wireless options",
        "I need a lightweight laptop",
        "any budget earbuds?",
        "what {category} would you recommend?",
        "I'd like to see your {category} selection",
        "show me options under {price}",
        "anything good for the price?",
        "what are your top picks?",
        "I need something portable",
        "show me {category} for students",
        "any good deals?",
        "find me something in the {category} category",
        "I'm searching for a {category}",
        "any {category} recommendations?",
        "help me find a {category}",
        "what's your best {category}?",
        "I need a new {category}",
        "show me {category} between {price2} and {price1}",
    ],

    "checkout": [
        "let's do this",
        "I'm ready, let's pay",
        "go ahead with payment",
        "take my money",
        "process my payment",
        "I want to finalize my order",
        "let me pay for this",
        "proceed with the purchase",
        "I'm ready to check out",
        "finish the purchase",
        "complete the order",
        "do the checkout",
        "I want to place my order now",
        "let's complete this transaction",
        "proceed to pay",
        "I'd like to pay now",
        "let me place the order",
        "charge me",
        "I'm done shopping, let's pay",
        "take me to payment",
        "finalize my purchase",
        "yes, I'm ready to pay",
        "go ahead and charge my card",
        "submit my order",
        "I'll pay now",
    ],

    "discount_request": [
        "any offers for me?",
        "can you do better on the price?",
        "is there any coupon?",
        "can I get a price cut?",
        "do you have any promotions?",
        "any special price for me?",
        "can you knock something off?",
        "is this the final price?",
        "any discount for new customers?",
        "can you throw in a discount?",
        "what's the best you can do?",
        "I'd love a discount on this",
        "any markdown available?",
        "please give me some discount",
        "can you offer me something?",
        "is there room to negotiate the price?",
        "any loyalty discount?",
        "could you shave a bit off the price?",
        "I'm hoping for a deal",
        "any cashback or offer?",
        "can I get this cheaper?",
        "do you match prices?",
        "can you give me a deal?",
        "any sale going on?",
        "is there any way to get this at a lower price?",
    ],

    "negotiation": [
        # Context-dependent counter-offers and price pushback
        "I can do {price}",
        "what about {price}?",
        "how about {price} rupees?",
        "can you do {price}?",
        "I'd pay {price} for it",
        "I can go up to {price}",
        "my budget is {price}",
        "can you match {price}?",
        "I'll pay {price} right now",
        "how about we settle at {price}?",
        "that price is a bit high for me",
        "I think we can do better",
        "can you bring it down?",
        "I'm not sure I can afford that",
        "that seems a bit steep",
        "I was expecting it to be cheaper",
        "can you go any lower?",
        "is that the best you can offer?",
        "can you do a bit less?",
        "I think {price} is fair",
        "let's say {price} and we have a deal",
        "I'll take it at {price}",
        "what if I paid {price}?",
        "even {price} would work for me",
        "could you come down to {price}?",
        "I'll buy right now if you can do {price}",
        "split the difference? I'll pay {price}",
        "I was thinking more like {price}",
        "any chance of {price}?",
        "how does {price} sound?",
    ],

    "check_availability": [
        "do you have the {product} in stock?",
        "is {product} available?",
        "do you carry the {product}?",
        "is the {product} available for purchase?",
        "can I get the {product}?",
        "do you have {product}?",
        "is {product} in stock right now?",
        "do you still have the {product}?",
        "is there {product} available?",
        "how many {product} are left?",
        "any {product} in store?",
        "do you stock the {product}?",
        "is this item available?",
        "can I order this right now?",
        "is it currently in stock?",
        "do you have anything in stock?",
        "is there stock available?",
        "when will this be back in stock?",
        "is the {product} currently available?",
        "check if {product} is available",
    ],

    "compare_products": [
        "{product} vs {product2}, which is better?",
        "compare {product} and {product2}",
        "what's the difference between {product} and {product2}?",
        "help me decide between {product} and {product2}",
        "is {product} better than {product2}?",
        "{product} or {product2}?",
        "which is better value, {product} or {product2}?",
        "how does {product} stack up against {product2}?",
        "I'm torn between {product} and {product2}",
        "side by side comparison please",
        "pit these two against each other",
        "which would you recommend between these two?",
        "compare those two for me",
        "I need to choose between these, help me compare",
        "what are the differences?",
        "which is more durable?",
        "which has better battery life?",
        "which gives more value for money?",
        "pros and cons of each?",
        "which should I pick?",
    ],

    "find_alternative": [
        "I'm looking for something similar",
        "what else is there?",
        "anything else in my budget?",
        "show me a cheaper version",
        "do you have something like this but cheaper?",
        "I need something similar to the {product}",
        "any alternatives to the {product}?",
        "what's a budget-friendly alternative?",
        "show me something in the same category",
        "any similar products?",
        "something with the same features but cheaper?",
        "is there a more affordable option?",
        "what's a good substitute for this?",
        "can you suggest something similar?",
        "are there any other options?",
        "show me related products",
        "what if I can't afford this one?",
        "any budget options?",
        "something comparable but less expensive",
        "is there a lower-priced version?",
        "any other models available?",
        "I'd like to see other options in this range",
        "what else do you have like this?",
        "show me alternatives",
        "is there a cheaper model?",
    ],

    "product_details": [
        "tell me more about the {product}",
        "what can you tell me about the {product}?",
        "I want to know more about this",
        "give me the full details",
        "what's the battery life like?",
        "how's the build quality?",
        "what are the key features?",
        "describe this product for me",
        "I'm interested in the {product}, tell me about it",
        "what makes the {product} special?",
        "what should I know about this?",
        "detail the features please",
        "what comes in the box?",
        "how does this perform?",
        "is this good quality?",
        "what's the display like?",
        "tell me the specs",
        "what's the RAM on this?",
        "how much storage does it have?",
        "is this good for everyday use?",
    ],

    "find_complement": [
        "what do people usually buy with this?",
        "are there accessories for the {product}?",
        "what pairs well with this?",
        "suggest something to go with the {product}",
        "what should I buy alongside this?",
        "any recommended add-ons?",
        "what complements this product?",
        "is there a case or cover for this?",
        "any peripherals I should get?",
        "what else do I need with this?",
        "suggest a complete setup",
        "what extras should I get?",
        "any must-have accessories?",
        "what accessories do most people buy?",
        "build me a bundle",
        "what goes well with the {product}?",
        "anything to pair with this?",
        "what's a good accessory for this?",
        "any good add-ons for the {product}?",
        "make me a complete kit",
    ],

    "general_question": [
        "what's your exchange policy?",
        "how long does delivery take?",
        "do you ship to all cities?",
        "what payment methods do you accept?",
        "is there a warranty on this?",
        "how do I return a product?",
        "do you offer EMI?",
        "what's the refund process?",
        "is my payment secure?",
        "how do I track my order?",
        "do you have a loyalty programme?",
        "what if the product is defective?",
        "what's the cancellation policy?",
        "how long does the warranty last?",
        "do you offer international shipping?",
        "is there a customer support number?",
        "how can I contact support?",
        "do you accept returns?",
        "what are the return conditions?",
        "do you have cash on delivery?",
    ],

    "remove_from_cart": [
        "remove the {product} from cart",
        "I don't want the {product} anymore",
        "delete the {product}",
        "please remove this item",
        "take the {product} out of my cart",
        "cancel that item",
        "I changed my mind, remove it",
        "get rid of this",
        "I want to drop this from my order",
        "remove that product",
        "undo that add",
        "strike that, I don't want it",
        "I'll pass on the {product}",
        "remove it please",
        "scratch that",
        "I'm not going to get this one",
        "take it off my list",
        "remove the last item I added",
        "I want to delete this from my cart",
        "clear this item",
    ],

    "uncertain": [
        # Genuine do-nothing / acknowledgement / off-topic
        "ok",
        "thanks",
        "alright",
        "sure",
        "got it",
        "noted",
        "cool",
        "hmm",
        "interesting",
        "let me think",
        "not right now",
        "maybe later",
        "I'll think about it",
        "ok I see",
        "makes sense",
        "hi",
        "hello",
        "hey there",
        "good morning",
        "what's the weather like?",
        "who are you?",
        "never mind",
        "forget it",
        "I'm just browsing",
        "just looking",
    ],
}


def fill_template(template: str) -> str:
    """Substitute product/price/category/brand placeholders."""
    import re
    text = template
    p = random.choice(PRODUCTS)
    p2 = random.choice([x for x in PRODUCTS if x != p])
    price = random.choice(PRICES)
    price2 = random.choice([x for x in PRICES if x != price])
    cat = random.choice(CATEGORIES)
    brand = random.choice(BRANDS)
    text = text.replace("{product}", p)
    text = text.replace("{product2}", p2)
    text = text.replace("{price}", str(price))
    text = text.replace("{price2}", str(price2))
    text = text.replace("{price1}", str(max(price, price2)))
    text = text.replace("{category}", cat)
    text = text.replace("{brand}", brand)
    return text


def build_examples() -> list[dict]:
    all_examples = []
    counter = {"seed": 0, "benchmark": 0, "synthetic": 0}

    # Seed examples → train/val split (80/20)
    seed_shuffled = list(SEED_EXAMPLES)
    random.shuffle(seed_shuffled)
    for i, ex in enumerate(seed_shuffled):
        split = "val" if i % 5 == 0 else "train"
        all_examples.append({
            "id": f"SEED{len(all_examples):04d}",
            "text": ex["text"],
            "context_prefix": "",
            "intent": ex["intent"],
            "source": "seed_test",
            "requires_context": False,
            "variant_type": "seed",
            "confidence_expected": "high",
            "split": split,
        })
        counter["seed"] += 1

    # Benchmark examples → test ONLY (never train/val)
    for ex in BENCHMARK_EXAMPLES:
        all_examples.append({
            "id": f"BENCH{len(all_examples):04d}",
            "text": ex["text"],
            "context_prefix": "[CTX:HAS_PRODUCT] [CTX:NEG]" if ex.get("requires_context") else "",
            "intent": ex["intent"],
            "source": "seed_benchmark",
            "requires_context": ex.get("requires_context", False),
            "variant_type": "benchmark",
            "confidence_expected": "high_with_context" if ex.get("requires_context") else "high",
            "split": "test",
        })
        counter["benchmark"] += 1

    # Synthetic examples — template expansion
    # Target: 35–50 per class in train, proportional val
    for intent, templates in SYNTHETIC.items():
        shuffled = list(templates)
        random.shuffle(shuffled)
        # Expand templates; multiple passes with different random substitutions
        expanded = []
        seen: set = set()
        for _pass in range(20):   # max 20 passes — terminates even with tiny template sets
            for t in shuffled:
                filled = fill_template(t)
                if filled not in seen:
                    seen.add(filled)
                    expanded.append(filled)
                if len(expanded) >= 45:
                    break
            if len(expanded) >= 45:
                break
        # Use however many unique examples we obtained

        for i, text in enumerate(expanded):
            # 70% train, 15% val, 15% test
            r = i % 20
            if r < 14:
                split = "train"
            elif r < 17:
                split = "val"
            else:
                split = "test"

            # Context prefix for negotiation/add context-dependent examples
            ctx_prefix = ""
            if intent == "negotiation" and "CTX" not in text:
                ctx_prefix = "[CTX:NEG] [CTX:HAS_PRODUCT]"

            all_examples.append({
                "id": f"SYN{len(all_examples):04d}",
                "text": text,
                "context_prefix": ctx_prefix,
                "intent": intent,
                "source": "synthetic_template",
                "requires_context": bool(ctx_prefix),
                "variant_type": "synthetic",
                "confidence_expected": "high",
                "split": split,
            })
            counter["synthetic"] += 1

    return all_examples, counter


def print_stats(examples: list[dict]) -> str:
    from collections import Counter
    lines = ["=== Dataset Statistics ===\n"]

    # Per split
    splits = Counter(e["split"] for e in examples)
    lines.append("Split distribution:")
    for s in ["train", "val", "test"]:
        lines.append(f"  {s:10s}: {splits[s]:>4d}")
    lines.append(f"  {'total':10s}: {len(examples):>4d}\n")

    # Per intent per split
    lines.append("Per-intent counts (train / val / test):")
    intents = sorted(set(e["intent"] for e in examples))
    for intent in intents:
        t = sum(1 for e in examples if e["intent"] == intent and e["split"] == "train")
        v = sum(1 for e in examples if e["intent"] == intent and e["split"] == "val")
        ts = sum(1 for e in examples if e["intent"] == intent and e["split"] == "test")
        total = t + v + ts
        lines.append(f"  {intent:<25} train={t:>3}  val={v:>3}  test={ts:>3}  total={total:>3}")

    # Per source
    lines.append("\nPer source:")
    sources = Counter(e["source"] for e in examples)
    for src, cnt in sorted(sources.items()):
        lines.append(f"  {src:<25}: {cnt}")

    return "\n".join(lines)


if __name__ == "__main__":
    examples, counter = build_examples()

    # Write JSONL
    out_path = DATA_DIR / "intent_dataset.jsonl"
    with open(out_path, "w", encoding="utf-8") as f:
        for ex in examples:
            f.write(json.dumps(ex, ensure_ascii=False) + "\n")

    stats = print_stats(examples)
    print(stats)

    stats_path = DATA_DIR / "dataset_stats.txt"
    with open(stats_path, "w", encoding="utf-8") as f:
        f.write(stats)
        f.write(f"\n\nSeed: {counter['seed']}  Benchmark: {counter['benchmark']}  Synthetic: {counter['synthetic']}\n")

    print(f"\nDataset saved to: {out_path} ({len(examples)} total examples)")
    print(f"Stats saved to: {stats_path}")
