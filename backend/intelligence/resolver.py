"""
Reference Resolver — Phase 2B
backend/intelligence/resolver.py

Resolves pronoun and partial product references from conversation context.

Given a message with no explicit product_id (e.g. "add it", "the cheaper one",
"remove that"), looks up the ConversationContext to determine which product
the user is referring to.

Always conservative: returns None (ambiguous) rather than guessing wrong.
Ambiguous references route to CLARIFY, not to a wrong product.
"""
from __future__ import annotations

import re
from typing import Optional

from backend.intelligence.context import ConversationContext

# Patterns that indicate a pronoun/implicit reference (no explicit product named)
_PRONOUN_PATTERNS = [
    re.compile(r"\b(it|that|this|those|the one|that one|this one|the item|the product)\b", re.I),
    re.compile(r"\b(add it|remove it|buy it|get it|take it)\b", re.I),
    re.compile(r"\b(cheaper one|expensive one|other one|second one|first one)\b", re.I),
]

# "the cheaper/pricier/better one" — relative comparison references
_RELATIVE_PATTERNS = [
    re.compile(r"\bthe cheaper\b", re.I),
    re.compile(r"\bthe (more expensive|pricier|premium)\b", re.I),
    re.compile(r"\bthe better\b", re.I),
    re.compile(r"\bthe (other|alternative)\b", re.I),
]


class ReferenceResolver:
    """
    Stateless resolver that uses ConversationContext to resolve implicit references.

    Resolution priority:
      1. selected_product_id (most recently focused product)
      2. last_mentioned_products[0] (most recent mention if exactly one)
      3. active_negotiation.product_id (if mid-negotiation)
      4. None → ambiguous (route to CLARIFY or LLM)
    """

    def has_pronoun_reference(self, text: str) -> bool:
        """Return True if the message contains a pronoun/implicit product reference."""
        for pat in _PRONOUN_PATTERNS:
            if pat.search(text):
                return True
        return False

    def resolve(self, text: str, ctx: ConversationContext) -> tuple[Optional[int], str]:
        """
        Try to resolve a pronoun reference to a product_id.

        Returns:
          (product_id, source) where source is one of:
            "selected"    — from selected_product_id
            "last_mention" — from last_mentioned_products
            "negotiation"  — from active_negotiation
            "ambiguous"    — multiple candidates, cannot resolve (product_id=None)
            "no_context"   — no products in context at all (product_id=None)
            "no_pronoun"   — text has no pronoun reference (product_id=None, not an error)
        """
        if not self.has_pronoun_reference(text):
            return None, "no_pronoun"

        candidates = ctx.resolve_pronoun_candidates()

        if not candidates:
            return None, "no_context"

        if len(candidates) == 1:
            pid = candidates[0]
            if pid == ctx.selected_product_id:
                return pid, "selected"
            return pid, "last_mention"

        # Multiple candidates — check if selected_product is unambiguous
        if ctx.selected_product_id is not None:
            return ctx.selected_product_id, "selected"

        # Active negotiation provides a strong signal
        neg = ctx.active_negotiation
        if neg and neg.product_id in candidates:
            return neg.product_id, "negotiation"

        # Genuinely ambiguous
        return None, "ambiguous"

    def resolve_relative(self, text: str, ctx: ConversationContext,
                         search_results: Optional[list[dict]] = None) -> tuple[Optional[int], str]:
        """
        Resolve relative references like "the cheaper one" against recent search results.

        search_results: list of {id, price, name, ...} dicts from last search
        Returns (product_id, source) same as resolve().
        """
        if not any(pat.search(text) for pat in _RELATIVE_PATTERNS):
            return None, "no_relative"

        candidates = search_results or []
        if not candidates:
            # Try from context
            ids = ctx.last_search_results
            if not ids:
                return None, "no_context"
            # Cannot price-sort without prices — fall through
            return None, "ambiguous"

        # Sort by price for "cheaper/more expensive" resolution
        by_price = sorted(candidates, key=lambda p: p.get("price", 0))

        if re.search(r"\bthe cheaper\b", text, re.I) and len(by_price) >= 2:
            return by_price[0]["id"], "relative_cheaper"
        if re.search(r"\bthe (more expensive|pricier|premium)\b", text, re.I) and len(by_price) >= 2:
            return by_price[-1]["id"], "relative_expensive"

        return None, "ambiguous"


# Singleton
_resolver: Optional[ReferenceResolver] = None


def get_resolver() -> ReferenceResolver:
    global _resolver
    if _resolver is None:
        _resolver = ReferenceResolver()
    return _resolver
