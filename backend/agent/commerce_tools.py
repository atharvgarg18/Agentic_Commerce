"""
Commerce tools — used by the conversational shopping agent.

Every money-changing operation (discount, checkout) passes through the policy
engine before any amount is committed. The LLM calls these tools; it never
calculates a final price or calls Razorpay directly.

Tool contract:
  - All tools receive (db, session_id, **kwargs)
  - Returned dicts are passed back to Gemini as tool results
  - "policy_result" keys indicate bounded decisions — agent must communicate
    these bounds to the customer, not circumvent them
"""
import json
import math
from datetime import datetime
from sqlalchemy.orm import Session
from backend.db.models import (
    Product, MerchantPolicy, SessionCart, ConversationSession,
    ConversationOrder, AuditLog
)
import google.generativeai as genai


# ── Catalog tools ──────────────────────────────────────────────────────────────

def search_catalog(db: Session, query: str = None, category: str = None,
                   max_price: float = None, min_price: float = None,
                   tags: list = None, limit: int = 8) -> dict:
    """Search the product catalog. Returns structured product summaries."""
    q = db.query(Product)
    if category:
        q = q.filter(Product.category.ilike(f"%{category}%"))
    if query:
        q = q.filter(
            Product.name.ilike(f"%{query}%") |
            Product.description.ilike(f"%{query}%") |
            Product.brand.ilike(f"%{query}%")
        )
    if max_price:
        q = q.filter(Product.price <= max_price)
    if min_price:
        q = q.filter(Product.price >= min_price)

    products = q.filter(Product.inventory_count > 0).limit(limit).all()

    # Tag filter (post-query, since tags are stored as JSON)
    if tags:
        filtered = []
        for p in products:
            p_tags = json.loads(p.tags_json or "[]")
            if any(t.lower() in [pt.lower() for pt in p_tags] for t in tags):
                filtered.append(p)
        products = filtered or products  # fall back if no tag matches

    return {
        "count": len(products),
        "products": [_product_summary(p) for p in products]
    }


def get_product(db: Session, product_id: int) -> dict:
    """Get full product details including specifications and compatibility."""
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        return {"error": f"Product {product_id} not found"}
    return _product_detail(p)


def compare_products(db: Session, product_ids: list) -> dict:
    """
    Compare multiple products side by side.
    Returns a comparison table highlighting key attribute differences.
    """
    products = db.query(Product).filter(Product.id.in_(product_ids)).all()
    if not products:
        return {"error": "No products found"}

    # Collect all attribute keys across all products
    all_keys = set()
    for p in products:
        attrs = json.loads(p.attributes_json or "{}")
        all_keys.update(attrs.keys())

    comparison = []
    for p in products:
        attrs = json.loads(p.attributes_json or "{}")
        comparison.append({
            "id": p.id, "name": p.name, "brand": p.brand,
            "price": p.price, "in_stock": p.inventory_count > 0,
            **attrs
        })

    return {"compared_fields": list(all_keys), "products": comparison}


def get_cross_sells(db: Session, product_id: int) -> dict:
    """Return products that are compatible with / frequently bought with this product."""
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        return {"error": "Product not found"}
    compat_ids = json.loads(p.compatible_with_json or "[]")
    if not compat_ids:
        return {"product_id": product_id, "cross_sells": []}
    products = db.query(Product).filter(
        Product.id.in_(compat_ids), Product.inventory_count > 0
    ).all()
    return {
        "product_id": product_id,
        "product_name": p.name,
        "cross_sells": [_product_summary(cp) for cp in products]
    }


def get_merchant_policy_for_commerce(db: Session) -> dict:
    """Get merchant policy limits relevant to conversational commerce."""
    policy = db.query(MerchantPolicy).first()
    if not policy:
        return {"error": "Merchant policy not configured"}
    return {
        "max_discount_percent": policy.max_discount_percent,
        "auto_approval_limit": policy.auto_approval_limit,
        "note": (
            f"Discounts up to {policy.auto_approval_limit}% are automatically approved. "
            f"The absolute maximum is {policy.max_discount_percent}%. "
            "You cannot offer more than this regardless of customer request."
        )
    }


# ── Cart tools ─────────────────────────────────────────────────────────────────

def get_session_cart(db: Session, session_id: int) -> dict:
    """Get the current cart contents for this conversation session."""
    items = db.query(SessionCart).filter(SessionCart.session_id == session_id).all()
    if not items:
        return {"session_id": session_id, "items": [], "item_count": 0,
                "subtotal": 0, "discount_total": 0, "final_total": 0}

    item_list = []
    subtotal    = 0.0
    final_total = 0.0

    for item in items:
        p = db.query(Product).filter(Product.id == item.product_id).first()
        unit_price       = item.unit_price or 0.0
        final_unit_price = item.final_unit_price or unit_price
        qty              = item.quantity or 1

        line_subtotal = unit_price * qty
        line_total    = final_unit_price * qty
        subtotal      += line_subtotal
        final_total   += line_total

        item_list.append({
            "cart_item_id":    item.id,
            "product_id":      item.product_id,
            "name":            p.name if p else "Unknown",
            "quantity":        qty,
            "unit_price":      unit_price,
            "discount_amount": item.discount_amount or 0.0,
            "discount_percent": item.discount_percent or 0.0,
            "final_unit_price": final_unit_price,
            "line_total":       line_total,
            "policy_approved":  item.policy_approved,
        })

    discount_total = round(subtotal - final_total, 2)

    return {
        "session_id":    session_id,
        "items":         item_list,
        "item_count":    len(item_list),
        "subtotal":      round(subtotal, 2),
        "discount_total": discount_total,
        "final_total":   round(final_total, 2),
    }



def add_to_cart(db: Session, session_id: int, product_id: int, quantity: int = 1) -> dict:
    """Add a product to the session cart at full price (no discount)."""
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        return {"error": f"Product {product_id} not found"}
    if p.inventory_count < quantity:
        return {"error": f"Only {p.inventory_count} units of '{p.name}' available", "in_stock": p.inventory_count}

    # Check if already in cart — update quantity instead
    existing = db.query(SessionCart).filter(
        SessionCart.session_id == session_id,
        SessionCart.product_id == product_id
    ).first()

    if existing:
        existing.quantity += quantity
        db.commit()
        return {"added": True, "product_name": p.name, "quantity": existing.quantity,
                "unit_price": p.price, "action": "quantity_updated"}

    item = SessionCart(
        session_id=session_id, product_id=product_id,
        quantity=quantity, unit_price=p.price,
        discount_amount=0.0, discount_percent=0.0,
        final_unit_price=p.price, policy_approved=True,
    )
    db.add(item)
    db.commit()
    return {
        "added": True, "product_name": p.name, "quantity": quantity,
        "unit_price": p.price, "final_unit_price": p.price,
        "message": f"Added {p.name} (₹{p.price:,.0f}) to cart."
    }


def remove_from_cart(db: Session, session_id: int, product_id: int) -> dict:
    """Remove a product from the session cart."""
    item = db.query(SessionCart).filter(
        SessionCart.session_id == session_id,
        SessionCart.product_id == product_id
    ).first()
    if not item:
        return {"error": "Product not in cart"}
    db.delete(item)
    db.commit()
    return {"removed": True, "product_id": product_id}


def calculate_offer(db: Session, session_id: int, product_id: int,
                    requested_discount_percent: float) -> dict:
    """
    POLICY-GATED: Calculate what discount can actually be offered on a product.

    This tool calls the policy engine. It never lets the LLM decide the final
    discount. The result tells the agent what it CAN offer — the agent then
    communicates this to the customer.

    Returns:
        requested: what the customer asked for
        allowed: what policy permits
        policy_blocked: True if request exceeds maximum
        offer_amount_inr: the actual discount in INR
        final_price: the price after allowed discount
    """
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        return {"error": f"Product {product_id} not found"}

    policy = db.query(MerchantPolicy).first()
    if not policy:
        return {"error": "Merchant policy not available — cannot calculate offer"}

    # Effective ceiling: min of merchant policy and product-specific ceiling
    effective_max = policy.max_discount_percent
    if p.discount_ceiling is not None:
        effective_max = min(effective_max, p.discount_ceiling)

    # If requested_discount_percent is None or <= 0, the customer/agent is asking
    # what discount is available/possible on this product. Return the policy maximum.
    if requested_discount_percent is None or requested_discount_percent <= 0:
        allowed_percent = effective_max
        policy_blocked  = False
        req_pct         = 0.0
    else:
        allowed_percent = min(requested_discount_percent, effective_max)
        policy_blocked  = requested_discount_percent > effective_max
        req_pct         = requested_discount_percent

    discount_amount = round(p.price * allowed_percent / 100, 2)
    final_price     = round(p.price - discount_amount, 2)

    return {
        "product_id": product_id,
        "product_name": p.name,
        "original_price": p.price,
        "requested_discount_percent": req_pct,
        "allowed_discount_percent": allowed_percent,
        "policy_blocked": policy_blocked,
        "policy_max_percent": effective_max,
        "offer_amount_inr": discount_amount,
        "final_price": final_price,
        "message": (
            f"Customer requested {req_pct}% — "
            f"policy maximum is {effective_max}%, so offering {allowed_percent}%."
            if policy_blocked
            else f"Discount of {allowed_percent}% (₹{discount_amount}) approved."
        )
    }



def apply_discount_to_cart(db: Session, session_id: int, product_id: int,
                           discount_percent: float) -> dict:
    """
    POLICY-GATED: Apply a policy-validated discount to a cart item.

    Must be called AFTER calculate_offer confirms the discount is valid.
    Records the discount and marks policy_approved=True.
    """
    p = db.query(Product).filter(Product.id == product_id).first()
    policy = db.query(MerchantPolicy).first()
    if not p or not policy:
        return {"error": "Product or policy not found"}

    # Re-validate (never trust the agent's claimed discount)
    effective_max = policy.max_discount_percent
    if p.discount_ceiling is not None:
        effective_max = min(effective_max, p.discount_ceiling)

    if discount_percent > effective_max:
        return {
            "error": f"Discount {discount_percent}% exceeds policy maximum {effective_max}%",
            "policy_blocked": True,
            "maximum_allowed": effective_max
        }

    item = db.query(SessionCart).filter(
        SessionCart.session_id == session_id,
        SessionCart.product_id == product_id
    ).first()

    if not item:
        # Add to cart first with discount
        if p.inventory_count < 1:
            return {"error": f"'{p.name}' is out of stock"}
        discount_amount  = round(p.price * discount_percent / 100, 2)
        final_unit_price = round(p.price - discount_amount, 2)
        item = SessionCart(
            session_id=session_id, product_id=product_id,
            quantity=1, unit_price=p.price,
            discount_amount=discount_amount, discount_percent=discount_percent,
            final_unit_price=final_unit_price, policy_approved=True,
        )
        db.add(item)
    else:
        discount_amount  = round(p.price * discount_percent / 100, 2)
        final_unit_price = round(p.price - discount_amount, 2)
        item.discount_amount  = discount_amount
        item.discount_percent = discount_percent
        item.final_unit_price = final_unit_price
        item.policy_approved  = True

    db.commit()

    # Audit the discount application
    session = db.query(ConversationSession).filter(ConversationSession.id == session_id).first()
    db.add(AuditLog(
        session_id=session_id,
        event_type="DISCOUNT_APPLIED",
        payload_json=json.dumps({
            "product_id": product_id, "product_name": p.name,
            "discount_percent": discount_percent,
            "discount_amount_inr": discount_amount,
            "original_price": p.price, "final_price": final_unit_price,
            "policy_validated": True, "policy_max": effective_max,
        })
    ))
    db.commit()

    return {
        "applied": True,
        "product_name": p.name,
        "discount_percent": discount_percent,
        "discount_amount_inr": discount_amount,
        "original_price": p.price,
        "final_unit_price": final_unit_price,
        "policy_approved": True,
    }


def create_checkout_order(db: Session, session_id: int) -> dict:
    """
    EXECUTOR: Create a Razorpay Order for Standard Checkout.

    This is the executor step — comes AFTER the customer confirms purchase.
    Creates a server-side Razorpay order, returns the order_id and amount
    for the frontend to open checkout.js.

    LLM flow: customer says "yes, proceed" → agent calls this tool →
    frontend receives order details → opens Razorpay modal → customer pays →
    frontend calls /verify-payment → backend verifies signature → audit.
    """
    from backend.execution.razorpay_client import get_razorpay_client

    items = db.query(SessionCart).filter(SessionCart.session_id == session_id).all()
    if not items:
        return {"error": "Cart is empty — cannot create order"}

    session = db.query(ConversationSession).filter(ConversationSession.id == session_id).first()
    if not session:
        return {"error": "Session not found"}

    # Calculate totals
    original_paise = 0
    final_paise    = 0
    discount_paise = 0
    items_snapshot = []

    for item in items:
        p = db.query(Product).filter(Product.id == item.product_id).first()
        orig    = int(item.unit_price * item.quantity * 100)
        final   = int(item.final_unit_price * item.quantity * 100)
        disc    = orig - final
        original_paise += orig
        final_paise    += final
        discount_paise += disc
        items_snapshot.append({
            "product_id": item.product_id, "name": p.name if p else "Unknown",
            "quantity": item.quantity, "unit_price": item.unit_price,
            "discount_percent": item.discount_percent,
            "final_unit_price": item.final_unit_price,
        })

    if final_paise <= 0:
        return {"error": "Order amount must be greater than zero"}

    # Create Razorpay Order (Standard Checkout — not a Payment Link)
    client = get_razorpay_client()
    notes  = {
        "session_key":    session.session_key,
        "customer_name":  session.customer_name or "Guest",
        "items":          str(len(items_snapshot)),
    }

    try:
        rz_order = client.create_order(amount_paise=final_paise, notes=notes)
    except Exception as e:
        return {"error": f"Razorpay order creation failed: {str(e)}", "fail_closed": True}

    # Persist order
    order = ConversationOrder(
        session_id=session_id,
        razorpay_order_id=rz_order["id"],
        amount_paise=final_paise,
        discount_paise=discount_paise,
        original_paise=original_paise,
        items_json=json.dumps(items_snapshot),
        status="created",
    )
    db.add(order)
    db.commit()

    # Audit
    db.add(AuditLog(
        session_id=session_id,
        event_type="CHECKOUT_ORDER_CREATED",
        payload_json=json.dumps({
            "razorpay_order_id": rz_order["id"],
            "amount_paise":     final_paise,
            "amount_inr":       round(final_paise / 100, 2),
            "discount_paise":   discount_paise,
            "items":            items_snapshot,
            "provider":         "Razorpay", "mode": "test",
        })
    ))
    db.commit()

    return {
        "order_created": True,
        "razorpay_order_id":    rz_order["id"],
        "amount_paise":         final_paise,
        "amount_inr":           round(final_paise / 100, 2),
        "discount_inr":         round(discount_paise / 100, 2),
        "original_inr":         round(original_paise / 100, 2),
        "items":                items_snapshot,
        "checkout_action":      "OPEN_RAZORPAY_CHECKOUT",
        "message":              (
            f"Order created for ₹{final_paise/100:,.0f}. "
            "Opening payment checkout now."
        )
    }


# ── Serialisation helpers ──────────────────────────────────────────────────────

def _product_summary(p: Product) -> dict:
    attrs = json.loads(p.attributes_json or "{}")
    tags  = json.loads(p.tags_json  or "[]")
    return {
        "id": p.id, "name": p.name, "brand": p.brand,
        "category": p.category, "price": p.price,
        "in_stock": p.inventory_count > 0, "inventory": p.inventory_count,
        "description": p.description,
        "key_specs": _key_specs(attrs),
        "tags": tags,
    }


def _product_detail(p: Product) -> dict:
    attrs  = json.loads(p.attributes_json  or "{}")
    compat = json.loads(p.compatible_with_json or "[]")
    tags   = json.loads(p.tags_json  or "[]")
    return {
        "id": p.id, "name": p.name, "brand": p.brand,
        "category": p.category, "price": p.price,
        "in_stock": p.inventory_count > 0, "inventory": p.inventory_count,
        "description": p.description,
        "attributes": attrs,
        "compatible_product_ids": compat,
        "tags": tags,
        "discount_ceiling_percent": p.discount_ceiling,
    }


def _key_specs(attrs: dict) -> dict:
    """Return only the most human-relevant specs for a summary view."""
    priority = ["ram_gb", "storage_gb", "battery_h", "battery_days", "battery_mah",
                "processor", "gpu", "display_inch", "weight_kg", "anc",
                "water_resistance", "connectivity"]
    return {k: attrs[k] for k in priority if k in attrs}


# ── Phase 2 — New agent tools ──────────────────────────────────────────────────

def get_product_alternatives(db: Session, session_id: int, product_id: int) -> dict:
    """
    Returns substitute products for a given product.
    If the product is out of stock, automatically flags this and surfaces substitutes.
    Includes price_delta and key_tradeoffs for each alternative so the agent
    can explain the choice without hallucinating specifications.

    The agent MUST use this tool (or check_inventory) before committing to
    an out-of-stock product. Do not guess availability.
    """
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        return {"error": f"Product {product_id} not found"}

    out_of_stock = (p.inventory_count or 0) == 0
    sub_ids = json.loads(p.substitute_ids_json or "[]")

    if not sub_ids:
        return {
            "product_id":   product_id,
            "product_name": p.name,
            "out_of_stock": out_of_stock,
            "alternatives": [],
            "message": "No alternatives configured. Suggest browsing a different category."
        }

    subs = db.query(Product).filter(Product.id.in_(sub_ids)).all()
    alternatives = []
    for s in subs:
        price_delta = round(s.price - p.price, 2)
        orig_attrs = json.loads(p.attributes_json or "{}")
        sub_attrs  = json.loads(s.attributes_json or "{}")
        tradeoffs  = []

        if price_delta < 0:
            tradeoffs.append(f"₹{abs(price_delta):,.0f} cheaper")
        elif price_delta > 0:
            tradeoffs.append(f"₹{price_delta:,.0f} more expensive")

        for key, label, unit, higher_is_better in [
            ("ram_gb", "RAM", "GB", True), ("storage_gb", "Storage", "GB", True),
            ("battery_h", "Battery", "h", True), ("battery_days", "Battery", "d", True),
            ("weight_kg", "Weight", "kg", False), ("camera_main_mp", "Camera", "MP", True),
        ]:
            ov, sv = orig_attrs.get(key), sub_attrs.get(key)
            if ov is not None and sv is not None and ov != sv:
                if higher_is_better:
                    desc = f"Better {label}" if sv > ov else f"Lower {label}"
                else:
                    desc = "Lighter" if sv < ov and key == "weight_kg" else f"Lower {label}"
                tradeoffs.append(f"{desc} ({sv}{unit} vs {ov}{unit})")

        if "anc" in orig_attrs and "anc" in sub_attrs:
            if orig_attrs["anc"] and not sub_attrs["anc"]:
                tradeoffs.append("No Active Noise Cancellation")
            elif not orig_attrs["anc"] and sub_attrs["anc"]:
                tradeoffs.append("Has Active Noise Cancellation")

        alternatives.append({
            **_product_summary(s),
            "price_delta":     price_delta,
            "price_delta_pct": round((price_delta / p.price) * 100, 1) if p.price else 0,
            "direction":       "cheaper" if price_delta < 0 else "premium",
            "in_stock":        (s.inventory_count or 0) > 0,
            "key_tradeoffs":   tradeoffs[:4],
        })

    alternatives.sort(key=lambda a: a["price_delta"])

    return {
        "product_id":   product_id,
        "product_name": p.name,
        "out_of_stock": out_of_stock,
        "alternatives": alternatives,
        "agent_note":   "Present 1-2 alternatives with their tradeoffs. Do not list all options at once."
    }


def check_inventory(db: Session, session_id: int, product_id: int) -> dict:
    """
    Check inventory for a product before recommending it.
    If out of stock, automatically returns alternatives so the agent can pivot.

    Call this before committing to a product recommendation, especially
    when the customer names a specific product.
    """
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        return {"error": f"Product {product_id} not found", "in_stock": False}

    in_stock = (p.inventory_count or 0) > 0
    result = {
        "product_id":       product_id,
        "product_name":     p.name,
        "in_stock":         in_stock,
        "inventory_count":  p.inventory_count or 0,
    }

    if not in_stock:
        # Auto-surface alternatives when OOS
        alts = get_product_alternatives(db, session_id, product_id)
        result["alternatives"] = alts.get("alternatives", [])
        result["agent_note"] = (
            f"'{p.name}' is out of stock. "
            "Present alternatives from the alternatives list with their tradeoffs. "
            "Do NOT simply say 'out of stock' — pivot to the best available alternative."
        )

    return result


def get_product_bundle(db: Session, session_id: int, product_id: int) -> dict:
    """
    Returns the product + all compatible complementary items as a suggested bundle.
    Provides bundle_total and per-item breakdown.

    Use this when a customer confirms they want a product and you want to
    suggest a complete setup. Present 1-2 top accessories, not all of them.
    """
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        return {"error": f"Product {product_id} not found"}

    compat_ids = json.loads(p.compatible_with_json or "[]")
    bundle_items = []
    bundle_total = p.price

    if compat_ids:
        companions = db.query(Product).filter(
            Product.id.in_(compat_ids),
            Product.inventory_count > 0,
        ).all()
        for c in companions:
            bundle_items.append(_product_summary(c))
            bundle_total += c.price

    return {
        "anchor_product":    _product_summary(p),
        "bundle_items":      bundle_items,
        "bundle_total":      round(bundle_total, 2),
        "accessories_total": round(bundle_total - p.price, 2),
        "agent_note":        "Suggest 1-2 most relevant accessories naturally, not all at once.",
    }



COMMERCE_TOOL_DECLARATIONS = [
    genai.protos.Tool(function_declarations=[
        genai.protos.FunctionDeclaration(
            name="search_catalog",
            description="Search the product catalog by keyword, category, price range, or tags. Use this to find products matching a customer's stated needs.",
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                properties={
                    "query":    genai.protos.Schema(type=genai.protos.Type.STRING, description="Keyword search across name, description, brand"),
                    "category": genai.protos.Schema(type=genai.protos.Type.STRING, description="Product category (e.g. Laptops, Audio, Wearables)"),
                    "max_price": genai.protos.Schema(type=genai.protos.Type.NUMBER, description="Maximum price in INR"),
                    "min_price": genai.protos.Schema(type=genai.protos.Type.NUMBER, description="Minimum price in INR"),
                    "limit":    genai.protos.Schema(type=genai.protos.Type.INTEGER, description="Max results to return (default 8)"),
                }
            )
        ),
        genai.protos.FunctionDeclaration(
            name="get_product",
            description="Get full product details including all specifications, compatibility, and pricing for a specific product ID.",
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                required=["product_id"],
                properties={"product_id": genai.protos.Schema(type=genai.protos.Type.INTEGER)}
            )
        ),
        genai.protos.FunctionDeclaration(
            name="compare_products",
            description="Compare multiple products side by side on their specifications. Use when a customer wants to choose between options.",
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                required=["product_ids"],
                properties={"product_ids": genai.protos.Schema(
                    type=genai.protos.Type.ARRAY,
                    items=genai.protos.Schema(type=genai.protos.Type.INTEGER),
                    description="List of product IDs to compare"
                )}
            )
        ),
        genai.protos.FunctionDeclaration(
            name="get_cross_sells",
            description="Get products that are compatible with or commonly bought together with a given product. Use for upsell/cross-sell recommendations.",
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                required=["product_id"],
                properties={"product_id": genai.protos.Schema(type=genai.protos.Type.INTEGER)}
            )
        ),
        genai.protos.FunctionDeclaration(
            name="get_merchant_policy_for_commerce",
            description="Get the merchant's discount policy limits. Always call this before making any discount offer so you know what you are authorised to offer.",
            parameters=genai.protos.Schema(type=genai.protos.Type.OBJECT, properties={})
        ),
        genai.protos.FunctionDeclaration(
            name="get_session_cart",
            description="Get the current contents of the customer's cart for this session.",
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                required=["session_id"],
                properties={"session_id": genai.protos.Schema(type=genai.protos.Type.INTEGER)}
            )
        ),
        genai.protos.FunctionDeclaration(
            name="add_to_cart",
            description="Add a product to the customer's cart at full price. Use this when the customer selects a product.",
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                required=["session_id", "product_id"],
                properties={
                    "session_id": genai.protos.Schema(type=genai.protos.Type.INTEGER),
                    "product_id": genai.protos.Schema(type=genai.protos.Type.INTEGER),
                    "quantity":   genai.protos.Schema(type=genai.protos.Type.INTEGER, description="Quantity, default 1"),
                }
            )
        ),
        genai.protos.FunctionDeclaration(
            name="remove_from_cart",
            description="Remove a product from the customer's cart.",
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                required=["session_id", "product_id"],
                properties={
                    "session_id": genai.protos.Schema(type=genai.protos.Type.INTEGER),
                    "product_id": genai.protos.Schema(type=genai.protos.Type.INTEGER),
                }
            )
        ),
        genai.protos.FunctionDeclaration(
            name="calculate_offer",
            description=(
                "POLICY CHECK: Calculate what discount is actually allowed on a product. "
                "ALWAYS call this before quoting any discount to a customer. "
                "Returns the policy-bounded discount — you must communicate this boundary to the customer "
                "if their request exceeds it. Never quote a discount you haven't verified with this tool."
            ),
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                required=["session_id", "product_id", "requested_discount_percent"],
                properties={
                    "session_id":  genai.protos.Schema(type=genai.protos.Type.INTEGER),
                    "product_id":  genai.protos.Schema(type=genai.protos.Type.INTEGER),
                    "requested_discount_percent": genai.protos.Schema(
                        type=genai.protos.Type.NUMBER,
                        description="The discount percent the customer is asking for (or that you want to offer)"
                    ),
                }
            )
        ),
        genai.protos.FunctionDeclaration(
            name="apply_discount_to_cart",
            description=(
                "EXECUTOR: Apply a policy-validated discount to a cart item. "
                "Only call this AFTER calculate_offer has confirmed the discount is within policy, "
                "AND the customer has explicitly agreed to the discounted price. "
                "This is an irreversible cart mutation."
            ),
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                required=["session_id", "product_id", "discount_percent"],
                properties={
                    "session_id":       genai.protos.Schema(type=genai.protos.Type.INTEGER),
                    "product_id":       genai.protos.Schema(type=genai.protos.Type.INTEGER),
                    "discount_percent": genai.protos.Schema(type=genai.protos.Type.NUMBER),
                }
            )
        ),
        genai.protos.FunctionDeclaration(
            name="create_checkout_order",
            description=(
                "EXECUTOR: Create a Razorpay payment order for the current cart. "
                "Call this ONLY when the customer has explicitly confirmed they want to proceed with payment. "
                "Returns a razorpay_order_id that the frontend will use to open the payment modal. "
                "This is the point of no return — cart is locked for payment."
            ),
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                required=["session_id"],
                properties={"session_id": genai.protos.Schema(type=genai.protos.Type.INTEGER)}
            )
        ),
        genai.protos.FunctionDeclaration(
            name="get_product_alternatives",
            description=(
                "Get substitute/alternative products for a given product. "
                "ALWAYS call this when: (1) a product is out of stock, (2) the customer says the price is too high, "
                "(3) the customer asks 'what else do you have?'. "
                "Returns alternatives with price deltas and key tradeoffs."
            ),
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                required=["session_id", "product_id"],
                properties={
                    "session_id": genai.protos.Schema(type=genai.protos.Type.INTEGER),
                    "product_id": genai.protos.Schema(type=genai.protos.Type.INTEGER),
                }
            )
        ),
        genai.protos.FunctionDeclaration(
            name="check_inventory",
            description=(
                "Check if a specific product is in stock before recommending it. "
                "If out of stock, automatically returns alternatives. "
                "Call this when the customer mentions a specific product by name."
            ),
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                required=["session_id", "product_id"],
                properties={
                    "session_id": genai.protos.Schema(type=genai.protos.Type.INTEGER),
                    "product_id": genai.protos.Schema(type=genai.protos.Type.INTEGER),
                }
            )
        ),
        genai.protos.FunctionDeclaration(
            name="get_product_bundle",
            description=(
                "Get a product together with its compatible accessories as a suggested bundle. "
                "Use this after a customer confirms they want a product to suggest a complete setup. "
                "Present 1-2 top accessories naturally — not all at once."
            ),
            parameters=genai.protos.Schema(
                type=genai.protos.Type.OBJECT,
                required=["session_id", "product_id"],
                properties={
                    "session_id": genai.protos.Schema(type=genai.protos.Type.INTEGER),
                    "product_id": genai.protos.Schema(type=genai.protos.Type.INTEGER),
                }
            )
        ),
    ])
]


def dispatch_commerce_tool(db: Session, session_id: int, tool_name: str, args: dict) -> dict:
    """Route a tool call to the correct commerce tool function."""
    dispatch = {
        "search_catalog":                lambda: search_catalog(db, **{k: v for k, v in args.items() if k in ["query", "category", "max_price", "min_price", "tags", "limit"]}),
        "get_product":                   lambda: get_product(db, args.get("product_id")),
        "compare_products":              lambda: compare_products(db, args.get("product_ids", [])),
        "get_cross_sells":               lambda: get_cross_sells(db, args.get("product_id")),
        "get_merchant_policy_for_commerce": lambda: get_merchant_policy_for_commerce(db),
        "get_session_cart":              lambda: get_session_cart(db, session_id),
        "add_to_cart":                   lambda: add_to_cart(db, session_id, args.get("product_id"), args.get("quantity", 1)),
        "remove_from_cart":              lambda: remove_from_cart(db, session_id, args.get("product_id")),
        "calculate_offer":               lambda: calculate_offer(db, session_id, args.get("product_id"), args.get("requested_discount_percent") if args.get("requested_discount_percent") is not None else args.get("requested_percent", 0)),
        "apply_discount_to_cart":        lambda: apply_discount_to_cart(db, session_id, args.get("product_id"), args.get("discount_percent", 0)),
        "create_checkout_order":         lambda: create_checkout_order(db, session_id),
        # Phase 2 — new tools
        "get_product_alternatives":      lambda: get_product_alternatives(db, session_id, args.get("product_id")),
        "check_inventory":               lambda: check_inventory(db, session_id, args.get("product_id")),
        "get_product_bundle":            lambda: get_product_bundle(db, session_id, args.get("product_id")),
    }

    handler = dispatch.get(tool_name)
    if not handler:
        return {"error": f"Unknown tool: {tool_name}"}
    try:
        return handler()
    except Exception as e:
        return {"error": f"Tool {tool_name} failed: {str(e)}"}

