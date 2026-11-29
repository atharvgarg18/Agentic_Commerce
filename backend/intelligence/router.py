"""
Commerce Router — Phase 2B
backend/intelligence/router.py

Three-tier routing decision:

  HIGH_LOCAL  — deterministic, no context needed, execute locally
  LOW_LLM     — needs LLM for phrasing, negotiation, or complex reasoning
  CLARIFY     — need more info from the user before acting
  DO_NOTHING  — valid acknowledgement turn, no action needed

Used by conversation.py BEFORE calling execute_locally() or run_commerce_turn()
to determine whether a CLARIFY or DO_NOTHING response is more appropriate than
hitting the LLM.

Key decisions made here:
  1. "What about X%?" with no product in context → CLARIFY (not LLM)
  2. "Add it" with no product in context → CLARIFY (not LLM)
  3. "Ok" / "Thanks" / "Sure" with no actionable content → DO_NOTHING
  4. NEGOTIATION with product in context → LOW_LLM (enrich with NegotiationState)
  5. Everything else → pass through to existing routing
"""
from __future__ import annotations

import re
import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from backend.intelligence.intent import Intent
from backend.intelligence.parser import ParseResult
from backend.intelligence.context import ConversationContext

logger = logging.getLogger(__name__)


class Routing(str, Enum):
    HIGH_LOCAL = "HIGH_LOCAL"    # → execute_locally()
    LOW_LLM    = "LOW_LLM"      # → run_commerce_turn()
    CLARIFY    = "CLARIFY"      # → response_templates.clarify_*()
    DO_NOTHING = "DO_NOTHING"   # → response_templates.do_nothing_reply()


@dataclass
class RoutingDecision:
    routing:       Routing
    reason:        str
    clarify_type:  Optional[str] = None    # "no_product" | "which_product" | "discount_no_product"
    product_candidates: list[dict] = None  # for "which_product" clarify


# Patterns indicating a socially-empty / pure acknowledgement turn
_DO_NOTHING_PATTERNS = [
    re.compile(r"^(ok|okay|k|got it|sure|alright|noted|thanks?|thank you|cool|great|perfect|nice|awesome|sounds good|understood)\.?!?$", re.I),
    re.compile(r"^(hmm+|hm|oh|ah|uhh?)\.?$", re.I),
    re.compile(r"^(yes|yeah|yep|yup|no|nope)\.?$", re.I),  # bare yes/no with no other content
]

# Pronoun words that indicate an implicit product reference
_PRONOUNS = re.compile(r"\b(it|that|this|those|the one|that one|this one)\b", re.I)


def decide_routing(
    parse_result: ParseResult,
    ctx: ConversationContext,
    user_message: str,
) -> RoutingDecision:
    """
    Determine the routing tier for the current turn.

    Called after the parser has run. Uses the ConversationContext to resolve
    ambiguity and avoid hitting the LLM for trivially structured responses.

    Returns a RoutingDecision that conversation.py uses to dispatch.
    """
    intent     = parse_result.intent
    entities   = parse_result.entities
    confidence = parse_result.confidence
    text       = user_message.strip()

    # ── 1. DO_NOTHING — pure social/acknowledgement turns ─────────────────────
    for pat in _DO_NOTHING_PATTERNS:
        if pat.match(text):
            # Exception: "yes" / "ok" etc. might be a purchase confirmation
            # if there's an active negotiation or recent add-to-cart suggestion.
            if ctx.is_negotiating or ctx.last_intent in {Intent.ADD_TO_CART, Intent.NEGOTIATION, Intent.DISCOUNT_REQUEST}:
                # Could be acceptance of an offer — let the LLM handle it
                return RoutingDecision(Routing.LOW_LLM, "potential_offer_acceptance")
            return RoutingDecision(Routing.DO_NOTHING, "acknowledgement_turn")

    # ── 2. Resolve implicit product references ────────────────────────────────
    has_pronoun = bool(_PRONOUNS.search(text))
    resolved_product_id = entities.product_id

    if has_pronoun and resolved_product_id is None:
        # Try context resolution
        resolved = ctx.resolve_pronoun()
        if resolved is not None:
            # Inject resolved product_id into entities for downstream use
            entities.product_id = resolved
            resolved_product_id = resolved
            logger.debug("Pronoun resolved to product_id=%d from context", resolved)
        else:
            candidates = ctx.resolve_pronoun_candidates()
            if not candidates:
                # Zero context — must clarify
                if intent in {Intent.ADD_TO_CART, Intent.REMOVE_FROM_CART, Intent.CHECK_AVAILABILITY}:
                    return RoutingDecision(
                        Routing.CLARIFY, "pronoun_no_context",
                        clarify_type="no_product",
                    )
            else:
                # Multiple candidates — ambiguous
                return RoutingDecision(
                    Routing.CLARIFY, "pronoun_ambiguous",
                    clarify_type="which_product",
                    product_candidates=[{"id": pid} for pid in candidates[:3]],
                )

    # ── 3. NEGOTIATION / DISCOUNT_REQUEST without a product ───────────────────
    if intent in {Intent.NEGOTIATION, Intent.DISCOUNT_REQUEST}:
        if resolved_product_id is None:
            # If no product explicitly in message or pronoun, check if conversation focus has one
            focus_product = ctx.resolve_pronoun()
            if focus_product is not None:
                resolved_product_id = focus_product
                entities.product_id = focus_product

        if resolved_product_id is None and not ctx.is_negotiating:
            # "What about 15%?" with no product — ambiguous request
            return RoutingDecision(
                Routing.CLARIFY, "discount_no_product",
                clarify_type="discount_no_product",
            )
        # Has product context or active negotiation → LLM with injected context
        return RoutingDecision(Routing.LOW_LLM, "negotiation_needs_llm")


    # ── 4. UNCERTAIN with very low confidence → LLM ───────────────────────────
    if intent == Intent.UNCERTAIN or confidence < 0.50:
        return RoutingDecision(Routing.LOW_LLM, "uncertain_intent")

    # ── 5. Locally handleable → HIGH_LOCAL ────────────────────────────────────
    if parse_result.can_handle_locally:
        return RoutingDecision(Routing.HIGH_LOCAL, "deterministic_local")

    # ── 6. Everything else → LLM ──────────────────────────────────────────────
    return RoutingDecision(Routing.LOW_LLM, "llm_required")
