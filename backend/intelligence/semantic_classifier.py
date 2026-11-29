"""
backend/intelligence/semantic_classifier.py
Phase 2C.3 — Tier 3: Semantic Transformer intent classifier.

Uses a pre-quantized ONNX MiniLM-L6-v2 model to produce 384-dim sentence
embeddings, then classifies intent using a lightweight LogisticRegression
head trained on those frozen embeddings.

This tier provides genuine semantic generalization — it can understand:
  "I'm on a tight budget"  → product_search (semantic, not keyword)
  "maybe the FitPulse?"    → product_details (embedding similarity)

Used SELECTIVELY: only invoked when Tier 1 and Tier 2 are both below their
confidence thresholds. Adds ~10–15ms latency on CPU.

The classifier NEVER:
  - Mutates database state
  - Calls commerce tools
  - Reveals internal policy fields
  - Bypasses the policy engine
"""
from __future__ import annotations

import logging
import time
import numpy as np
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class SemanticClassificationResult:
    """Read-only output from the Tier 3 semantic classifier."""
    intent_value: str
    confidence: float
    method: str          # "ml_tier3"
    latency_ms: float
    embedding_norm: float  # for debugging: magnitude of the query embedding


class SemanticIntentClassifier:
    """
    Frozen MiniLM-L6-v2 ONNX embeddings + LogisticRegression head.

    Architecture:
      1. ONNX session encodes text → 384-dim mean-pooled embedding
      2. LogReg head (trained on training set embeddings) → (intent, proba)

    No fine-tuning of the transformer weights — head-only training is
    stable, fast, and sufficient for 13 classes at 30–50 examples/class.

    Graceful degradation:
      - Missing ONNX file  → is_loaded = False
      - Missing head file  → is_loaded = False
      - Inference error    → returns None (caller falls to LLM)
    """

    def __init__(self):
        self._ort_session = None
        self._head = None
        self._classes: list[str] = []
        self._tokenizer = None

    def load(self, onnx_model_path: str, head_path: str) -> bool:
        """
        Load ONNX session and LogReg head.
        Returns True on success, False on any failure.
        """
        try:
            import onnxruntime as ort
            import joblib

            onnx_path = Path(onnx_model_path)
            head_p = Path(head_path)

            if not onnx_path.exists():
                logger.warning("Tier 3 ONNX model not found: %s — tier disabled", onnx_model_path)
                return False

            if not head_p.exists():
                logger.warning("Tier 3 head not found: %s — tier disabled", head_path)
                return False

            # Load ONNX session (CPU execution provider)
            opts = ort.SessionOptions()
            opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            opts.intra_op_num_threads = 1
            self._ort_session = ort.InferenceSession(
                str(onnx_path),
                sess_options=opts,
                providers=["CPUExecutionProvider"],
            )

            # Load trained head
            data = joblib.load(head_p)
            self._head = data["head"]
            self._classes = data["classes"]
            self._tokenizer_name = data.get("tokenizer_name", "sentence-transformers/all-MiniLM-L6-v2")

            logger.info(
                "Tier 3 semantic classifier loaded: onnx=%s head=%s classes=%d",
                onnx_model_path, head_path, len(self._classes),
            )
            return True

        except Exception as exc:
            logger.error("Tier 3 load failed: %s — tier disabled", exc)
            self._ort_session = None
            self._head = None
            return False

    @property
    def is_loaded(self) -> bool:
        return self._ort_session is not None and self._head is not None

    def _encode(self, text: str) -> np.ndarray:
        """
        Tokenize text and run ONNX inference to get a mean-pooled embedding.
        Returns shape (384,) float32 array.
        """
        from transformers import AutoTokenizer
        # Lazy-load tokenizer on first call (avoids import overhead at startup)
        if self._tokenizer is None:
            self._tokenizer = AutoTokenizer.from_pretrained(
                self._tokenizer_name,
                local_files_only=False,
            )

        encoded = self._tokenizer(
            text,
            padding=True,
            truncation=True,
            max_length=64,     # Commerce messages are short
            return_tensors="np",
        )

        input_ids      = encoded["input_ids"].astype(np.int64)
        attention_mask = encoded["attention_mask"].astype(np.int64)
        token_type_ids = encoded.get("token_type_ids", np.zeros_like(input_ids)).astype(np.int64)

        outputs = self._ort_session.run(
            None,
            {
                "input_ids":      input_ids,
                "attention_mask": attention_mask,
                "token_type_ids": token_type_ids,
            },
        )

        # outputs[0]: token embeddings shape (1, seq_len, 768 or 384)
        # Mean pool over sequence dimension, masked to non-padding tokens
        token_embeddings = outputs[0]  # (1, seq_len, hidden)
        mask = attention_mask[:, :, np.newaxis].astype(float)
        embedding = (token_embeddings * mask).sum(axis=1) / mask.sum(axis=1)
        # Normalize
        norm = np.linalg.norm(embedding, axis=1, keepdims=True)
        embedding = embedding / np.maximum(norm, 1e-8)
        return embedding[0]  # shape (hidden_dim,)

    def classify(self, text: str) -> Optional[SemanticClassificationResult]:
        """
        Classify text using semantic embeddings.

        Returns None on any exception — never raises.
        """
        if not self.is_loaded:
            return None

        try:
            t0 = time.perf_counter()
            embedding = self._encode(text.lower().strip())
            proba = self._head.predict_proba(embedding.reshape(1, -1))[0]
            latency = (time.perf_counter() - t0) * 1000

            best_idx = int(proba.argmax())
            intent_val = self._classes[best_idx]
            confidence = float(proba[best_idx])

            logger.debug(
                "Tier3: intent=%s conf=%.3f latency=%.2fms text=%r",
                intent_val, confidence, latency, text[:60],
            )

            return SemanticClassificationResult(
                intent_value=intent_val,
                confidence=confidence,
                method="ml_tier3",
                latency_ms=round(latency, 3),
                embedding_norm=float(np.linalg.norm(embedding)),
            )

        except Exception as exc:
            logger.error("Tier 3 inference error: %s", exc)
            return None


# Module-level singleton
_semantic_classifier: Optional[SemanticIntentClassifier] = None


def get_semantic_classifier() -> SemanticIntentClassifier:
    global _semantic_classifier
    if _semantic_classifier is None:
        _semantic_classifier = SemanticIntentClassifier()
    return _semantic_classifier
