"""
Unit tests — IntentClassifier (Phase B)
backend/tests/test_intelligence/test_intent.py

Covers 80+ test cases across:
- All 13 intent classes
- Multiple phrasings per class
- Edge cases and ambiguity
- Confidence thresholds
- Certain vs uncertain outcomes
"""
import pytest
from backend.intelligence.intent import IntentClassifier, Intent, CONFIDENCE_THRESHOLD

clf = IntentClassifier()


# ── Helpers ────────────────────────────────────────────────────────────────────

def classify(text: str) -> tuple[Intent, float, bool]:
    m = clf.classify(text)
    return m.intent, m.confidence, m.is_certain


def assert_intent(text: str, expected: Intent):
    intent, conf, certain = classify(text)
    assert intent == expected, (
        f"'{text}'\n  expected={expected.value}, got={intent.value} (conf={conf:.2f})"
    )


def assert_certain(text: str, expected: Intent):
    intent, conf, certain = classify(text)
    assert intent == expected, (
        f"'{text}'\n  expected={expected.value}, got={intent.value} (conf={conf:.2f})"
    )
    assert certain, f"'{text}' expected certain but conf={conf:.2f} < threshold={CONFIDENCE_THRESHOLD}"


def assert_uncertain(text: str):
    intent, conf, certain = classify(text)
    assert intent == Intent.UNCERTAIN, (
        f"'{text}'\n  expected UNCERTAIN, got={intent.value} (conf={conf:.2f})"
    )


# ── ADD_TO_CART ────────────────────────────────────────────────────────────────

class TestAddToCart:
    def test_add_it(self):
        assert_certain("add it to my cart", Intent.ADD_TO_CART)

    def test_add_this(self):
        assert_certain("add this", Intent.ADD_TO_CART)

    def test_add_to_cart_explicit(self):
        assert_certain("add the ProBook Max to my cart", Intent.ADD_TO_CART)

    def test_put_in_cart(self):
        assert_certain("put it in my cart", Intent.ADD_TO_CART)

    def test_ill_take_it(self):
        assert_certain("I'll take it", Intent.ADD_TO_CART)

    def test_ill_take_one(self):
        assert_certain("I'll take one", Intent.ADD_TO_CART)

    def test_buy_this(self):
        assert_certain("buy this", Intent.ADD_TO_CART)

    def test_buy_now(self):
        assert_certain("buy it now", Intent.ADD_TO_CART)

    def test_purchase_this(self):
        assert_certain("I want to purchase this", Intent.ADD_TO_CART)

    def test_order_this(self):
        assert_certain("order this one", Intent.ADD_TO_CART)

    def test_yes_add(self):
        assert_certain("yes, add it", Intent.ADD_TO_CART)

    def test_yes_please_add(self):
        assert_certain("yes please add to cart", Intent.ADD_TO_CART)

    def test_get_this(self):
        assert_certain("I'll get this one", Intent.ADD_TO_CART)


# ── REMOVE_FROM_CART ───────────────────────────────────────────────────────────

class TestRemoveFromCart:
    def test_remove_from_cart(self):
        assert_certain("remove this from my cart", Intent.REMOVE_FROM_CART)

    def test_delete_from_cart(self):
        assert_certain("delete this from cart", Intent.REMOVE_FROM_CART)

    def test_dont_want_it(self):
        assert_certain("I don't want it", Intent.REMOVE_FROM_CART)

    def test_take_it_out(self):
        assert_certain("take it out", Intent.REMOVE_FROM_CART)

    def test_dont_want_this(self):
        assert_certain("don't want this anymore", Intent.REMOVE_FROM_CART)


# ── CHECKOUT ───────────────────────────────────────────────────────────────────

class TestCheckout:
    def test_pay_now(self):
        assert_certain("pay now", Intent.CHECKOUT)

    def test_proceed_to_payment(self):
        assert_certain("proceed to payment", Intent.CHECKOUT)

    def test_place_order(self):
        assert_certain("place the order", Intent.CHECKOUT)

    def test_checkout_explicit(self):
        assert_certain("checkout", Intent.CHECKOUT)

    def test_confirm_order(self):
        assert_certain("confirm my order", Intent.CHECKOUT)

    def test_complete_purchase(self):
        assert_certain("complete the purchase", Intent.CHECKOUT)

    def test_i_want_to_pay(self):
        assert_certain("I want to pay", Intent.CHECKOUT)

    def test_make_payment(self):
        assert_certain("make the payment", Intent.CHECKOUT)


# ── DISCOUNT_REQUEST ───────────────────────────────────────────────────────────

class TestDiscountRequest:
    def test_can_i_get_discount(self):
        assert_certain("can I get a discount?", Intent.DISCOUNT_REQUEST)

    def test_any_offer(self):
        assert_certain("any offer on this?", Intent.DISCOUNT_REQUEST)

    def test_any_discount(self):
        assert_certain("any discount available?", Intent.DISCOUNT_REQUEST)

    def test_ten_percent_off(self):
        assert_certain("can you give me 10% off?", Intent.DISCOUNT_REQUEST)

    def test_explicit_percent(self):
        assert_certain("I want 15% discount", Intent.DISCOUNT_REQUEST)

    def test_reduce_price(self):
        assert_certain("can you reduce the price?", Intent.DISCOUNT_REQUEST)

    def test_better_price(self):
        assert_certain("can I get a better price?", Intent.DISCOUNT_REQUEST)

    def test_give_me_deal(self):
        assert_certain("give me a deal on this", Intent.DISCOUNT_REQUEST)


# ── NEGOTIATION ────────────────────────────────────────────────────────────────

class TestNegotiation:
    def test_how_about_price(self):
        assert_certain("how about ₹50000?", Intent.NEGOTIATION)

    def test_what_if_i_pay(self):
        assert_certain("what if I pay 55000?", Intent.NEGOTIATION)

    def test_too_expensive(self):
        assert_certain("that's too expensive", Intent.NEGOTIATION)

    def test_too_much(self):
        assert_certain("that's too much", Intent.NEGOTIATION)

    def test_meet_in_middle(self):
        assert_certain("can we meet in the middle?", Intent.NEGOTIATION)

    def test_best_price(self):
        assert_certain("what's your best price?", Intent.NEGOTIATION)

    def test_can_you_do_price(self):
        assert_certain("can you do it for Rs 60000?", Intent.NEGOTIATION)


# ── CHECK_AVAILABILITY ─────────────────────────────────────────────────────────

class TestCheckAvailability:
    def test_is_it_available(self):
        assert_certain("is it available?", Intent.CHECK_AVAILABILITY)

    def test_is_this_in_stock(self):
        assert_certain("is this in stock?", Intent.CHECK_AVAILABILITY)

    def test_do_you_have_it(self):
        assert_certain("do you have it?", Intent.CHECK_AVAILABILITY)

    def test_check_stock(self):
        assert_certain("check stock for this", Intent.CHECK_AVAILABILITY)

    def test_check_availability(self):
        assert_certain("check availability", Intent.CHECK_AVAILABILITY)

    def test_in_stock_question(self):
        assert_certain("is the SonicPods Pro in stock?", Intent.CHECK_AVAILABILITY)


# ── PRODUCT_DETAILS ────────────────────────────────────────────────────────────

class TestProductDetails:
    def test_tell_me_more(self):
        assert_certain("tell me more about this", Intent.PRODUCT_DETAILS)

    def test_more_details(self):
        assert_certain("give me more details about the laptop", Intent.PRODUCT_DETAILS)

    def test_what_are_specs(self):
        assert_certain("what are the specs?", Intent.PRODUCT_DETAILS)

    def test_specifications(self):
        assert_certain("what are the specifications of ProBook Max?", Intent.PRODUCT_DETAILS)

    def test_tell_me_about(self):
        assert_certain("tell me about the ProBook Max", Intent.PRODUCT_DETAILS)


# ── COMPARE_PRODUCTS ───────────────────────────────────────────────────────────

class TestCompare:
    def test_compare_explicit(self):
        assert_certain("compare these two laptops", Intent.COMPARE_PRODUCTS)

    def test_vs(self):
        assert_certain("ProBook Max vs ProBook Lite", Intent.COMPARE_PRODUCTS)

    def test_versus(self):
        assert_certain("ProBook Max versus the Lite version", Intent.COMPARE_PRODUCTS)

    def test_which_is_better(self):
        assert_certain("which one is better?", Intent.COMPARE_PRODUCTS)

    def test_difference_between(self):
        assert_certain("what's the difference between these two?", Intent.COMPARE_PRODUCTS)

    def test_which_should_i_buy(self):
        assert_certain("which should I buy?", Intent.COMPARE_PRODUCTS)


# ── FIND_ALTERNATIVE ───────────────────────────────────────────────────────────

class TestFindAlternative:
    def test_alternative_explicit(self):
        assert_certain("any alternative to this?", Intent.FIND_ALTERNATIVE)

    def test_something_else(self):
        assert_certain("show me something else", Intent.FIND_ALTERNATIVE)

    def test_cheaper_option(self):
        assert_certain("any cheaper option?", Intent.FIND_ALTERNATIVE)

    def test_other_options(self):
        assert_certain("show me other options", Intent.FIND_ALTERNATIVE)

    def test_instead(self):
        assert_certain("what can I get instead?", Intent.FIND_ALTERNATIVE)

    def test_substitute(self):
        assert_certain("is there a substitute for this?", Intent.FIND_ALTERNATIVE)


# ── FIND_COMPLEMENT ────────────────────────────────────────────────────────────

class TestFindComplement:
    def test_accessories(self):
        assert_certain("what accessories go with this?", Intent.FIND_COMPLEMENT)

    def test_compatible_with(self):
        assert_certain("what's compatible with this laptop?", Intent.FIND_COMPLEMENT)

    def test_goes_with(self):
        assert_certain("what goes with this?", Intent.FIND_COMPLEMENT)

    def test_bundle(self):
        assert_certain("any bundle available?", Intent.FIND_COMPLEMENT)

    def test_what_else(self):
        assert_certain("what else should I buy?", Intent.FIND_COMPLEMENT)


# ── PRODUCT_SEARCH ─────────────────────────────────────────────────────────────

class TestProductSearch:
    def test_show_me(self):
        assert_certain("show me laptops under 70000", Intent.PRODUCT_SEARCH)

    def test_looking_for(self):
        assert_certain("I'm looking for wireless earbuds", Intent.PRODUCT_SEARCH)

    def test_i_need_a(self):
        assert_certain("I need a laptop for programming", Intent.PRODUCT_SEARCH)

    def test_find_me(self):
        assert_certain("find me a good headphone", Intent.PRODUCT_SEARCH)

    def test_suggest(self):
        assert_certain("suggest a good smartwatch", Intent.PRODUCT_SEARCH)

    def test_recommend(self):
        assert_certain("recommend a laptop for students", Intent.PRODUCT_SEARCH)

    def test_what_laptops(self):
        assert_certain("what laptops do you have?", Intent.PRODUCT_SEARCH)

    def test_any_good(self):
        assert_certain("any good earbuds in your store?", Intent.PRODUCT_SEARCH)


# ── GENERAL_QUESTION ───────────────────────────────────────────────────────────

class TestGeneralQuestion:
    def test_return_policy(self):
        assert_certain("what's your return policy?", Intent.GENERAL_QUESTION)

    def test_warranty_question(self):
        assert_certain("what warranty do you offer?", Intent.GENERAL_QUESTION)

    def test_delivery_policy(self):
        assert_certain("what's the delivery time?", Intent.GENERAL_QUESTION)

    def test_return_policy_bare(self):
        assert_certain("return policy please", Intent.GENERAL_QUESTION)


# ── UNCERTAIN ──────────────────────────────────────────────────────────────────

class TestUncertain:
    def test_empty_string(self):
        assert_uncertain("")

    def test_ambiguous_hi(self):
        # "hi" alone gives no intent signal
        intent, conf, certain = classify("hi there")
        assert not certain or conf < CONFIDENCE_THRESHOLD

    def test_completely_unrelated(self):
        intent, conf, certain = classify("what's the weather like today?")
        assert not certain

    def test_single_word_add(self):
        # "add" alone has low confidence (0.50) — below threshold
        intent, conf, certain = classify("add")
        # Should be uncertain due to low confidence
        assert not certain or conf < 0.75


# ── NATURAL LANGUAGE VARIATIONS ────────────────────────────────────────────────

class TestNaturalVariations:
    """Test real-world phrasings with typos, mixed case, different structures."""

    def test_lowercase_all(self):
        assert_intent("show me laptops under 70k", Intent.PRODUCT_SEARCH)

    def test_uppercase_all(self):
        assert_intent("SHOW ME LAPTOPS", Intent.PRODUCT_SEARCH)

    def test_mixed_case(self):
        assert_intent("Add It To My Cart", Intent.ADD_TO_CART)

    def test_with_product_name(self):
        assert_intent("add ProBook Max to my cart", Intent.ADD_TO_CART)

    def test_with_punctuation(self):
        assert_intent("is it available?!", Intent.CHECK_AVAILABILITY)

    def test_hinglish_add(self):
        # "le lo" etc. are not in English rules — should be uncertain
        intent, conf, certain = classify("mujhe ye laptop chahiye")
        assert not certain  # Non-English → uncertain → LLM fallback

    def test_informal_yes(self):
        assert_intent("yeah add it", Intent.ADD_TO_CART)

    def test_polite_form(self):
        assert_intent("could you show me some laptops please?", Intent.PRODUCT_SEARCH)

    def test_short_search(self):
        assert_intent("I need earbuds", Intent.PRODUCT_SEARCH)

    def test_checkout_with_context(self):
        assert_intent("ok I'm ready to pay", Intent.CHECKOUT)
