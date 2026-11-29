"""
backend/intelligence/ml_classifier.py
Phase 2C.2 — Tier 2: TF-IDF + LinearSVC intent classifier.

A lightweight, CPU-friendly ML classifier that handles natural-language
phrasings the rule parser misses:
  "I'll grab the SonicPods"
  "gimme the FitPulse"
  "can you find me something cheaper"

Uses context feature tokens prepended to text so the model understands
conversational state (e.g., "[CTX:NEG]" for negotiation context).

The classifier NEVER:
  - Mutates database state
  - Calls commerce tools
  - Reveals internal policy fields
  - Bypasses the policy engine

It only produces: (intent, confidence) proposals.
All commerce mutations are validated by execute_locally() + policy engine.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


# ── Result type ────────────────────────────────────────────────────────────────

@dataclass
class MLClassificationResult:
    """
    Read-only output from the ML classifier.
    Cannot trigger any action directly — it is a proposal only.
    """
    intent_value: str          # e.g. "add_to_cart"
    confidence: float          # 0.0–1.0 calibrated probability
    method: str                # "ml_tier2"
    latency_ms: float          # inference time in milliseconds
    all_probs: dict            # {intent: prob} for debugging


# ── Context feature builder ────────────────────────────────────────────────────

def build_context_input(text: str, ctx=None) -> str:
    """
    Prepend context feature tokens to text for ML input.

    Context tokens allow the classifier to be context-aware without
    receiving sensitive conversation history:
      [CTX:NEG]           — active negotiation underway
      [CTX:add_to_cart]   — previous intent was add_to_cart
      [CTX:HAS_OFFER]     — a price offer has been made this session
      [CTX:HAS_PRODUCT]   — a product is in conversational focus
      [CTX:SELECTED]      — a specific product was selected/confirmed

    Example:
      "[CTX:NEG] [CTX:HAS_OFFER] [CTX:HAS_PRODUCT] what about 6299?"
      → classified as NEGOTIATION (not UNCERTAIN) because context signals
        that this is a counter-offer in an active negotiation
    """
    if ctx is None:
        return text.lower().strip()

    tokens = []
    try:
        if getattr(ctx, "is_negotiating", False):
            tokens.append("[CTX:NEG]")
        if getattr(ctx, "last_intent", None):
            tokens.append(f"[CTX:{ctx.last_intent.value}]")
        if getattr(ctx, "active_negotiation", None):
            tokens.append("[CTX:HAS_OFFER]")
        if getattr(ctx, "last_mentioned_products", []):
            tokens.append("[CTX:HAS_PRODUCT]")
        if getattr(ctx, "selected_product_id", None):
            tokens.append("[CTX:SELECTED]")
    except Exception:
        pass  # Any context error → treat as no context

    prefix = " ".join(tokens)
    normalized = text.lower().strip()
    return (prefix + " " + normalized).strip() if prefix else normalized


# ── ML Classifier ──────────────────────────────────────────────────────────────

class MLIntentClassifier:
    """
    TF-IDF (word + char n-gram) + LinearSVC with Platt scaling.

    Loaded from a pre-trained .pkl at startup.
    Falls back gracefully if the model file is missing or corrupt:
      is_loaded == False → CIMPipeline skips this tier.
    """

    def __init__(self):
        self._pipeline = None
        self._classes: list[str] = []
        self._model_path: Optional[str] = None

    def load(self, model_path: str) -> bool:
        """
        Load the trained pipeline from a joblib pickle.
        Returns True on success, False on any failure.
        """
        try:
            import joblib
            path = Path(model_path)
            if not path.exists():
                logger.warning("Tier 2 model not found: %s — tier disabled", model_path)
                return False
            self._pipeline = joblib.load(path)
            self._classes = list(self._pipeline.classes_)
            self._model_path = str(path)
            logger.info("Tier 2 ML classifier loaded from %s (%d classes)",
                        model_path, len(self._classes))
            return True
        except Exception as exc:
            logger.error("Tier 2 model load failed: %s — tier disabled", exc)
            self._pipeline = None
            return False

    @property
    def is_loaded(self) -> bool:
        return self._pipeline is not None

    def classify(self, text: str, ctx=None) -> Optional[MLClassificationResult]:
        """
        Classify text, optionally using conversation context features.

        Returns None on any exception — caller falls through to Tier 3 or LLM.
        Never raises.

        Args:
            text: normalized user message text
            ctx:  ConversationContext (optional) — used to build context tokens
        """
        if not self.is_loaded:
            return None

        try:
            t0 = time.perf_counter()
            ctx_text = build_context_input(text, ctx)
            proba = self._pipeline.predict_proba([ctx_text])[0]
            latency = (time.perf_counter() - t0) * 1000

            best_idx = int(proba.argmax())
            intent_val = self._classes[best_idx]
            confidence = float(proba[best_idx])

            all_probs = {cls: round(float(p), 4)
                         for cls, p in zip(self._classes, proba)}

            logger.debug(
                "Tier2: intent=%s conf=%.3f latency=%.2fms input=%r",
                intent_val, confidence, latency, ctx_text[:80]
            )

            return MLClassificationResult(
                intent_value=intent_val,
                confidence=confidence,
                method="ml_tier2",
                latency_ms=round(latency, 3),
                all_probs=all_probs,
            )
        except Exception as exc:
            logger.error("Tier 2 inference error: %s", exc)
            return None


# ── Module-level singleton ─────────────────────────────────────────────────────

_classifier: Optional[MLIntentClassifier] = None


def get_ml_classifier() -> MLIntentClassifier:
    """Return the module-level singleton (for use in conversation.py)."""
    global _classifier
    if _classifier is None:
        _classifier = MLIntentClassifier()
    return _classifier
