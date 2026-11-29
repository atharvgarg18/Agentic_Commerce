"""
Local Executor — Phase 2A Intelligence Layer.
backend/agent/local_executor.py

Handles locally-classifiable commerce intents deterministically.
No LLM is called. All cart mutations and checkout still go through the
existing policy-gated commerce_tools functions — the trust layer is intact.

Return contract:
    {
        "reply":          str,           # Text reply to send to the customer
        "tool_calls":     list[dict],    # Same shape as run_commerce_turn() tool_calls
        "checkout_order": dict | None,   # Populated only for CHECKOUT intent
        "error":          None,          # Always None for local path (errors become reply text)
        "provider":       "local/deterministic",
        "routed_locally": True,
    }

Intents handled locally (when `can_handle_locally=True` AND entities are resolved):
    ADD_TO_CART         — product_id known → add_to_cart + template reply
    REMOVE_FROM_CART    — product_id known → remove_from_cart + template reply
    CHECK_AVAILABILITY  — product_id known → check_inventory + template reply
    PRODUCT_SEARCH      — category/price/brand entities → search_catalog + template reply
    FIND_ALTERNATIVE    — product_id known → get_product_alternatives + template reply
    FIND_COMPLEMENT     — product_id known → get_product_bundle + template reply
    CHECKOUT            — explicit → create_checkout_order + template reply

All other intents fall through to run_commerce_turn() (LLM).
"""
from __future__ import annotations

import logging
from sqlalchemy.orm import Session

from backend.intelligence.intent import Intent
from backend.intelligence.parser import ParseResult
from backend.agent.commerce_tools import (
    add_to_cart, remove_from_cart, check_inventory,
    search_catalog, get_product_alternatives, get_product_bundle,
    create_checkout_order, get_session_cart,
)

logger = logging.getLogger(__name__)

_PROVIDER = "local/deterministic"


# ── Format helpers ─────────────────────────────────────────────────────────────

def _inr(v: float) -> str:
    """Format a float as ₹X,XXX."""
    return f"₹{v:,.0f}"


def _fmt_products(products: list[dict], max_items: int = 5) -> str:
    """Render a product list as clean text for the chat reply."""
    lines = []
    for p in products[:max_items]:
        stock = "✓ In stock" if p.get("in_stock") else "✗ Out of stock"
        price = _inr(p.get("price", 0))
        name  = p.get("name", "Unknown")
        desc  = p.get("description", "")
        # One-line teaser: name + price + stock + first sentence of description
        teaser = desc.split(".")[0].strip() if desc else ""
        line = f"• **{name}** — {price}  ({stock})"
        if teaser:
            line += f"\n  {teaser}."
        lines.append(line)
    if len(products) > max_items:
        lines.append(f"  _…and {len(products) - max_items} more. Ask to narrow the search._")
    return "\n".join(lines)


# ── Handler functions ──────────────────────────────────────────────────────────

def _handle_add_to_cart(db: Session, session_id: int, pr: ParseResult) -> dict:
    product_id = pr.entities.product_id
    quantity   = pr.entities.quantity or 1
    result     = add_to_cart(db, session_id, product_id, quantity)

    tool_call = {"tool_name": "add_to_cart",
                 "args": {"product_id": product_id, "quantity": quantity},
                 "result": result}

    if result.get("error"):
        # If OOS or not found — return error as a friendly reply, no LLM
        err = result["error"]
        inv = result.get("in_stock", 0)
        if "only" in err.lower() or "available" in err.lower():
            reply = (f"I'm sorry, there aren't enough units available for that — "
                     f"only {inv} in stock right now. Would you like to adjust the quantity?")
        else:
            reply = f"I couldn't find that product. Could you clarify which one you meant?"
        return _result(reply, [tool_call])

    name  = result.get("product_name", "that product")
    price = _inr(result.get("unit_price", 0))
    action = result.get("action", "")
    if action == "quantity_updated":
        qty = result.get("quantity", quantity)
        reply = f"Updated — you now have {qty}× **{name}** in your cart ({price} each)."
    else:
        reply = f"Added **{name}** ({price}) to your cart. Ready to checkout when you are!"

    return _result(reply, [tool_call])


def _handle_remove_from_cart(db: Session, session_id: int, pr: ParseResult) -> dict:
    product_id = pr.entities.product_id
    result     = remove_from_cart(db, session_id, product_id)
    tool_call  = {"tool_name": "remove_from_cart",
                  "args": {"product_id": product_id}, "result": result}

    if result.get("error"):
        reply = "That item doesn't seem to be in your cart."
    else:
        reply = "Removed from your cart."
    return _result(reply, [tool_call])


def _handle_check_availability(db: Session, session_id: int, pr: ParseResult) -> dict:
    product_id = pr.entities.product_id
    result     = check_inventory(db, session_id, product_id)
    tool_call  = {"tool_name": "check_inventory",
                  "args": {"product_id": product_id}, "result": result}

    name     = result.get("product_name", "That product")
    in_stock = result.get("in_stock", False)
    count    = result.get("inventory_count", 0)

    if in_stock:
        reply = f"**{name}** is in stock ({count} units available)."
    else:
        alts = result.get("alternatives", [])
        if alts:
            alt = alts[0]
            alt_name  = alt.get("name", "an alternative")
            alt_price = _inr(alt.get("price", 0))
            delta     = alt.get("price_delta", 0)
            delta_str = (f"₹{abs(delta):,.0f} {'cheaper' if delta < 0 else 'more'}"
                         if delta != 0 else "similar price")
            trades = alt.get("key_tradeoffs", [])
            trade_str = " — " + ", ".join(trades[:2]) if trades else ""
            reply = (f"**{name}** is currently out of stock.\n"
                     f"The closest alternative is **{alt_name}** ({alt_price}, {delta_str}{trade_str}). "
                     f"Want to take a look at that?")
        else:
            reply = f"**{name}** is currently out of stock and I don't have a direct alternative. "
            reply += "Can I help you look for something similar in another category?"

    return _result(reply, [tool_call])


def _handle_product_search(db: Session, session_id: int, pr: ParseResult) -> dict:
    e = pr.entities
    kwargs: dict = {}
    if e.category:
        kwargs["category"] = e.category
    if e.price_max is not None:
        kwargs["max_price"] = e.price_max
    if e.price_min is not None:
        kwargs["min_price"] = e.price_min
    if e.brand:
        kwargs["query"] = e.brand
    elif e.use_cases:
        kwargs["query"] = " ".join(e.use_cases[:2])
    kwargs["limit"] = 6

    result    = search_catalog(db, **kwargs)
    tool_call = {"tool_name": "search_catalog", "args": kwargs, "result": result}

    products = result.get("products", [])
    count    = result.get("count", 0)

    if not products:
        # No results — tell customer and offer to broaden
        filters = []
        if e.category:  filters.append(e.category)
        if e.price_max: filters.append(f"under {_inr(e.price_max)}")
        if e.brand:     filters.append(e.brand)
        reply = (f"I couldn't find anything matching {' / '.join(filters) if filters else 'that search'}. "
                 "Want to try a broader search or a different category?")
        return _result(reply, [tool_call])

    # Build header line
    header_parts = []
    if e.category:  header_parts.append(e.category)
    if e.brand:     header_parts.append(e.brand)
    if e.price_max: header_parts.append(f"under {_inr(e.price_max)}")
    if e.use_cases: header_parts.append(f"for {e.use_cases[0]}")
    header = " · ".join(header_parts) if header_parts else "products"

    reply = f"Here's what I found for **{header}** ({count} result{'s' if count != 1 else ''}):\n\n"
    reply += _fmt_products(products)
    reply += "\n\nWant details on any of these, or shall I narrow it down further?"

    return _result(reply, [tool_call])


def _handle_find_alternative(db: Session, session_id: int, pr: ParseResult) -> dict:
    product_id = pr.entities.product_id
    result     = get_product_alternatives(db, session_id, product_id)
    tool_call  = {"tool_name": "get_product_alternatives",
                  "args": {"product_id": product_id}, "result": result}

    name = result.get("product_name", "that product")
    alts = result.get("alternatives", [])

    if not alts:
        reply = (f"I don't have a configured alternative for **{name}** right now. "
                 "Want me to search a nearby category?")
        return _result(reply, [tool_call])

    lines = [f"Here are alternatives to **{name}**:\n"]
    for alt in alts[:3]:
        alt_name  = alt.get("name", "Unknown")
        alt_price = _inr(alt.get("price", 0))
        direction = alt.get("direction", "")
        delta_pct = abs(alt.get("price_delta_pct", 0))
        trades    = alt.get("key_tradeoffs", [])
        trade_str = " — " + ", ".join(trades[:2]) if trades else ""
        stock_str = "✓" if alt.get("in_stock") else "✗ OOS"
        lines.append(
            f"• **{alt_name}** — {alt_price} ({delta_pct:.0f}% {direction}{trade_str}) {stock_str}"
        )
    lines.append("\nWant to add any of these to your cart, or need more details?")
    reply = "\n".join(lines)

    return _result(reply, [tool_call])


def _handle_find_complement(db: Session, session_id: int, pr: ParseResult) -> dict:
    product_id = pr.entities.product_id
    result     = get_product_bundle(db, session_id, product_id)
    tool_call  = {"tool_name": "get_product_bundle",
                  "args": {"product_id": product_id}, "result": result}

    anchor = result.get("anchor_product", {})
    items  = result.get("bundle_items", [])
    anchor_name = anchor.get("name", "that product")

    if not items:
        reply = f"I don't have compatible accessories configured for **{anchor_name}** right now."
        return _result(reply, [tool_call])

    lines = [f"People often pair **{anchor_name}** with:\n"]
    for item in items[:3]:
        lines.append(f"• **{item['name']}** — {_inr(item['price'])}")
        if item.get("description"):
            lines.append(f"  {item['description'].split('.')[0].strip()}.")
    total = result.get("accessories_total", 0)
    lines.append(f"\nAccessories total: {_inr(total)}. Want to add any?")
    reply = "\n".join(lines)

    return _result(reply, [tool_call])


def _handle_checkout(db: Session, session_id: int, pr: ParseResult) -> dict:
    # First check cart is not empty
    cart   = get_session_cart(db, session_id)
    result = create_checkout_order(db, session_id)
    tool_calls = [
        {"tool_name": "get_session_cart", "args": {}, "result": cart},
        {"tool_name": "create_checkout_order", "args": {}, "result": result},
    ]

    if result.get("error"):
        err = result["error"]
        if "empty" in err.lower():
            reply = "Your cart is empty — add something first and I'll get the checkout ready."
        else:
            reply = "I ran into an issue creating your order. Please try again in a moment."
        return _result(reply, tool_calls)

    amount     = result.get("amount_inr", 0)
    discount   = result.get("discount_inr", 0)
    items_snap = result.get("items", [])
    item_count = len(items_snap)

    reply = (
        f"Your order is ready! "
        f"**{item_count} item{'s' if item_count != 1 else ''}** — "
        f"Total: **{_inr(amount)}**"
    )
    if discount > 0:
        reply += f" (saving {_inr(discount)})"
    reply += ".\n\nClick **Proceed to Pay** to complete your purchase."

    return _result(reply, tool_calls, checkout_order=result)


def _handle_product_details(db: Session, session_id: int, pr: ParseResult) -> dict:
    """Return a structured product spec card directly from the DB — no LLM needed."""
    from backend.db.models import Product

    product_id = pr.entities.product_id
    product = db.query(Product).filter(Product.id == product_id).first()

    if not product:
        return _result(
            "I couldn't find that product in our catalog. Could you clarify which one you meant?",
            []
        )

    stock = "✓ In stock" if product.inventory_count > 0 else "✗ Out of stock"
    price = _inr(product.price)

    lines = [
        f"**{product.name}** — {price}  {stock}",
        "",
        f"{product.description}" if product.description else "",
        "",
        f"• **Brand:** {product.brand}",
        f"• **Category:** {product.category}" + (f" › {product.subcategory}" if product.subcategory else ""),
    ]
    if hasattr(product, "warranty_months") and product.warranty_months:
        lines.append(f"• **Warranty:** {product.warranty_months} months")
    if hasattr(product, "inventory_count"):
        lines.append(f"• **Availability:** {stock} ({product.inventory_count} units)")
    lines.append(f"• **Product ID:** #{product.id}")

    lines += [
        "",
        "Would you like to add it to your cart, see alternatives, or hear about complementary accessories?",
    ]

    reply = "\n".join(l for l in lines if l is not None)
    tool_call = {
        "tool_name": "get_product_details",
        "args": {"product_id": product_id},
        "result": {"id": product.id, "name": product.name, "price": product.price}
    }
    return _result(reply, [tool_call])


# ── Dispatcher ─────────────────────────────────────────────────────────────────

_HANDLERS = {
    Intent.ADD_TO_CART:        _handle_add_to_cart,
    Intent.REMOVE_FROM_CART:   _handle_remove_from_cart,
    Intent.CHECK_AVAILABILITY: _handle_check_availability,
    Intent.PRODUCT_SEARCH:     _handle_product_search,
    Intent.FIND_ALTERNATIVE:   _handle_find_alternative,
    Intent.FIND_COMPLEMENT:    _handle_find_complement,
    Intent.CHECKOUT:           _handle_checkout,
    Intent.PRODUCT_DETAILS:    _handle_product_details,
}



def execute_locally(db: Session, session_id: int, pr: ParseResult) -> dict | None:
    """
    Attempt to execute a commerce intent without calling the LLM.

    Returns a result dict (same shape as run_commerce_turn) if the intent
    was handled locally, or None if it should fall through to the LLM.

    A None return means: "this parser result was useful for context but
    we still need the LLM to produce a quality response."
    """
    if not pr.can_handle_locally:
        return None

    handler = _HANDLERS.get(pr.intent)
    if handler is None:
        logger.debug("local_executor: no handler for intent %s — LLM fallback", pr.intent)
        return None

    try:
        result = handler(db, session_id, pr)
        logger.info(
            "local_executor: handled %s locally in %.2fms (parse: %.2fms)",
            pr.intent.value, 0.0, pr.parse_ms
        )
        return result
    except Exception as exc:
        # Safety net: if local execution fails, fall through to LLM rather than
        # crashing the turn. Log the error for debugging.
        logger.error("local_executor: %s failed — %s — falling back to LLM", pr.intent, exc)
        return None


# ── Private helper ─────────────────────────────────────────────────────────────

def _result(reply: str, tool_calls: list[dict],
            checkout_order: dict | None = None) -> dict:
    return {
        "reply":          reply,
        "tool_calls":     tool_calls,
        "checkout_order": checkout_order,
        "error":          None,
        "provider":       _PROVIDER,
        "routed_locally": True,
    }
