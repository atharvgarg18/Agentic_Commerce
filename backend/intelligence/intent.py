"""
Commerce Intelligence Layer — Intent Classifier
backend/intelligence/intent.py

Rule-based intent classification for commerce interactions.
No ML model. No external API calls. Pure deterministic pattern matching.

Design principles:
- Highest-priority rules win (specific > general)
- Confidence reflects pattern match strength, not LLM probability
- Returns uncertain when ambiguous → LLM fallback
- Inference time target: <1ms
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ── Intent taxonomy ────────────────────────────────────────────────────────────

class Intent(str, Enum):
    PRODUCT_SEARCH      = "product_search"
    PRODUCT_DETAILS     = "product_details"
    COMPARE_PRODUCTS    = "compare_products"
    FIND_ALTERNATIVE    = "find_alternative"
    FIND_COMPLEMENT     = "find_complement"
    CHECK_AVAILABILITY  = "check_availability"
    ADD_TO_CART         = "add_to_cart"
    REMOVE_FROM_CART    = "remove_from_cart"
    DISCOUNT_REQUEST    = "discount_request"
    CHECKOUT            = "checkout"
    ORDER_STATUS        = "order_status"
    NEGOTIATION         = "negotiation"
    GENERAL_QUESTION    = "general_question"
    UNCERTAIN           = "uncertain"          # below confidence threshold


@dataclass
class IntentMatch:
    intent: Intent
    confidence: float                          # 0.0 – 1.0
    matched_rules: list[str] = field(default_factory=list)
    is_certain: bool = False                   # True when confidence >= THRESHOLD

    def __repr__(self) -> str:
        return f"IntentMatch({self.intent.value}, conf={self.confidence:.2f}, certain={self.is_certain})"


# ── Confidence threshold ────────────────────────────────────────────────────────
# Start at 0.75. Will be calibrated against labeled test data in Phase C.
# Below this → fall through to LLM.
CONFIDENCE_THRESHOLD = 0.75


# ── Rule definitions ───────────────────────────────────────────────────────────
# Each rule: (pattern, confidence_contribution, rule_label)
# Rules are checked in priority order within each intent.
# A text can match multiple intents — the one with the highest total score wins.
# If top two intents are within 0.10 of each other → uncertain.

_INTENT_RULES: dict[Intent, list[tuple[str, float, str]]] = {

    # ── Cart mutations (highest priority — very explicit) ──────────────────────
    Intent.ADD_TO_CART: [
        (r"\badd\s+(?:it|this|that|one|the)\b",             0.90, "add_pronoun"),
        (r"\badd\s+\w+\s+to\s+(?:my\s+)?cart\b",            0.95, "add_to_cart_explicit"),
        (r"\badd\s+.+?\s+to\s+(?:my\s+)?cart\b",            0.92, "add_named_to_cart"),
        (r"\bput\s+(?:it|this|that)\s+in\s+(?:my\s+)?cart\b", 0.90, "put_in_cart"),
        (r"\bi('ll| will)\s+(?:take|buy|get)\s+(?:it|this|that|one)\b", 0.90, "ill_take"),
        (r"\bbuy\s+(?:this|it|that|one|now)\b",              0.85, "buy_this"),
        (r"\bpurchase\s+(?:this|it|that|one)\b",             0.85, "purchase_this"),
        (r"\border\s+(?:this|it|that|one)\b",                0.80, "order_this"),
        (r"\byes[,.]?\s*(?:add|please\s+add)\b",             0.80, "yes_add"),
        (r"\byeah\s+add\b",                                  0.80, "yeah_add"),
        (r"\badd\b",                                          0.50, "add_bare"),
    ],

    Intent.REMOVE_FROM_CART: [
        (r"\bremove\s+(?:it|this|that)\s+from\s+(?:my\s+)?cart\b", 0.95, "remove_from_cart_explicit"),
        (r"\bdelete\s+(?:it|this|that)\s+from\s+(?:my\s+)?cart\b", 0.90, "delete_from_cart"),
        (r"\b(?:i\s+)?don'?t\s+want\s+(?:it|this|that)\b",  0.80, "dont_want"),
        (r"\btake\s+(?:it|this|that)\s+out\b",               0.80, "take_out"),
        (r"\bremove\b",                                       0.45, "remove_bare"),
    ],

    # ── Checkout (very explicit trigger) ──────────────────────────────────────
    Intent.CHECKOUT: [
        (r"\bproceed\s+to\s+(?:pay|checkout|payment)\b",     0.95, "proceed_to_pay"),
        (r"\bplace\s+(?:the\s+)?order\b",                    0.95, "place_order"),
        (r"\bconfirm\s+(?:the\s+|my\s+)?(?:order|purchase|payment)\b", 0.92, "confirm_order"),
        (r"\bcomplete\s+(?:the\s+)?(?:order|purchase|checkout)\b", 0.90, "complete_order"),
        (r"\bi\s+want\s+to\s+pay\b",                         0.90, "want_to_pay"),
        (r"\bready\s+to\s+pay\b",                            0.90, "ready_to_pay"),
        (r"\bpay\s+now\b",                                    0.90, "pay_now"),
        (r"\bcheckout\b",                                     0.85, "checkout_bare"),
        (r"\bmake\s+(?:the\s+)?payment\b",                   0.85, "make_payment"),
        (r"\bok\s+(?:i'm|i\s+am)\s+ready\s+to\s+pay\b",     0.88, "ok_ready_to_pay"),
        (r"\bpay\b",                                          0.45, "pay_bare"),
    ],

    # ── Discount / negotiation ─────────────────────────────────────────────────
    Intent.DISCOUNT_REQUEST: [
        (r"\bcan\s+(?:i|you)\s+get\s+(?:a\s+)?(?:discount|deal|offer)\b", 0.90, "can_get_discount"),
        (r"\bany\s+(?:discount|offer|deal)\b",               0.85, "any_discount"),
        (r"\bgive\s+me\s+(?:a\s+)?(?:discount|deal)\b",      0.85, "give_discount"),
        (r"\bhow\s+much\s+(?:of\s+a\s+)?(?:discount|off)\b", 0.90, "how_much_discount"),
        (r"\bdiscount\s+(?:is\s+)?possible\b",               0.90, "discount_possible"),
        (r"\bwhat\s+(?:is\s+the\s+)?discount\b",             0.88, "what_discount"),
        (r"\b\d+\s*%\s*(?:off|discount)\b",                  0.90, "explicit_percent_off"),
        (r"\breduce\s+(?:the\s+)?price\b",                   0.85, "reduce_price"),
        (r"\bbetter\s+price\b",                              0.80, "better_price"),
        (r"\bcheaper\b",                                     0.55, "cheaper_bare"),
        (r"\bdiscount\b",                                    0.70, "discount_bare"),
        (r"\boffer\b",                                       0.45, "offer_bare"),
    ],


    Intent.NEGOTIATION: [
        (r"\bhow\s+about\s+(?:₹|\brs\.?\b|inr)?\s*\d",      0.90, "how_about_price"),
        (r"\bwhat\s+if\s+i\s+(?:pay|give|offer)\b",          0.90, "what_if_pay"),
        (r"\bcan\s+you\s+(?:do|make)\s+(?:it|this)\s+(?:for\s+)?(?:₹|\brs\.?\b|inr)?\s*\d", 0.87, "can_you_do_price"),
        (r"\bhow\s+about\s+\d",                               0.88, "how_about_number"),
        (r"\btoo\s+(?:much|expensive|high|steep)\b",         0.75, "too_expensive"),
        (r"\bmeet\s+(?:me\s+)?(?:in\s+the\s+)?middle\b",    0.85, "meet_middle"),
        (r"\bfinal\s+(?:offer|price)\b",                     0.85, "final_offer"),
        (r"\bnot\s+(?:that\s+much|worth\s+that)\b",          0.75, "not_worth_that"),
        (r"\bwhat(?:'s|\s+is)\s+(?:your\s+)?best\s+(?:offer|price|deal)\b", 0.85, "best_offer"),
    ],

    # ── Availability ───────────────────────────────────────────────────────────
    Intent.CHECK_AVAILABILITY: [
        (r"\bis\s+(?:it|this|that)\s+(?:in\s+stock|available)\b", 0.95, "is_it_available"),
        (r"\bis\s+(?:the\s+)?\w[\w\s]+(?:in\s+stock|available)\b", 0.90, "is_named_available"),
        (r"\bdo\s+you\s+have\s+(?:it|this|that)\b",          0.90, "do_you_have"),
        (r"\bcheck\s+(?:the\s+)?(?:stock|availability|inventory)\b", 0.90, "check_stock"),
        (r"\bin\s+stock\b",                                  0.85, "in_stock"),
        (r"\bavailable\b",                                   0.70, "available_bare"),
        (r"\bstock\b",                                       0.55, "stock_bare"),
    ],

    # ── Product details ────────────────────────────────────────────────────────
    Intent.PRODUCT_DETAILS: [
        (r"\btell\s+me\s+more\s+about\b",                    0.90, "tell_me_more"),
        (r"\bmore\s+(?:details?|info(?:rmation)?)\s+(?:about|on)\b", 0.90, "more_details"),
        (r"\bwhat\s+(?:are|is)\s+(?:the\s+)?spec(?:ification)?s?\b", 0.90, "what_specs"),
        (r"\bspec(?:ification)?s?\s+(?:of|for)\b",           0.85, "specs_of"),
        (r"\btell\s+me\s+about\b",                           0.80, "tell_about"),
        (r"\bwhat\s+(?:does|is)\s+(?:it|this|the)\b",        0.70, "what_is_it"),
        (r"\bdetails?\s+(?:of|about|for)\b",                 0.80, "details_of"),
        (r"\bmore\s+(?:about|info)\b",                       0.70, "more_about"),
        # S07_T1 fix: "I'm looking at the ProBook Max" — browsing a named product
        (r"\blooking\s+at\b",                                0.80, "looking_at"),
        # S06 fix: "I want the ArcLight LED Lamp" — definite article + named product
        (r"\bi\s+(?:want|need)\s+the\b",                     0.75, "i_want_the"),
    ],

    # ── Comparison ────────────────────────────────────────────────────────────
    Intent.COMPARE_PRODUCTS: [
        (r"\bcompare\b",                                     0.90, "compare_explicit"),
        (r"\b(?:vs|versus|v/s|v\.s\.)\b",                   0.90, "vs_pattern"),
        (r"\bwhich\s+(?:one\s+)?(?:is\s+)?better\b",        0.85, "which_better"),
        (r"\bdifference\s+between\b",                        0.90, "difference_between"),
        (r"\bwhich\s+should\s+i\s+(?:get|buy|choose)\b",    0.80, "which_should_i"),
        (r"\bor\s+the\s+\w+\b.*\bwhich\b",                  0.70, "or_which"),
    ],

    # ── Alternatives ──────────────────────────────────────────────────────────
    Intent.FIND_ALTERNATIVE: [
        (r"\balternative(?:s)?\b",                           0.90, "alternative_explicit"),
        (r"\bsomething\s+(?:else|similar|cheaper|different)\b", 0.85, "something_else"),
        (r"\bother\s+option(?:s)?\b",                        0.85, "other_options"),
        (r"\binstead\b",                                     0.80, "instead"),
        (r"\bsubstitute\b",                                  0.85, "substitute"),
        (r"\b(?:cheaper|less\s+expensive)\s+(?:option|version|model)\b", 0.85, "cheaper_option"),
        (r"\bshow\s+me\s+(?:something|something\s+(?:else|different))\b", 0.70, "show_me_something"),
    ],

    # ── Complementary / bundles ────────────────────────────────────────────────
    Intent.FIND_COMPLEMENT: [
        (r"\baccessor(?:y|ies)\b",                           0.90, "accessories"),
        (r"\bcompatible\s+(?:with|accessories)\b",           0.90, "compatible"),
        (r"\bgoes?\s+with\b",                                0.85, "goes_with"),
        (r"\bpairs?\s+well\s+with\b",                        0.85, "pairs_with"),
        (r"\bbundle\b",                                      0.80, "bundle"),
        (r"\bwhat\s+else\s+(?:do|should|can)\s+i\b",        0.80, "what_else"),
        (r"\bfrequently\s+bought\s+(?:with|together)\b",     0.90, "frequently_bought"),
    ],

    # ── Order status ──────────────────────────────────────────────────────────
    Intent.ORDER_STATUS: [
        (r"\bwhere\s+(?:is|are)\s+my\s+order\b",            0.95, "where_is_order"),
        (r"\btrack(?:ing)?\s+(?:my\s+)?order\b",            0.95, "tracking"),
        (r"\border\s+status\b",                              0.90, "order_status"),
        (r"\bmy\s+order\b",                                  0.70, "my_order"),
    ],

    # ── Product search (broadest — lowest priority, checked last) ─────────────
    Intent.PRODUCT_SEARCH: [
        (r"\bshow\s+me\b",                                   0.80, "show_me"),
        (r"\blooking\s+for\b",                               0.85, "looking_for"),
        (r"\bi\s+(?:need|want)\s+(?:a|an|some)\b",           0.80, "i_need_a"),
        (r"\bi\s+need\s+\w+",                                0.75, "i_need_noun"),
        (r"\bfind\s+(?:me\s+)?(?:a|an|some)\b",              0.80, "find_me_a"),
        (r"\bsuggest\b",                                     0.75, "suggest"),
        (r"\brecommend\b",                                    0.75, "recommend"),
        (r"\bsearch\s+for\b",                                0.80, "search_for"),
        (r"\bwhat\s+(?:laptops?|phones?|earbuds?|headphones?|watches?|smartwatches?)\b", 0.78, "what_category"),
        (r"\bany\s+good\s+\w+\b",                            0.78, "any_good_noun"),
        (r"\bdo\s+you\s+(?:have|sell)\b",                   0.70, "do_you_have_sell"),
    ],

    # ── General question (catch-all for informational queries) ────────────────
    Intent.GENERAL_QUESTION: [
        (r"\bwhat\s+is\s+your\b",                           0.80, "what_is_your"),
        (r"\bhow\s+(?:does|do|can)\b",                      0.70, "how_does"),
        (r"\bwhat(?:'s|\s+is)\s+(?:the\s+)?(?:return|warranty|delivery|shipping)\b", 0.90, "policy_question"),
        (r"\breturn\s+policy\b",                            0.90, "return_policy"),
        (r"\bwarranty\b",                                   0.80, "warranty"),
        (r"\bdelivery\b",                                   0.65, "delivery_bare"),
    ],
}

# Pre-compile all patterns for performance
_COMPILED_RULES: dict[Intent, list[tuple[re.Pattern, float, str]]] = {
    intent: [(re.compile(pat, re.IGNORECASE), conf, label) for pat, conf, label in rules]
    for intent, rules in _INTENT_RULES.items()
}


# ── Classifier ─────────────────────────────────────────────────────────────────

class IntentClassifier:
    """
    Rule-based intent classifier.

    Scores each intent by summing the confidence contributions of all
    matching patterns, then normalises and picks the winner.

    If the top score is below CONFIDENCE_THRESHOLD, or if the top two
    intents are within 0.10 of each other, returns Intent.UNCERTAIN.
    """

    def __init__(self, threshold: float = CONFIDENCE_THRESHOLD):
        self.threshold = threshold

    def classify(self, text: str) -> IntentMatch:
        """Classify intent from raw customer text."""
        text_lower = text.lower().strip()
        scores: dict[Intent, tuple[float, list[str]]] = {}

        for intent, compiled_rules in _COMPILED_RULES.items():
            total_score = 0.0
            matched: list[str] = []
            for pattern, conf, label in compiled_rules:
                if pattern.search(text_lower):
                    # Accumulate with diminishing returns — first match is full weight
                    total_score += conf * (0.5 ** len(matched))
                    matched.append(label)
            if matched:
                # Cap at 1.0
                scores[intent] = (min(total_score, 1.0), matched)

        if not scores:
            return IntentMatch(
                intent=Intent.UNCERTAIN,
                confidence=0.0,
                matched_rules=[],
                is_certain=False,
            )

        # Sort by score descending
        ranked = sorted(scores.items(), key=lambda x: -x[1][0])
        top_intent, (top_score, top_rules) = ranked[0]

        # Ambiguity check: if 2nd place is close, return uncertain
        if len(ranked) >= 2:
            second_score = ranked[1][1][0]
            if top_score - second_score < 0.10 and top_score < self.threshold + 0.10:
                return IntentMatch(
                    intent=Intent.UNCERTAIN,
                    confidence=top_score,
                    matched_rules=top_rules,
                    is_certain=False,
                )

        is_certain = top_score >= self.threshold
        return IntentMatch(
            intent=top_intent if is_certain else Intent.UNCERTAIN,
            confidence=top_score,
            matched_rules=top_rules,
            is_certain=is_certain,
        )

    def top_intents(self, text: str, n: int = 3) -> list[tuple[Intent, float]]:
        """Return the top-N intents with scores (for debugging / calibration)."""
        text_lower = text.lower().strip()
        scores: dict[Intent, float] = {}
        for intent, compiled_rules in _COMPILED_RULES.items():
            total = 0.0
            matched = 0
            for pattern, conf, _ in compiled_rules:
                if pattern.search(text_lower):
                    total += conf * (0.5 ** matched)
                    matched += 1
            if matched:
                scores[intent] = min(total, 1.0)
        ranked = sorted(scores.items(), key=lambda x: -x[1])
        return ranked[:n]
