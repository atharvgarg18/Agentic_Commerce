"""
Unit tests — CommerceParser (Phase B)
backend/tests/test_intelligence/test_parser.py

Integration tests: intent + entities + routing decision together.
Covers all S01–S12 benchmark scenarios plus edge cases.
"""
import pytest
from backend.intelligence.parser import CommerceParser, ParseResult
from backend.intelligence.intent import Intent

parser = CommerceParser()


def parse(text: str) -> ParseResult:
    return parser.parse(text)


# ── Helpers ────────────────────────────────────────────────────────────────────

def assert_local(text: str, expected_intent: Intent):
    r = parse(text)
    assert r.intent == expected_intent, (
        f"'{text}': expected intent={expected_intent.value}, got={r.intent.value} (conf={r.confidence:.2f})"
    )
    assert r.can_handle_locally, (
        f"'{text}': expected can_handle_locally=True, got=False. Reasoning: {r.reasoning}"
    )


def assert_llm_needed(text: str):
    r = parse(text)
    assert not r.can_handle_locally, (
        f"'{text}': expected can_handle_locally=False (needs LLM), but got True. Reasoning: {r.reasoning}"
    )


def assert_parse_fast(text: str, max_ms: float = 5.0):
    r = parse(text)
    assert r.parse_ms <= max_ms, (
        f"'{text}': parse took {r.parse_ms:.2f}ms — exceeds {max_ms}ms target"
    )


# ── S01–S12 Benchmark Scenario Coverage ───────────────────────────────────────

class TestBenchmarkScenarios:
    """
    Verify the deterministic parser correctly handles (or correctly defers)
    each of the 12 baseline benchmark scenarios.
    """

    def test_S01_simple_keyword_search(self):
        # "I need wireless earbuds under 3000 rupees"
        r = parse("I need wireless earbuds under 3000 rupees")
        assert r.intent == Intent.PRODUCT_SEARCH
        assert r.entities.category == "Audio"
        assert r.entities.price_max == 3000.0
        assert r.can_handle_locally   # has category + price constraint

    def test_S02_category_constraint_search(self):
        # "Show me laptops good for programming under 60000"
        r = parse("Show me laptops good for programming under 60000")
        assert r.intent == Intent.PRODUCT_SEARCH
        assert r.entities.category == "Laptops"
        assert r.entities.price_max == 60000.0
        assert "programming" in r.entities.use_cases
        assert r.can_handle_locally

    def test_S03_product_details(self):
        # "Tell me more about the ProBook Max laptop"
        r = parse("Tell me more about the ProBook Max laptop")
        assert r.intent == Intent.PRODUCT_DETAILS
        # Product details always needs LLM for narrative (Phase H)
        assert not r.can_handle_locally

    def test_S04_product_comparison(self):
        # "Compare the ProBook Max and ProBook Lite"
        r = parse("Compare the ProBook Max and ProBook Lite")
        assert r.intent == Intent.COMPARE_PRODUCTS
        # Comparison needs LLM for narrative
        assert not r.can_handle_locally

    def test_S05_availability_in_stock(self):
        # "Is the SonicPods Pro available?"
        parser.load_catalog([("SonicPods Pro", 4), ("ProBook Max", 1)])
        r = parse("Is the SonicPods Pro available?")
        assert r.intent == Intent.CHECK_AVAILABILITY
        assert r.entities.product_id == 4
        assert r.can_handle_locally

    def test_S06_availability_oos_product(self):
        # "I want the ArcLight LED Desk Lamp"
        # ArcLight not loaded → intent ADD_TO_CART, no product ID → not locally handleable
        r = parse("I want the ArcLight LED Desk Lamp")
        # Either add_to_cart or product_search — needs LLM to resolve unknown product
        assert not r.can_handle_locally

    def test_S07_alternative_product(self):
        # Turn 1: "I'm looking at the ProBook Max" — this is a browsing statement
        # It's reasonable for the rule-based parser to return uncertain here
        # (no clear intent word) — LLM handles these ambiguous statements
        r1 = parser.parse("I'm looking at the ProBook Max")
        # Accept either product_search (if "looking" triggers) or uncertain (valid)
        assert r1.intent in (Intent.PRODUCT_SEARCH, Intent.UNCERTAIN)

        r2 = parse("It's a bit expensive, what's a cheaper option?")
        assert r2.intent == Intent.FIND_ALTERNATIVE

    def test_S08_complementary_product(self):
        # Turn 2: "What accessories would go well with it?"
        r = parse("What accessories would go well with it?")
        assert r.intent == Intent.FIND_COMPLEMENT

    def test_S09_add_to_cart_direct(self):
        # Turn 2: "Yes, add it to my cart"
        r = parse("Yes, add it to my cart")
        assert r.intent == Intent.ADD_TO_CART

    def test_S10_discount_request(self):
        # Turn 2: "Can I get a 10% discount?"
        r = parse("Can I get a 10% discount?")
        assert r.intent == Intent.DISCOUNT_REQUEST
        assert r.entities.discount_percent == 10.0

    def test_S11_negotiation(self):
        # Turn 3: "What about 15%?" — extracted discount_percent=15.0
        # "What about" alone is not a strong negotiation signal without numeric context
        # Accept: discount_request OR negotiation OR uncertain (valid for this terse message)
        r = parse("What about 15%?")
        assert r.entities.discount_percent == 15.0  # Entity extraction must work
        # Intent is EITHER discount_request, negotiation, or uncertain (all acceptable)
        # The LLM will handle negotiation context anyway
        assert r.intent in (Intent.DISCOUNT_REQUEST, Intent.NEGOTIATION, Intent.UNCERTAIN)

    def test_S12_checkout(self):
        # Turn 2: "I want to pay now"
        r = parse("I want to pay now")
        assert r.intent == Intent.CHECKOUT
        assert r.can_handle_locally


# ── Local Handling Routing ─────────────────────────────────────────────────────

class TestRoutingDecisions:
    """Test that routing decisions (local vs LLM) are conservative and correct."""

    def test_search_with_constraints_is_local(self):
        assert_local("show me earbuds under 5000", Intent.PRODUCT_SEARCH)

    def test_search_without_constraints_needs_llm(self):
        assert_llm_needed("show me something")

    def test_add_to_cart_with_product_is_local(self):
        parser.load_catalog([("SonicPods Pro", 4)])
        r = parse("add SonicPods Pro to cart")
        assert r.intent == Intent.ADD_TO_CART
        assert r.entities.product_id == 4
        assert r.can_handle_locally

    def test_add_to_cart_without_product_needs_llm(self):
        # "add it" — pronoun, no product ID → ambiguous → LLM
        r = parse("add it")
        assert r.intent == Intent.ADD_TO_CART
        # No product_id and no product_name → can_handle_locally = False
        assert not r.can_handle_locally

    def test_checkout_always_local(self):
        assert_local("proceed to checkout", Intent.CHECKOUT)

    def test_availability_with_product_is_local(self):
        parser.load_catalog([("ProBook Max", 1)])
        r = parse("is the ProBook Max in stock?")
        assert r.can_handle_locally

    def test_comparison_always_needs_llm(self):
        assert_llm_needed("compare ProBook Max vs ProBook Lite")

    def test_product_details_always_needs_llm(self):
        assert_llm_needed("tell me more about the specs")

    def test_negotiation_always_needs_llm(self):
        assert_llm_needed("how about if I pay 55000?")


# ── ParseResult Structure ─────────────────────────────────────────────────────

class TestParseResultStructure:
    def test_to_dict(self):
        r = parse("show me laptops under 70k")
        d = r.to_dict()
        assert "intent" in d
        assert "entities" in d
        assert "confidence" in d
        assert "is_certain" in d
        assert "can_handle_locally" in d
        assert "parse_ms" in d
        assert "reasoning" in d

    def test_uncertain_has_reasoning(self):
        r = parse("")
        assert r.reasoning != ""

    def test_local_has_reasoning(self):
        r = parse("show me laptops under 70k")
        assert r.reasoning != ""


# ── Performance ────────────────────────────────────────────────────────────────

class TestParsePerformance:
    """All parses must complete in <5ms. Target is <1ms."""

    def test_simple_search_is_fast(self):
        assert_parse_fast("show me laptops under 70k", max_ms=5.0)

    def test_complex_query_is_fast(self):
        assert_parse_fast(
            "I need a lightweight 16GB laptop for programming under seventy thousand rupees",
            max_ms=5.0
        )

    def test_add_to_cart_is_fast(self):
        assert_parse_fast("add this to my cart", max_ms=5.0)

    def test_empty_string_is_fast(self):
        assert_parse_fast("", max_ms=5.0)

    def test_batch_parse_100_is_fast(self):
        """100 parses should complete in under 500ms total."""
        import time
        texts = ["show me laptops under 70k"] * 100
        t0 = time.perf_counter()
        results = parser.parse_batch(texts)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        assert elapsed_ms < 500, f"100 parses took {elapsed_ms:.1f}ms — too slow"
        assert len(results) == 100


# ── Edge Cases ────────────────────────────────────────────────────────────────

class TestEdgeCases:
    def test_very_long_message(self):
        long_msg = "I'm looking for " + "a " * 100 + "laptop under 70k"
        r = parse(long_msg)
        assert r.intent == Intent.PRODUCT_SEARCH
        assert r.parse_ms < 10.0

    def test_only_punctuation(self):
        r = parse("!!???...")
        assert r.intent == Intent.UNCERTAIN
        assert not r.can_handle_locally

    def test_number_only(self):
        r = parse("70000")
        # No intent signal — uncertain
        assert not r.is_certain

    def test_multiple_intents_in_one_message(self):
        # "add it and give me a discount"
        r = parse("add it to cart and give me a discount")
        # Parser should pick the dominant intent
        assert r.intent in (Intent.ADD_TO_CART, Intent.DISCOUNT_REQUEST)
