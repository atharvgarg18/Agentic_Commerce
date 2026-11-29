"""
Conversation Context Layer — Phase 2B
backend/intelligence/context.py

Tracks per-session state that the stateless parser cannot see:
  - which products were recently mentioned / returned in search results
  - what the last intent was (enables "What about 15%?" → NEGOTIATION re-classification)
  - active negotiation state (product, last offered price, turn count)

Storage: in-memory dict keyed by session_id, reconstructed from DB on cold start.
TTL: sessions expire naturally; no explicit cleanup needed for demo scale.

This module has NO DB writes. It only reads ConversationMessage rows to reconstruct
state, and updates in-memory state during a turn. Persistence is through the existing
ConversationMessage audit trail — NOT through a new DB table.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from backend.intelligence.intent import Intent

logger = logging.getLogger(__name__)

# ── NegotiationState ──────────────────────────────────────────────────────────

@dataclass
class NegotiationState:
    """
    Authoritative record of an active negotiation for one product.

    Updated after every calculate_offer call.
    The LLM receives a sanitized summary of this state — NOT the raw policy fields.

    Internal-only fields (never sent to LLM or frontend):
      - policy_max_percent  (stripped in llm_context_builder)
    """
    product_id: int
    product_name: str
    regular_price: float                    # from DB — never changes mid-negotiation

    # Offer history (agent side)
    last_offered_price: Optional[float] = None    # absolute price (e.g. 6399.0)
    last_offered_percent: Optional[float] = None  # discount % (e.g. 8.57)
    best_offered_price: Optional[float] = None    # lowest price ever offered this session

    # Customer side
    customer_requested_price: Optional[float] = None
    customer_requested_percent: Optional[float] = None

    turns: int = 0
    status: str = "active"   # "active" | "accepted" | "declined" | "abandoned"
    last_updated: datetime = field(default_factory=datetime.utcnow)

    def update_offer(self, offered_price: float, offered_percent: float,
                     customer_requested_price: Optional[float] = None,
                     customer_requested_percent: Optional[float] = None) -> None:
        """Record a new authoritative offer from calculate_offer()."""
        self.last_offered_price   = offered_price
        self.last_offered_percent = offered_percent
        if self.best_offered_price is None or offered_price < self.best_offered_price:
            self.best_offered_price = offered_price
        if customer_requested_price is not None:
            self.customer_requested_price = customer_requested_price
        if customer_requested_percent is not None:
            self.customer_requested_percent = customer_requested_percent
        self.turns += 1
        self.last_updated = datetime.utcnow()

    def mark_accepted(self) -> None:
        self.status = "accepted"
        self.last_updated = datetime.utcnow()

    def mark_declined(self) -> None:
        self.status = "declined"
        self.last_updated = datetime.utcnow()

    def to_llm_summary(self) -> str:
        """
        Compact system-message-safe summary for LLM context injection.
        Does NOT include policy_max or merchant ceiling.
        """
        lines = [
            f"[NEGOTIATION CONTEXT]",
            f"Product: {self.product_name} (regular price: ₹{self.regular_price:,.0f})",
        ]
        if self.last_offered_price is not None:
            lines.append(
                f"Previously offered price: ₹{self.last_offered_price:,.0f} "
                f"— this offer is still valid if the customer accepts it."
            )
        if self.best_offered_price and self.best_offered_price != self.last_offered_price:
            lines.append(f"Best price ever offered this session: ₹{self.best_offered_price:,.0f}")
        if self.customer_requested_price is not None:
            lines.append(f"Customer's latest request: ₹{self.customer_requested_price:,.0f}")
        lines.append(
            "If the current request is declined by the pricing system, "
            "respond with the previously offered price — NOT the regular price."
        )
        lines.append(f"Negotiation turns so far: {self.turns}")
        return "\n".join(lines)


# ── ConversationContext ───────────────────────────────────────────────────────

@dataclass
class ConversationContext:
    """
    Full per-session conversation context.

    Tracks products, intent history, and negotiation state.
    Used by the router to make context-aware routing decisions and by
    llm_context_builder to inject relevant context into LLM prompts.
    """
    session_id: int

    # ── Product tracking ──────────────────────────────────────────────────────
    # Most recently mentioned product IDs (most recent first, max 5)
    last_mentioned_products: list[int] = field(default_factory=list)
    # Products returned in the last search result
    last_search_results: list[int] = field(default_factory=list)
    # The one product currently "in focus" (last explicitly named or searched)
    selected_product_id: Optional[int] = None
    selected_product_name: Optional[str] = None

    # ── Intent tracking ───────────────────────────────────────────────────────
    last_intent: Optional[Intent] = None
    last_confident_intent: Optional[Intent] = None   # last turn where is_certain=True
    turn_count: int = 0

    # ── Negotiation ───────────────────────────────────────────────────────────
    # Keyed by product_id so multi-product sessions don't mix up negotiations
    negotiation_states: dict[int, NegotiationState] = field(default_factory=dict)

    # ── Timestamps ────────────────────────────────────────────────────────────
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_updated: datetime = field(default_factory=datetime.utcnow)

    # ── Convenience properties ────────────────────────────────────────────────

    @property
    def active_negotiation(self) -> Optional[NegotiationState]:
        """Return the most recently active NegotiationState, if any."""
        active = [
            ns for ns in self.negotiation_states.values()
            if ns.status == "active"
        ]
        if not active:
            return None
        return max(active, key=lambda ns: ns.last_updated)

    @property
    def is_negotiating(self) -> bool:
        return self.active_negotiation is not None

    # ── Mutators ──────────────────────────────────────────────────────────────

    def record_intent(self, intent: Intent, is_certain: bool) -> None:
        self.last_intent = intent
        if is_certain:
            self.last_confident_intent = intent
        self.turn_count += 1
        self.last_updated = datetime.utcnow()

    def record_product_mention(self, product_id: int,
                               product_name: Optional[str] = None) -> None:
        """Call when a product is explicitly mentioned or focused."""
        if product_id in self.last_mentioned_products:
            self.last_mentioned_products.remove(product_id)
        self.last_mentioned_products.insert(0, product_id)
        self.last_mentioned_products = self.last_mentioned_products[:5]
        self.selected_product_id = product_id
        if product_name:
            self.selected_product_name = product_name
        self.last_updated = datetime.utcnow()

    def record_search_results(self, product_ids: list[int]) -> None:
        """Call when a search returns results."""
        self.last_search_results = product_ids[:8]
        # Also add to mentioned products
        for pid in product_ids[:3]:
            self.record_product_mention(pid)
        self.last_updated = datetime.utcnow()

    def start_or_update_negotiation(self, product_id: int, product_name: str,
                                    regular_price: float) -> NegotiationState:
        """Return existing NegotiationState for product or create a new one."""
        if product_id not in self.negotiation_states:
            self.negotiation_states[product_id] = NegotiationState(
                product_id=product_id,
                product_name=product_name,
                regular_price=regular_price,
            )
        ns = self.negotiation_states[product_id]
        ns.status = "active"
        self.last_updated = datetime.utcnow()
        return ns

    def resolve_pronoun(self) -> Optional[int]:
        """
        Try to resolve a pronoun reference ("it", "that one", "this") to a product_id.

        Returns:
          - The product_id if exactly one unambiguous candidate exists
          - None if zero or multiple candidates (caller routes to CLARIFY or LLM)
        """
        # Priority: selected_product > most recent mention > active negotiation product
        if self.selected_product_id is not None:
            return self.selected_product_id
        if len(self.last_mentioned_products) == 1:
            return self.last_mentioned_products[0]
        if self.active_negotiation:
            return self.active_negotiation.product_id
        return None  # ambiguous — caller handles

    def resolve_pronoun_candidates(self) -> list[int]:
        """Return all plausible candidates (for CLARIFY routing)."""
        seen = set()
        candidates = []
        for pid in ([self.selected_product_id] if self.selected_product_id else []) + self.last_mentioned_products:
            if pid is not None and pid not in seen:
                seen.add(pid)
                candidates.append(pid)
        return candidates


# ── In-memory store ───────────────────────────────────────────────────────────

_context_store: dict[int, ConversationContext] = {}
_CONTEXT_TTL_MINUTES = 60


def get_context(session_id: int) -> ConversationContext:
    """
    Get or create ConversationContext for a session.
    This is a pure in-memory lookup — no DB access.
    """
    if session_id not in _context_store:
        _context_store[session_id] = ConversationContext(session_id=session_id)
    ctx = _context_store[session_id]
    return ctx


def evict_stale_contexts() -> None:
    """Remove contexts inactive for > TTL. Call periodically or on startup."""
    cutoff = datetime.utcnow() - timedelta(minutes=_CONTEXT_TTL_MINUTES)
    stale = [sid for sid, ctx in _context_store.items()
             if ctx.last_updated < cutoff]
    for sid in stale:
        del _context_store[sid]
    if stale:
        logger.debug("Evicted %d stale conversation contexts", len(stale))
