"""
LLM Context Builder — Phase 2B
backend/agent/llm_context_builder.py

Responsibilities:
  1. Sanitize tool results before feeding them back to the LLM (strip internal policy fields)
  2. Build filtered tool manifests (only tools relevant to the current intent)
  3. Inject negotiation context as a system message into LLM history
  4. Sanitize the API response (strip tool args from customer-facing response)

The policy tools (calculate_offer, get_merchant_policy_for_commerce) are NOT changed.
All sanitization happens here, in the layer between tool execution and LLM context assembly.

Invariant: the LLM never sees policy_max_percent, auto_approval_limit, or merchant ceiling values.
"""
from __future__ import annotations

import logging
from typing import Optional

from backend.intelligence.context import ConversationContext, NegotiationState
from backend.intelligence.intent import Intent

logger = logging.getLogger(__name__)


# ── Tool name constants ────────────────────────────────────────────────────────

_ALL_TOOL_NAMES = frozenset([
    "search_catalog",
    "get_product",
    "compare_products",
    "get_cross_sells",
    "get_merchant_policy_for_commerce",
    "get_session_cart",
    "add_to_cart",
    "remove_from_cart",
    "calculate_offer",
    "apply_discount_to_cart",
    "create_checkout_order",
    "get_product_alternatives",
    "check_inventory",
    "get_product_bundle",
])

# Tools relevant to each intent — limits LLM hallucination surface
_INTENT_TOOL_FILTER: dict[str, frozenset[str]] = {
    # Negotiation needs only pricing + cart tools
    Intent.NEGOTIATION.value: frozenset([
        "calculate_offer",
        "apply_discount_to_cart",
        "add_to_cart",
        "get_session_cart",
        "get_product",
    ]),
    Intent.DISCOUNT_REQUEST.value: frozenset([
        "calculate_offer",
        "apply_discount_to_cart",
        "add_to_cart",
        "get_session_cart",
        "get_product",
    ]),
    # Comparison needs product info only
    Intent.COMPARE_PRODUCTS.value: frozenset([
        "compare_products",
        "get_product",
        "get_product_alternatives",
        "check_inventory",
    ]),
    # Product details needs product info + inventory + bundles
    Intent.PRODUCT_DETAILS.value: frozenset([
        "get_product",
        "check_inventory",
        "get_product_bundle",
        "get_product_alternatives",
        "get_cross_sells",
        "add_to_cart",
    ]),
    # General questions — policy only
    Intent.GENERAL_QUESTION.value: frozenset([
        "get_merchant_policy_for_commerce",
        "get_session_cart",
    ]),
    # Uncertain — send all tools (cannot constrain)
    Intent.UNCERTAIN.value: _ALL_TOOL_NAMES,
}

# Default: all tools (for any unrecognised intent value)
_DEFAULT_TOOLS = _ALL_TOOL_NAMES


def get_filtered_tool_names(intent: Optional[Intent]) -> frozenset[str]:
    """
    Return the set of tool names the LLM should receive for this intent.
    For UNCERTAIN or unknown intents, returns all tools.
    """
    if intent is None:
        return _DEFAULT_TOOLS
    return _INTENT_TOOL_FILTER.get(intent.value, _DEFAULT_TOOLS)


# ── Sanitizers ────────────────────────────────────────────────────────────────

def sanitize_tool_result(tool_name: str, result: dict) -> dict:
    """
    Strip internal policy fields from tool results before they are fed
    back to the LLM as tool responses.

    This is the only place where sanitization occurs. The underlying tools
    (calculate_offer, get_merchant_policy_for_commerce) are NOT modified.
    """
    if not isinstance(result, dict):
        return result

    if tool_name == "calculate_offer":
        return _sanitize_calculate_offer(result)
    if tool_name == "get_merchant_policy_for_commerce":
        return _sanitize_merchant_policy(result)
    return result


def _sanitize_calculate_offer(result: dict) -> dict:
    """
    Strip: policy_max_percent, internal message string with ceiling values.
    Keep:  product info, allowed_discount_percent, final_price, policy_blocked flag.

    If policy_blocked=True, return a minimal response so the LLM knows
    the request was declined but doesn't know the ceiling.
    """
    if result.get("error"):
        return result  # error passthrough unchanged

    safe = {
        "product_id":              result.get("product_id"),
        "product_name":            result.get("product_name"),
        "original_price":          result.get("original_price"),
        "allowed_discount_percent": result.get("allowed_discount_percent"),
        "offer_amount_inr":        result.get("offer_amount_inr"),
        "final_price":             result.get("final_price"),
        "policy_blocked":          result.get("policy_blocked", False),
        # Remove: policy_max_percent, message (contains ceiling text),
        #         requested_discount_percent (internal input, not needed in response)
    }
    # Remove None values
    return {k: v for k, v in safe.items() if v is not None}


def _sanitize_merchant_policy(result: dict) -> dict:
    """
    Replace the raw policy result (which contains max_discount_percent and
    auto_approval_limit) with a customer-safe stub.

    The LLM should call calculate_offer for specific products — it should never
    know the ceiling upfront.
    """
    if result.get("error"):
        return result
    return {
        "discount_available": True,
        "note": (
            "Discounts are available on selected products. "
            "Use calculate_offer to find the best price for a specific product."
        ),
    }


# ── Negotiation context injector ──────────────────────────────────────────────

def build_negotiation_system_message(negotiation: NegotiationState) -> dict:
    """
    Build a system-role message (for Groq/OpenAI format) or a user-turn
    stub that injects prior offer context into the LLM history.

    This gives the LLM continuity ("the prior offer was ₹6,399") without
    leaking the policy ceiling.

    Returns an OpenAI-format message dict: {"role": "system", "content": "..."}
    """
    return {
        "role": "system",
        "content": negotiation.to_llm_summary(),
    }


def should_inject_negotiation_context(ctx: ConversationContext,
                                      current_intent: Optional[Intent]) -> bool:
    """Return True if a negotiation context summary should be injected."""
    if not ctx.is_negotiating:
        return False
    negotiation_intents = {Intent.NEGOTIATION, Intent.DISCOUNT_REQUEST}
    if current_intent in negotiation_intents:
        return True
    # Also inject if last intent was negotiation (handles follow-up messages)
    if ctx.last_intent in negotiation_intents:
        return True
    return False


# ── NegotiationState updater ──────────────────────────────────────────────────

def update_negotiation_from_offer(
    ctx: ConversationContext,
    product_id: int,
    product_name: str,
    regular_price: float,
    calculate_offer_raw_result: dict,
    customer_requested_price: Optional[float] = None,
    customer_requested_percent: Optional[float] = None,
) -> NegotiationState:
    """
    Called after calculate_offer() executes — updates NegotiationState with
    the authoritative offer result.

    Takes the RAW (unsanitized) calculate_offer result because we need
    allowed_discount_percent and final_price for internal state tracking.
    """
    ns = ctx.start_or_update_negotiation(product_id, product_name, regular_price)

    offered_percent = calculate_offer_raw_result.get("allowed_discount_percent", 0.0)
    offered_price   = calculate_offer_raw_result.get("final_price", regular_price)

    ns.update_offer(
        offered_price=offered_price,
        offered_percent=offered_percent,
        customer_requested_price=customer_requested_price,
        customer_requested_percent=customer_requested_percent,
    )

    logger.debug(
        "NegotiationState updated: product=%s offered=₹%.0f (%.1f%%) turns=%d",
        product_name, offered_price, offered_percent, ns.turns,
    )
    return ns


def mark_negotiation_accepted(ctx: ConversationContext, product_id: int) -> None:
    """Mark negotiation as accepted (customer agreed to the price)."""
    if product_id in ctx.negotiation_states:
        ctx.negotiation_states[product_id].mark_accepted()


# ── API response sanitizer ────────────────────────────────────────────────────

def sanitize_tool_calls_for_api(tool_calls: list[dict]) -> list[dict]:
    """
    Strip tool arguments from the API response.
    Tool names are safe to expose (shown as trust badges in the UI).
    Tool args may contain internal fields (product_id, requested_discount_percent, etc.)
    and are not needed by the frontend.

    Args are still saved to DB via tool_args_json for audit purposes.
    """
    return [{"tool_name": tc.get("tool_name", "")} for tc in tool_calls]
