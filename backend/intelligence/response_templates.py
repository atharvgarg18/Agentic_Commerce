"""
Response Templates — Phase 2B
backend/intelligence/response_templates.py

Deterministic reply templates for CLARIFY and DO_NOTHING intents.
These are used when the local executor or router determines a structured
response is sufficient — no LLM call needed.

All templates return a dict in the same shape as run_commerce_turn() and
execute_locally() results so conversation.py can handle them uniformly.
"""
from __future__ import annotations

from typing import Optional

_PROVIDER = "local/deterministic"


def _make_result(reply: str, tool_calls: Optional[list] = None) -> dict:
    """Base result dict, same shape as run_commerce_turn()."""
    return {
        "reply":          reply,
        "tool_calls":     tool_calls or [],
        "checkout_order": None,
        "error":          None,
        "provider":       _PROVIDER,
        "routed_locally": True,
    }


# ── DO_NOTHING ────────────────────────────────────────────────────────────────

_DO_NOTHING_REPLIES = [
    "I'm here if you need anything! 😊",
    "Feel free to browse — let me know if you'd like a recommendation.",
    "Got it! Just say the word if you'd like help finding something.",
    "Sure! I'll be here when you're ready.",
]

_do_nothing_idx = 0

def do_nothing_reply() -> dict:
    """
    Return a short acknowledgement for DO_NOTHING turns.
    Rotates through a small set so repeated 'ok'/'thanks' messages
    don't always get the same reply.
    """
    global _do_nothing_idx
    reply = _DO_NOTHING_REPLIES[_do_nothing_idx % len(_DO_NOTHING_REPLIES)]
    _do_nothing_idx += 1
    return _make_result(reply)


# ── CLARIFY ───────────────────────────────────────────────────────────────────

def clarify_which_product(product_candidates: list[dict]) -> dict:
    """
    Build a clarifying question when multiple products are plausible.

    product_candidates: list of {id, name} dicts (max ~3 shown).
    """
    if not product_candidates:
        return _make_result(
            "Which product did you have in mind? You can search by name or tell me the category."
        )

    if len(product_candidates) == 1:
        name = product_candidates[0].get("name", "this product")
        return _make_result(f"Just to confirm — did you mean the **{name}**?")

    parts = []
    for p in product_candidates[:3]:
        pid = p.get("id", "?")
        pname = p.get("name") or f"product {pid}"
        parts.append(f"**{pname}**")
    names = " or ".join(parts)
    return _make_result(f"Which product did you mean — {names}?")


def clarify_no_product_context() -> dict:
    """
    Called when the user says 'it'/'that' but no product has been mentioned.
    """
    return _make_result(
        "Which product did you have in mind? "
        "You can search by name, category, or price range."
    )


def clarify_discount_no_product() -> dict:
    """
    Called when the user asks for a discount but no product is in context.
    E.g. 'what about 15%?' with no prior product mention.
    """
    return _make_result(
        "Happy to check what I can arrange! "
        "Which product are you interested in a deal on?"
    )


def clarify_intent(message: str = "") -> dict:
    """Generic clarification for very low-confidence intent."""
    return _make_result(
        "Could you tell me more about what you're looking for? "
        "I can help you find products, check prices, or arrange deals."
    )
