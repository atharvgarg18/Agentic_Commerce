"""
backend/intelligence/cim_pipeline.py
Phase 2C.4 — Three-tier Commerce Intelligence Model (CIM) pipeline.

Orchestrates the confidence cascade:
  Tier 1: Deterministic rule parser  (~1ms)   — handles obvious patterns
  Tier 2: TF-IDF + LinearSVC         (<1ms)   — novel surface phrasings
  Tier 3: MiniLM ONNX + LogReg       (10-15ms)— semantic generalization
  Tier 4: LLM                        (5-110s) — complex reasoning (not here)

The pipeline is:
  1. Context-aware:  prepends [CTX:*] tokens before ML classification
  2. Fail-safe:      any tier exception → falls through to next tier
  3. Feature-flagged:via ML_INTELLIGENCE env var (default=false)
  4. Read-only:      produces only intent proposals, never mutates state

Architecture invariant:
  ML/CIM → intent proposal → policy engine → executor → Razorpay
  ML never authorizes actions; the policy engine is always the gating layer.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

# Routing tier constants (mirrored in conversation.py for logging)
TIER_RULE     = "rule"
TIER_ML2      = "ml_tier2"
TIER_ML3      = "ml_tier3"
TIER_LLM      = "llm"


# ── CIM Result ────────────────────────────────────────────────────────────────

@dataclass
class CIMParseResult:
    """
    Output of the full CIM pipeline.

    Exposes the same fields as CommerseParser.ParseResult so conversation.py
    can use them interchangeably.

    IMPORTANT: This is a READ-ONLY proposal. The executor must re-validate
    all entity requirements (product_id in DB, quantity ≤ inventory, etc.)
    independently of this result.
    """
    # Intent and confidence
    intent_value: str                    # e.g. "add_to_cart"
    confidence: float                    # 0.0–1.0
    is_certain: bool                     # confidence ≥ threshold
    can_handle_locally: bool             # safe for local execution?

    # Entities (from rule parser, always — ML does not extract entities)
    entities: object                     # Entities dataclass from entities.py

    # Provenance
    tier_used: str                       # TIER_RULE | TIER_ML2 | TIER_ML3
    tier_latencies: dict = field(default_factory=dict)  # {tier: ms}

    # Allow read via .intent.value for compatibility with Phase 2B router
    @property
    def intent(self):
        from backend.intelligence.intent import Intent
        try:
            return Intent(self.intent_value)
        except ValueError:
            return Intent.UNCERTAIN


# ── Thresholds ────────────────────────────────────────────────────────────────

# Tier 1: if rules return conf ≥ this → skip ML entirely
TIER1_HIGH = 0.88

# Tier 2: if light ML returns conf ≥ this → use result
TIER2_HIGH = 0.82

# Tier 3: if semantic ML returns conf ≥ this → use result
TIER3_HIGH = 0.75

# For MUTATING intents (add/remove/checkout) — require higher combined confidence
MUTATION_THRESHOLD = 0.87

# These intents always route to LLM regardless of ML confidence
# (Negotiation and discount require natural-language reasoning + policy enforcement)
ALWAYS_LLM_INTENTS = frozenset({"negotiation", "discount_request"})

# Locally-handleable intents (must match parser._LOCALLY_HANDLEABLE keys)
LOCALLY_HANDLEABLE = frozenset({
    "add_to_cart",
    "remove_from_cart",
    "checkout",
    "check_availability",
    "product_search",
    "find_alternative",
    "find_complement",
})

MUTATING_INTENTS = frozenset({"add_to_cart", "remove_from_cart", "checkout"})


# ── CIM Pipeline ──────────────────────────────────────────────────────────────

class CIMPipeline:
    """
    Three-tier intent classification cascade.

    Usage:
        pipeline = CIMPipeline(
            rule_parser=CommerceParser(),
            ml_classifier=MLIntentClassifier(...),     # optional
            semantic_classifier=SemanticIntentClassifier(...)  # optional
        )
        result = pipeline.parse(message_text, ctx=conv_ctx)
    """

    def __init__(
        self,
        rule_parser,
        ml_classifier=None,
        semantic_classifier=None,
    ):
        self._rules    = rule_parser
        self._ml       = ml_classifier        # Tier 2 (TF-IDF + SVC)
        self._semantic = semantic_classifier  # Tier 3 (MiniLM ONNX)

    def parse(self, text: str, ctx=None) -> CIMParseResult:
        """
        Run the full cascade and return a CIMParseResult.

        ctx: ConversationContext (Phase 2B) — used for context tokens and
             entity resolution. Never mutated here.

        Always returns a result, even if all tiers fail — falls back to
        UNCERTAIN with can_handle_locally=False (routes to LLM).
        """
        tier_latencies: dict[str, float] = {}

        # ── Tier 1: Deterministic rule parser ─────────────────────────────
        t0 = time.perf_counter()
        rule_result = self._rules.parse(text)
        tier_latencies[TIER_RULE] = round((time.perf_counter() - t0) * 1000, 3)

        rule_intent = rule_result.intent.value
        rule_conf   = rule_result.confidence

        logger.debug(
            "CIM Tier1: intent=%s conf=%.2f latency=%.2fms",
            rule_intent, rule_conf, tier_latencies[TIER_RULE],
        )

        # If rule parser is highly confident → accept immediately (skip ML)
        if rule_conf >= TIER1_HIGH:
            return self._make_result(
                intent_value=rule_intent,
                confidence=rule_conf,
                entities=rule_result.entities,
                tier=TIER_RULE,
                tier_latencies=tier_latencies,
            )

        # ── Tier 2: Lightweight ML ─────────────────────────────────────────
        if self._ml and getattr(self._ml, "is_loaded", False):
            try:
                t0 = time.perf_counter()
                ml_result = self._ml.classify(text, ctx=ctx)
                tier_latencies[TIER_ML2] = round((time.perf_counter() - t0) * 1000, 3)

                if ml_result and ml_result.confidence >= TIER2_HIGH:
                    # ML is confident: use ML intent but RULE entities
                    logger.debug(
                        "CIM Tier2: intent=%s conf=%.2f latency=%.2fms",
                        ml_result.intent_value, ml_result.confidence, tier_latencies[TIER_ML2],
                    )
                    return self._make_result(
                        intent_value=ml_result.intent_value,
                        confidence=ml_result.confidence,
                        entities=rule_result.entities,
                        tier=TIER_ML2,
                        tier_latencies=tier_latencies,
                    )
            except Exception as exc:
                logger.error("CIM Tier2 error: %s — falling through", exc)

        # ── Tier 3: Semantic ML ────────────────────────────────────────────
        if self._semantic and getattr(self._semantic, "is_loaded", False):
            try:
                t0 = time.perf_counter()
                sem_result = self._semantic.classify(text)
                tier_latencies[TIER_ML3] = round((time.perf_counter() - t0) * 1000, 3)

                if sem_result and sem_result.confidence >= TIER3_HIGH:
                    logger.debug(
                        "CIM Tier3: intent=%s conf=%.2f latency=%.2fms",
                        sem_result.intent_value, sem_result.confidence, tier_latencies[TIER_ML3],
                    )
                    return self._make_result(
                        intent_value=sem_result.intent_value,
                        confidence=sem_result.confidence,
                        entities=rule_result.entities,
                        tier=TIER_ML3,
                        tier_latencies=tier_latencies,
                    )
            except Exception as exc:
                logger.error("CIM Tier3 error: %s — falling through", exc)

        # ── Fallback: use rule result (may be UNCERTAIN → routes to LLM) ──
        logger.debug(
            "CIM fallback to rules: intent=%s conf=%.2f",
            rule_intent, rule_conf,
        )
        return self._make_result(
            intent_value=rule_intent,
            confidence=rule_conf,
            entities=rule_result.entities,
            tier=TIER_RULE,
            tier_latencies=tier_latencies,
        )

    def _make_result(
        self,
        intent_value: str,
        confidence: float,
        entities,
        tier: str,
        tier_latencies: dict,
    ) -> CIMParseResult:
        """Construct a CIMParseResult with safety-gated can_handle_locally."""
        # Never allow direct local execution for ALWAYS_LLM intents
        if intent_value in ALWAYS_LLM_INTENTS:
            return CIMParseResult(
                intent_value=intent_value,
                confidence=confidence,
                is_certain=False,           # Forces LLM path in router
                can_handle_locally=False,
                entities=entities,
                tier_used=tier,
                tier_latencies=tier_latencies,
            )

        # For mutation intents, require higher confidence
        if intent_value in MUTATING_INTENTS:
            safe_conf = confidence >= MUTATION_THRESHOLD
        else:
            safe_conf = confidence >= TIER3_HIGH  # conservative baseline

        can_handle = (
            intent_value in LOCALLY_HANDLEABLE
            and safe_conf
        )

        return CIMParseResult(
            intent_value=intent_value,
            confidence=confidence,
            is_certain=safe_conf,
            can_handle_locally=can_handle,
            entities=entities,
            tier_used=tier,
            tier_latencies=tier_latencies,
        )

    def load_catalog(self, catalog: list[tuple[str, int]]) -> None:
        """Delegate catalog loading to rule parser (for entity extraction)."""
        if hasattr(self._rules, "load_catalog"):
            self._rules.load_catalog(catalog)
