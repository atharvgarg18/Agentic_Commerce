"""
Commerce Intelligence Layer — Combined Parser
backend/intelligence/parser.py

Combines IntentClassifier + EntityExtractor into one pipeline call.
This is the primary interface for Phase B.

Produces a ParseResult that describes:
- What the user wants (intent)
- What they're talking about (entities)
- How confident we are (confidence)
- Whether to handle locally or fall back to LLM
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

from backend.intelligence.intent import IntentClassifier, Intent, IntentMatch, CONFIDENCE_THRESHOLD
from backend.intelligence.entities import EntityExtractor, Entities


@dataclass
class ParseResult:
    """
    Full parse result for a customer message.

    Fields:
        intent:       Classified intent (or UNCERTAIN)
        entities:     Extracted commerce entities
        confidence:   Float 0–1 from intent classifier
        is_certain:   True if confidence >= threshold AND intent != UNCERTAIN
        can_handle_locally: True if we can respond without LLM (certain + enough context)
        matched_rules: Which intent rules fired (for debugging)
        parse_ms:     Time taken to parse in milliseconds
        reasoning:    Human-readable explanation of routing decision
    """
    intent: Intent
    entities: Entities
    confidence: float
    is_certain: bool
    can_handle_locally: bool
    matched_rules: list[str] = field(default_factory=list)
    parse_ms: float = 0.0
    reasoning: str = ""

    def to_dict(self) -> dict:
        return {
            "intent": self.intent.value,
            "entities": self.entities.to_dict(),
            "confidence": round(self.confidence, 3),
            "is_certain": self.is_certain,
            "can_handle_locally": self.can_handle_locally,
            "matched_rules": self.matched_rules,
            "parse_ms": round(self.parse_ms, 3),
            "reasoning": self.reasoning,
        }


# ── Local handling rules ───────────────────────────────────────────────────────
# Defines whether a given (intent, entities) combination is fully handleable
# without LLM. These are conservative — when in doubt, use LLM.

_LOCALLY_HANDLEABLE: dict[Intent, list[str]] = {
    # Always locally handleable when intent is certain
    Intent.ADD_TO_CART:         ["requires: product_id or product_name"],
    Intent.REMOVE_FROM_CART:    ["requires: product_id or product_name"],
    Intent.CHECKOUT:            ["requires: no entities"],
    Intent.CHECK_AVAILABILITY:  ["requires: product_id or product_name"],

    # Locally handleable with constraints — needs at least one filter
    Intent.PRODUCT_SEARCH:      ["requires: category or price_max or brand or use_cases"],
    Intent.FIND_ALTERNATIVE:    ["requires: product_id or product_name"],
    Intent.FIND_COMPLEMENT:     ["requires: product_id or product_name"],

    # Product details — locally handleable when product resolves to a known ID.
    # Returns a structured spec reply from the DB. No LLM needed.
    Intent.PRODUCT_DETAILS:     ["requires: product_id or product_name"],

    # Locally handleable for math; LLM still needed for phrasing (Phase H)
    Intent.DISCOUNT_REQUEST:    ["requires: discount_percent or product_id"],

    # Always needs LLM (too conversational / no structured local answer)
    # Intent.COMPARE_PRODUCTS — needs LLM for narrative
    # Intent.NEGOTIATION — needs LLM
    # Intent.GENERAL_QUESTION — needs LLM
    # Intent.ORDER_STATUS — needs LLM
    # Intent.UNCERTAIN — always LLM
}


def _can_handle_locally(intent: Intent, entities: Entities) -> tuple[bool, str]:
    """
    Determine whether a (intent, entities) pair can be handled locally.
    Returns (can_handle, reasoning_string).
    """
    if intent not in _LOCALLY_HANDLEABLE:
        return False, f"{intent.value} requires LLM for conversational response"

    # Check specific entity requirements per intent
    if intent == Intent.ADD_TO_CART:
        if not (entities.product_id or entities.product_name):
            return False, "add_to_cart: product not identified — need LLM to interpret reference"
        return True, "add_to_cart: product identified, direct cart add possible"

    if intent == Intent.REMOVE_FROM_CART:
        if not (entities.product_id or entities.product_name):
            return False, "remove_from_cart: product not identified — need LLM"
        return True, "remove_from_cart: product identified, direct cart remove possible"

    if intent == Intent.CHECKOUT:
        return True, "checkout: explicit payment intent, no entity needed"

    if intent == Intent.CHECK_AVAILABILITY:
        if not (entities.product_id or entities.product_name):
            return False, "check_availability: product not identified — need LLM"
        return True, "check_availability: product identified, direct DB lookup possible"

    if intent == Intent.PRODUCT_SEARCH:
        has_constraint = any([
            entities.category, entities.price_max is not None,
            entities.price_min is not None, entities.brand,
            entities.use_cases, entities.ram_gb is not None,
            entities.storage_gb is not None,
        ])
        if not has_constraint:
            return False, "product_search: no extractable constraints — need LLM to interpret open-ended query"
        return True, f"product_search: structured constraints found ({', '.join(entities.to_dict().keys())})"

    if intent == Intent.FIND_ALTERNATIVE:
        if not (entities.product_id or entities.product_name):
            return False, "find_alternative: no reference product — need LLM"
        return True, "find_alternative: reference product identified, deterministic alternatives lookup"

    if intent == Intent.FIND_COMPLEMENT:
        if not (entities.product_id or entities.product_name):
            return False, "find_complement: no anchor product — need LLM"
        return True, "find_complement: anchor product identified, deterministic bundle lookup"

    if intent == Intent.DISCOUNT_REQUEST:
        # Can compute the discount locally, but still need LLM for natural negotiation phrasing
        # Phase H will handle this — for now flag as partially local
        return False, "discount_request: computation local but negotiation phrasing needs LLM (Phase H)"

    if intent == Intent.PRODUCT_DETAILS:
        if not (entities.product_id or entities.product_name):
            return False, "product_details: product not identified — need LLM"
        return True, "product_details: product identified, direct DB spec card possible"

    return False, f"{intent.value}: not yet in local handling map"


# ── Parser ─────────────────────────────────────────────────────────────────────

class CommerceParser:
    """
    Phase B deterministic commerce parser.

    Usage:
        parser = CommerceParser()
        result = parser.parse("show me laptops under 70k")
        # result.intent == Intent.PRODUCT_SEARCH
        # result.entities.category == "Laptops"
        # result.entities.price_max == 70000.0
        # result.can_handle_locally == True

    For product name resolution, inject known products after catalog load:
        parser.load_catalog([(name, id), ...])
    """

    def __init__(self, confidence_threshold: float = CONFIDENCE_THRESHOLD):
        self._classifier = IntentClassifier(threshold=confidence_threshold)
        self._extractor = EntityExtractor()

    def load_catalog(self, products: list[tuple[str, int]]) -> None:
        """Load known (product_name, product_id) pairs for name resolution."""
        self._extractor.load_products(products)

    def parse(self, text: str) -> ParseResult:
        """
        Full parse pipeline: intent classification + entity extraction.
        Returns a ParseResult in <1ms (typically 0.05–0.5ms).
        """
        t0 = time.perf_counter()

        # 1. Classify intent
        intent_match: IntentMatch = self._classifier.classify(text)

        # 2. Extract entities (always — even for UNCERTAIN, entities are useful for LLM context)
        entities: Entities = self._extractor.extract(text)

        # 3. Determine if locally handleable
        can_handle, reasoning = _can_handle_locally(intent_match.intent, entities)

        # If intent is uncertain, never handle locally
        if not intent_match.is_certain:
            can_handle = False
            reasoning = f"intent uncertain (conf={intent_match.confidence:.2f}) — LLM fallback"

        parse_ms = (time.perf_counter() - t0) * 1000

        return ParseResult(
            intent=intent_match.intent,
            entities=entities,
            confidence=intent_match.confidence,
            is_certain=intent_match.is_certain,
            can_handle_locally=can_handle,
            matched_rules=intent_match.matched_rules,
            parse_ms=parse_ms,
            reasoning=reasoning,
        )

    def parse_batch(self, texts: list[str]) -> list[ParseResult]:
        """Parse multiple messages. Useful for benchmarking."""
        return [self.parse(t) for t in texts]
