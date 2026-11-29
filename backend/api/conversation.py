import hmac, hashlib, json, uuid, logging, time
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from sqlalchemy.orm import Session
from backend.db.database import get_db
from backend.db.models import (
    ConversationSession, ConversationMessage, SessionCart,
    ConversationOrder, AuditLog, Product
)
from backend.agent.commerce_agent import run_commerce_turn
from backend.agent.commerce_tools import get_session_cart
from backend.config import settings

# Phase 2A/2B — Intelligence Layer (imported lazily only when feature flag is on)
# Phase 2C — CIM Pipeline: three-tier cascade (Rules → TF-IDF+SVC → MiniLM ONNX)
if settings.INTELLIGENCE_LAYER:
    from backend.intelligence import get_parser, CommerceParser
    from backend.agent.local_executor import execute_locally
    from backend.db.database import SessionLocal as _StartupDB

    # Load product catalog into entity extractor at startup so name→ID resolution works
    def _load_catalog_into_parser(parser):
        try:
            db = _StartupDB()
            products = db.query(Product).all()
            known = [(p.name, p.id) for p in products]
            parser._extractor.load_products(known)
            logger_startup = logging.getLogger(__name__)
            logger_startup.info("intelligence: loaded %d products into entity extractor", len(known))
        except Exception as e:
            logging.getLogger(__name__).warning("intelligence: catalog load failed — %s", e)
        finally:
            db.close()

    if settings.ML_INTELLIGENCE:
        # Phase 2C: build three-tier CIM cascade
        from backend.intelligence.cim_pipeline import CIMPipeline
        from backend.intelligence.ml_classifier import MLIntentClassifier
        from backend.intelligence.semantic_classifier import SemanticIntentClassifier

        _ml_clf = MLIntentClassifier()
        _ml_clf.load(settings.ML_TIER2_MODEL)

        _sem_clf = SemanticIntentClassifier()
        _sem_clf.load(settings.ML_TIER3_ONNX, settings.ML_TIER3_HEAD)

        _rule_parser = get_parser()
        _load_catalog_into_parser(_rule_parser)

        _pipeline = CIMPipeline(
            rule_parser=_rule_parser,
            ml_classifier=_ml_clf if _ml_clf.is_loaded else None,
            semantic_classifier=_sem_clf if _sem_clf.is_loaded else None,
        )
        # Expose as _parser for compatibility with code below
        _parser = _pipeline
    else:
        # Phase 2A/2B: rule-only parser
        _parser: CommerceParser = get_parser()
        _load_catalog_into_parser(_parser)
else:
    _parser = None  # type: ignore[assignment]


logger = logging.getLogger(__name__)
router = APIRouter(prefix='/api/conversation', tags=['conversation'])



# ---- Pydantic request models -------------------------------------------------

class StartSessionRequest(BaseModel):
    customer_name:  Optional[str] = None
    customer_email: Optional[str] = None
    customer_phone: Optional[str] = None


class MessageRequest(BaseModel):
    content: str


class VerifyPaymentRequest(BaseModel):
    razorpay_payment_id: str
    razorpay_order_id:   str
    razorpay_signature:  str


class CartAddRequest(BaseModel):
    product_id: int
    quantity:   int = 1


# ---- POST /api/conversation/start -------------------------------------------

@router.post('/start')
def start_session(body: StartSessionRequest = StartSessionRequest(), db: Session = Depends(get_db)):
    session = ConversationSession(
        session_key    = uuid.uuid4().hex,
        customer_name  = body.customer_name,
        customer_email = body.customer_email,
        customer_phone = body.customer_phone,
        status         = 'active',
    )
    db.add(session)
    db.flush()  # populate session.id before creating the message

    greeting = (
        "Hi! I'm your AI shopping assistant. "
        "What are you looking for today? "
        "I can help you find laptops, audio gear, accessories, and more."
    )
    initial_msg = ConversationMessage(
        session_id = session.id,
        role       = 'agent',
        content    = greeting,
    )
    db.add(initial_msg)
    db.commit()

    return {
        'session_key':     session.session_key,
        'session_id':      session.id,
        'initial_message': greeting,
    }


# ---- POST /api/conversation/{session_key}/message ---------------------------

@router.post('/{session_key}/message')
def send_message(session_key: str, body: MessageRequest, db: Session = Depends(get_db)):
    session = db.query(ConversationSession).filter(
        ConversationSession.session_key == session_key
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail='Session not found')

    if session.status in ['paid']:
        raise HTTPException(status_code=400, detail='Session is complete — payment already verified.')

    # 1. Save user message
    db.add(ConversationMessage(
        session_id = session.id,
        role       = 'user',
        content    = body.content,
    ))
    db.commit()

    # ── Phase 2A/2B/2C: Load conversation context FIRST ───────────────────────
    # ConversationContext is loaded before parsing so the CIM pipeline can
    # use context features ([CTX:NEG], [CTX:HAS_OFFER], etc.) for context-aware
    # ML classification (Phase 2C). In Phase 2A/2B, context is used only after
    # parsing — this reordering is safe and backward-compatible.
    from backend.intelligence.context import get_context
    from backend.agent.llm_context_builder import (
        update_negotiation_from_offer, mark_negotiation_accepted,
        sanitize_tool_calls_for_api,
    )
    conv_ctx = get_context(session.id)

    # ── Phase 2A/2C: Intelligence Layer + CIM Pipeline ─────────────────────────
    parse_result   = None
    routed_locally = False
    parse_ms       = 0.0
    routing_tier   = "llm"   # default; overridden by router below

    if settings.INTELLIGENCE_LAYER and _parser is not None:
        _parse_t0 = time.perf_counter()

        # Load current catalog into the parser so product names resolve to IDs.
        # This is a fast DB query (22 rows, indexed); result is used only for
        # fuzzy name→ID matching in EntityExtractor.
        try:
            catalog_rows = db.query(Product.name, Product.id).all()
            _parser.load_catalog([(name, pid) for name, pid in catalog_rows])
        except Exception as _ce:
            logger.warning("intelligence: catalog load failed — %s", _ce)

        # Pass conversation context to CIMPipeline for context-aware ML classification.
        # CommerceParser.parse() ignores the ctx kwarg (backward-compatible).
        if settings.ML_INTELLIGENCE:
            parse_result = _parser.parse(body.content, ctx=conv_ctx)
        else:
            parse_result = _parser.parse(body.content)
        parse_ms = round((time.perf_counter() - _parse_t0) * 1000, 3)

        # Log routing tier (rule/ml_tier2/ml_tier3 for CIMPipeline, rule for CommerceParser)
        tier_used = getattr(parse_result, "tier_used", "rule")
        logger.debug(
            "intelligence[%s]: intent=%s conf=%.2f local=%s (%.2fms)",
            tier_used, parse_result.intent.value, parse_result.confidence,
            parse_result.can_handle_locally, parse_ms,
        )

    # ── Phase 2B: Update context with current intent ───────────────────────────
    # Update context with current intent (best-effort from parser)
    if parse_result is not None:
        conv_ctx.record_intent(parse_result.intent, parse_result.is_certain)
        # Record any product ID resolved by the parser
        if parse_result.entities.product_id is not None:
            conv_ctx.record_product_mention(
                parse_result.entities.product_id,
                parse_result.entities.product_name,
            )

    # ── Phase 2B: Three-tier routing ────────────────────────────────────────────
    from backend.intelligence.router import decide_routing, Routing
    from backend.intelligence.response_templates import (
        do_nothing_reply, clarify_which_product,
        clarify_no_product_context, clarify_discount_no_product, clarify_intent,
    )

    _agent_t0 = time.perf_counter()
    result = None

    if settings.INTELLIGENCE_LAYER and parse_result is not None:
        routing_decision = decide_routing(parse_result, conv_ctx, body.content)
        routing_tier = routing_decision.routing.value

        if routing_decision.routing == Routing.DO_NOTHING:
            result = do_nothing_reply()
            routed_locally = True

        elif routing_decision.routing == Routing.CLARIFY:
            ct = routing_decision.clarify_type
            if ct == "no_product":
                result = clarify_no_product_context()
            elif ct == "which_product":
                # Enrich candidate list with names from DB if available
                raw_candidates = routing_decision.product_candidates or []
                enriched = []
                for c in raw_candidates:
                    pid = c.get("id")
                    if pid:
                        from backend.db.models import Product as ProductModel
                        p = db.query(ProductModel).filter(ProductModel.id == pid).first()
                        enriched.append({"id": pid, "name": p.name if p else f"Product {pid}"})
                result = clarify_which_product(enriched)
            elif ct == "discount_no_product":
                result = clarify_discount_no_product()
            else:
                result = clarify_intent(body.content)
            routed_locally = True

        elif routing_decision.routing == Routing.HIGH_LOCAL:
            # Attempt deterministic local execution
            result = execute_locally(db, session.id, parse_result)
            if result is not None:
                routed_locally = True
            else:
                # execute_locally returned None — missing entities; fall through to LLM
                routing_tier = "llm"

    if result is None:
        # LLM path — pass conversation context for negotiation state injection
        result = run_commerce_turn(db, session, body.content, ctx=conv_ctx)

    # Safeguard: never return an empty reply to the frontend
    if not (result.get("reply") or "").strip():
        if result.get("tool_calls"):
            result["reply"] = "I've updated your cart for you! Let me know if you're ready to checkout or need anything else."
        else:
            result["reply"] = "I'm here to help! Let me know what you'd like to do next."

    _llm_latency_ms = round((time.perf_counter() - _agent_t0) * 1000, 1)


    # ── Phase 2B: Update NegotiationState from tool results ────────────────────
    # After the LLM turn, scan tool_calls for calculate_offer results and
    # update the in-memory NegotiationState. This is what gives Turn 2+ the
    # "prior offer was ₹6,399" context.
    for tc in result.get("tool_calls", []):
        tool_name = tc.get("tool_name", "")
        raw_result = tc.get("result", {})

        if tool_name == "calculate_offer" and isinstance(raw_result, dict) and not raw_result.get("error"):
            product_id   = raw_result.get("product_id")
            product_name = raw_result.get("product_name", "")
            orig_price   = raw_result.get("original_price", 0.0)
            # Extract what the customer requested (from tool args)
            args = tc.get("args", {})
            requested_pct = args.get("requested_discount_percent") or args.get("requested_percent", 0.0)
            if product_id:
                update_negotiation_from_offer(
                    ctx=conv_ctx,
                    product_id=product_id,
                    product_name=product_name,
                    regular_price=orig_price,
                    calculate_offer_raw_result=raw_result,
                    customer_requested_percent=requested_pct,
                )
                # Also record as mentioned product
                conv_ctx.record_product_mention(product_id, product_name)

        elif tool_name == "apply_discount_to_cart" and isinstance(raw_result, dict):
            if raw_result.get("applied"):
                product_id = raw_result.get("product_id") or tc.get("args", {}).get("product_id")
                if product_id:
                    mark_negotiation_accepted(conv_ctx, product_id)

        elif tool_name == "add_to_cart" and isinstance(raw_result, dict):
            pid = raw_result.get("product_id") or tc.get("args", {}).get("product_id")
            if pid:
                conv_ctx.record_product_mention(pid)

        elif tool_name == "search_catalog" and isinstance(raw_result, dict):
            products = raw_result.get("products", [])
            if products:
                conv_ctx.record_search_results([p["id"] for p in products if "id" in p])

    # 3. Save agent reply
    db.add(ConversationMessage(
        session_id = session.id,
        role       = 'agent',
        content    = result['reply'],
    ))
    db.commit()

    # 4. Save tool calls (full args + result for audit; args stripped from API response below)
    for tc in result.get('tool_calls', []):
        db.add(ConversationMessage(
            session_id       = session.id,
            role             = 'tool_call',
            content          = tc.get('tool_name', ''),
            tool_name        = tc.get('tool_name'),
            tool_args_json   = json.dumps(tc.get('args', {})),
            tool_result_json = json.dumps(tc.get('result', {})),
        ))
    db.commit()

    # 5. Get updated cart
    cart = get_session_cart(db, session.id)

    # 6. If checkout order was created, advance session status
    if result.get('checkout_order'):
        session.status = 'checkout'

    # 7. Touch updated_at
    session.updated_at = datetime.utcnow()
    db.commit()

    return {
        'reply':           result['reply'],
        'cart':            cart,
        'checkout_order':  result.get('checkout_order'),
        # Strip tool args from API response — args stay in DB for audit,
        # but must not be sent to the frontend (may contain internal policy fields)
        'tool_calls':      sanitize_tool_calls_for_api(result.get('tool_calls', [])),
        'session_status':  session.status,
        # Phase A instrumentation fields (unchanged)
        'provider':        result.get('provider', 'unknown'),
        'llm_latency_ms':  _llm_latency_ms,
        'tool_count':      len(result.get('tool_calls', [])),
        # Phase 2A intelligence layer fields
        'routed_locally':  routed_locally,
        'parse_intent':    parse_result.intent.value if parse_result else None,
        'parse_confidence': round(parse_result.confidence, 3) if parse_result else None,
        'parse_ms':        parse_ms,
        # Phase 2B routing observability
        'routing_tier':    routing_tier,
    }


# ---- GET /api/conversation/{session_key}/cart --------------------------------

@router.get('/{session_key}/cart')
def get_cart(session_key: str, db: Session = Depends(get_db)):
    session = db.query(ConversationSession).filter(
        ConversationSession.session_key == session_key
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail='Session not found')

    cart = get_session_cart(db, session.id)
    return cart


# ---- POST /api/conversation/{session_key}/cart/add --------------------------

@router.post('/{session_key}/cart/add')
def add_to_cart_direct(session_key: str, body: CartAddRequest, db: Session = Depends(get_db)):
    """
    Direct cart add — used by the storefront (/store) without going through the agent.
    Skips the LLM turn entirely for traditional browse-and-add flow.

    Source is recorded as 'storefront' so the audit trail can distinguish
    AI-assisted vs. traditional commerce sessions (Phase 3 AI Buyer will use 'ai_buyer').

    Still calls add_to_cart() from commerce_tools — same inventory check,
    same cart structure, same checkout/payment/audit infrastructure.
    """
    session = db.query(ConversationSession).filter(
        ConversationSession.session_key == session_key
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail='Session not found')

    if session.status == 'paid':
        raise HTTPException(status_code=400, detail='Session is already paid.')

    from backend.db.models import Product

    product = db.query(Product).filter(Product.id == body.product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail=f'Product {body.product_id} not found')

    if (product.inventory_count or 0) < body.quantity:
        raise HTTPException(
            status_code=400,
            detail=f'Only {product.inventory_count} unit(s) of "{product.name}" available'
        )

    # Check if already in cart — update quantity
    existing = db.query(SessionCart).filter(
        SessionCart.session_id == session.id,
        SessionCart.product_id == body.product_id,
    ).first()

    if existing:
        existing.quantity += body.quantity
        db.commit()
        action = 'quantity_updated'
    else:
        item = SessionCart(
            session_id      = session.id,
            product_id      = body.product_id,
            quantity        = body.quantity,
            unit_price      = product.price,
            discount_amount = 0.0,
            discount_percent= 0.0,
            final_unit_price= product.price,
            policy_approved = True,
            source          = 'storefront',
        )
        db.add(item)
        db.commit()
        action = 'added'

    session.updated_at = datetime.utcnow()
    db.commit()

    cart = get_session_cart(db, session.id)
    return {
        'action':     action,
        'product_id': body.product_id,
        'name':       product.name,
        'unit_price': product.price,
        'cart':       cart,
    }


# ---- DELETE /api/conversation/{session_key}/cart/{product_id} ----------------

@router.delete('/{session_key}/cart/{product_id}')
def remove_cart_item(session_key: str, product_id: int, db: Session = Depends(get_db)):
    """Remove a specific product from the storefront cart."""
    session = db.query(ConversationSession).filter(
        ConversationSession.session_key == session_key
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail='Session not found')

    item = db.query(SessionCart).filter(
        SessionCart.session_id == session.id,
        SessionCart.product_id == product_id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail='Item not in cart')

    db.delete(item)
    session.updated_at = datetime.utcnow()
    db.commit()

    cart = get_session_cart(db, session.id)
    return {'removed': True, 'product_id': product_id, 'cart': cart}


# ---- POST /api/conversation/{session_key}/checkout ---------------------------

@router.post('/{session_key}/checkout')
def get_checkout_details(session_key: str, db: Session = Depends(get_db)):
    """
    Called by the frontend to open Razorpay checkout.js.

    If the agent already called create_checkout_order, returns that order.
    If not (agent failed mid-turn), auto-creates the Razorpay order from the
    current cart so 'PROCEED TO PAY' always works.
    """
    session = db.query(ConversationSession).filter(
        ConversationSession.session_key == session_key
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail='Session not found')

    # Look for an existing pending order AND verify it matches current cart
    order = (
        db.query(ConversationOrder)
        .filter(
            ConversationOrder.session_id == session.id,
            ConversationOrder.status     == 'created',
        )
        .order_by(ConversationOrder.created_at.desc())
        .first()
    )

    # Always compute the current cart total to verify the order is still valid
    cart_items = db.query(SessionCart).filter(SessionCart.session_id == session.id).all()
    if not cart_items:
        raise HTTPException(status_code=400, detail='Cart is empty — nothing to check out.')

    cart_subtotal_paise = 0
    cart_discount_paise = 0
    items_snapshot      = []
    for item in cart_items:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        name = product.name if product else f"Product {item.product_id}"
        orig_paise  = int(item.unit_price * 100)
        disc_paise  = int(item.discount_amount * item.quantity * 100)
        final_paise_item = int(item.final_unit_price * item.quantity * 100)
        qty = item.quantity
        cart_subtotal_paise += orig_paise * qty
        cart_discount_paise += disc_paise
        items_snapshot.append({
            "product_id":       item.product_id,
            "name":             name,
            "quantity":         qty,
            "unit_price":       item.unit_price,
            "discount_percent": item.discount_percent,
            "discount_amount":  item.discount_amount,
            "final_unit_price": item.final_unit_price,
        })
    cart_final_paise = cart_subtotal_paise - cart_discount_paise

    if cart_final_paise <= 0:
        raise HTTPException(status_code=400, detail='Cart total is zero — cannot process payment.')

    # Reuse the existing order ONLY if its amount exactly matches the current cart total
    if order and order.amount_paise == cart_final_paise:
        pass  # existing order is still valid — reuse it
    else:
        # Create (or recreate) the Razorpay order with the current cart total
        # This handles: new sessions, cart additions after order was created, discounts applied after order
        if order:
            # Mark old order as superseded so it doesn't interfere
            order.status = 'superseded'
            db.commit()

        from backend.execution.razorpay_client import get_razorpay_client
        import json as _json

        try:
            client   = get_razorpay_client()
            rz_order = client.create_order(
                amount_paise=cart_final_paise,
                notes={"session_key": session_key, "source": "checkout_button"},
            )
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Razorpay order creation failed: {str(e)}")

        order = ConversationOrder(
            session_id         = session.id,
            razorpay_order_id  = rz_order["id"],
            amount_paise       = cart_final_paise,
            original_paise     = cart_subtotal_paise,
            discount_paise     = cart_discount_paise,
            status             = "created",
            items_json         = _json.dumps(items_snapshot),
        )
        db.add(order)
        session.status = "checkout"
        db.commit()
        db.refresh(order)


    return {
        'razorpay_order_id': order.razorpay_order_id,
        'amount_paise':      order.amount_paise,
        'amount_inr':        round(order.amount_paise / 100, 2),
        'discount_inr':      round(getattr(order, 'discount_paise', 0) / 100, 2),
        'key_id':            settings.RAZORPAY_KEY_ID,
        'session_key':       session_key,
        'customer_name':     session.customer_name or 'Guest',
        'customer_email':    session.customer_email or '',
    }


# ---- POST /api/conversation/{session_key}/verify-payment --------------------

@router.post('/{session_key}/verify-payment')
def verify_payment(session_key: str, body: VerifyPaymentRequest, db: Session = Depends(get_db)):
    """
    Verifies Razorpay payment signature server-side.
    This is the ONLY place that marks an order as paid.
    The frontend signature alone is never trusted.
    """
    session = db.query(ConversationSession).filter(
        ConversationSession.session_key == session_key
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail='Session not found')

    order = db.query(ConversationOrder).filter(
        ConversationOrder.razorpay_order_id == body.razorpay_order_id
    ).first()
    if not order:
        raise HTTPException(status_code=404, detail='Order not found')

    # Idempotency guard — if already verified, return success without re-writing
    if order.status == 'paid' and order.signature_verified:
        return {
            'success':     True,
            'payment_id':  order.razorpay_payment_id,
            'amount_inr':  round(order.amount_paise / 100, 2),
            'order_id':    body.razorpay_order_id,
            'order_db_id': order.id,
            'session_key': session_key,
            'idempotent':  True,
        }

    # HMAC verification
    message_str   = f"{body.razorpay_order_id}|{body.razorpay_payment_id}"
    expected_sig  = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode(),
        message_str.encode(),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected_sig, body.razorpay_signature):
        raise HTTPException(
            status_code=400,
            detail='Invalid payment signature — payment not recorded'
        )

    # Signature valid — mark order paid
    now = datetime.utcnow()
    order.status               = 'paid'
    order.razorpay_payment_id  = body.razorpay_payment_id
    order.signature_verified   = True
    order.payment_verified_at  = now
    session.status             = 'paid'
    session.updated_at         = now

    amount_inr = round(order.amount_paise / 100, 2)

    # Audit log
    db.add(AuditLog(
        session_id = session.id,
        event_type = 'PAYMENT_COMPLETED',
        payload_json = json.dumps({
            'provider':          'Razorpay',
            'mode':              'test',
            'payment_id':        body.razorpay_payment_id,
            'order_id':          body.razorpay_order_id,
            'amount_inr':        amount_inr,
            'signature_verified': True,
            'session_key':       session_key,
        }),
        timestamp = now,
    ))

    # Final confirmation message from agent
    db.add(ConversationMessage(
        session_id = session.id,
        role       = 'agent',
        content    = (
            'Payment confirmed! Your order is complete. '
            'Thank you for shopping with us.'
        ),
    ))

    db.commit()

    return {
        'success':     True,
        'payment_id':  body.razorpay_payment_id,
        'amount_inr':  amount_inr,
        'order_id':    body.razorpay_order_id,
        'order_db_id': order.id,
        'session_key': session_key,
    }


# ---- GET /api/conversation/orders/{order_id} --------------------------------

@router.get('/orders/{order_id}')
def get_order_details(order_id: str, db: Session = Depends(get_db)):
    """
    Returns complete, enriched order details for the Order Confirmation page.
    Accepts either database integer ID or Razorpay order_id string.
    Includes items snapshot, product details, dynamic ETA, payment info, and tracking state.
    """
    order = None
    if order_id.isdigit():
        order = db.query(ConversationOrder).filter(ConversationOrder.id == int(order_id)).first()
    if not order:
        order = db.query(ConversationOrder).filter(ConversationOrder.razorpay_order_id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail='Order not found')

    session = db.query(ConversationSession).filter(
        ConversationSession.id == order.session_id
    ).first()

    raw_items = []
    try:
        raw_items = json.loads(order.items_json or "[]")
    except Exception:
        raw_items = []

    enriched_items = []
    delivery_days_list = []
    total_savings_inr = round((order.discount_paise or 0) / 100, 2)

    for item in raw_items:
        p_id = item.get("product_id")
        product = db.query(Product).filter(Product.id == p_id).first() if p_id else None

        days = (product.delivery_days if product and product.delivery_days else 3)
        delivery_days_list.append(days)

        final_price = item.get("final_unit_price", item.get("unit_price", 0.0))
        qty = item.get("quantity", 1)
        orig_price = item.get("unit_price", 0.0)

        enriched_items.append({
            "product_id": p_id,
            "name": item.get("name") or (product.name if product else f"Product {p_id}"),
            "sku": product.sku if product else None,
            "brand": product.brand if product else "Generic",
            "category": product.category if product else "Electronics",
            "image_url": product.image_url if product else None,
            "quantity": qty,
            "unit_price": orig_price,
            "discount_percent": item.get("discount_percent", 0.0),
            "discount_amount": item.get("discount_amount", 0.0),
            "final_unit_price": final_price,
            "line_total": round(final_price * qty, 2),
            "original_line_total": round(orig_price * qty, 2),
            "delivery_days": days,
        })

    max_days = max(delivery_days_list) if delivery_days_list else 3
    order_time = order.created_at or datetime.utcnow()
    eta_date = order_time + timedelta(days=max_days)

    return {
        "order_id": order.id,
        "razorpay_order_id": order.razorpay_order_id,
        "session_key": session.session_key if session else None,
        "status": order.status,
        "signature_verified": order.signature_verified,
        "razorpay_payment_id": order.razorpay_payment_id,
        "created_at": order_time.isoformat() + "Z",
        "payment_verified_at": order.payment_verified_at.isoformat() + "Z" if order.payment_verified_at else None,
        "customer": {
            "name": (session.customer_name if session and session.customer_name else "Guest Customer"),
            "email": (session.customer_email if session and session.customer_email else ""),
            "phone": (session.customer_phone if session and session.customer_phone else ""),
            "shipping_address": {
                "line1": "42 Innovation Parkway, Tech District",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560103",
                "country": "India",
            },
        },
        "financials": {
            "subtotal_inr": round((order.original_paise or order.amount_paise) / 100, 2),
            "discount_inr": total_savings_inr,
            "shipping_inr": 0.0,
            "total_inr": round(order.amount_paise / 100, 2),
            "currency": "INR",
        },
        "delivery": {
            "estimated_delivery_date": eta_date.strftime("%A, %d %b %Y"),
            "estimated_delivery_iso": eta_date.isoformat() + "Z",
            "max_delivery_days": max_days,
            "carrier": "BlueDart Express Air",
            "tracking_number": f"TRK-{order.id:06d}-IN",
            "steps": [
                {
                    "step": 1,
                    "name": "Order Placed",
                    "status": "completed",
                    "timestamp": order_time.strftime("%d %b %Y, %I:%M %p"),
                    "description": "Order received and cart verified",
                },
                {
                    "step": 2,
                    "name": "Payment Verified",
                    "status": "completed" if order.signature_verified else ("pending" if order.status != "failed" else "failed"),
                    "timestamp": order.payment_verified_at.strftime("%d %b %Y, %I:%M %p") if order.payment_verified_at else None,
                    "description": f"HMAC-SHA256 verified via Razorpay ({order.razorpay_payment_id or 'Pending'})",
                },
                {
                    "step": 3,
                    "name": "Processing & Quality Check",
                    "status": "in_progress" if order.signature_verified else "upcoming",
                    "timestamp": None,
                    "description": "Allocated to warehouse for fulfillment",
                },
                {
                    "step": 4,
                    "name": "Out for Delivery",
                    "status": "upcoming",
                    "timestamp": eta_date.strftime("%d %b %Y"),
                    "description": f"Expected delivery by {eta_date.strftime('%A, %d %b')}",
                },
            ],
        },
        "items": enriched_items,
    }


# ---- GET /api/conversation/{session_key}/history ----------------------------

@router.get('/{session_key}/history')
def get_history(session_key: str, db: Session = Depends(get_db)):
    session = db.query(ConversationSession).filter(
        ConversationSession.session_key == session_key
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail='Session not found')

    messages = (
        db.query(ConversationMessage)
        .filter(ConversationMessage.session_id == session.id)
        .order_by(ConversationMessage.created_at)
        .all()
    )

    return {
        'session_key': session_key,
        'messages': [
            {
                'role':       m.role,
                'content':    m.content,
                'tool_name':  m.tool_name,
                'created_at': m.created_at.isoformat() if m.created_at else None,
            }
            for m in messages
        ],
    }


# ---- GET /api/conversation/{session_key}/status -----------------------------

@router.get('/{session_key}/status')
def get_status(session_key: str, db: Session = Depends(get_db)):
    session = db.query(ConversationSession).filter(
        ConversationSession.session_key == session_key
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail='Session not found')

    # Latest order
    latest_order = (
        db.query(ConversationOrder)
        .filter(ConversationOrder.session_id == session.id)
        .order_by(ConversationOrder.created_at.desc())
        .first()
    )

    order_info = None
    if latest_order:
        order_info = {
            'razorpay_order_id':  latest_order.razorpay_order_id,
            'amount_inr':         round(latest_order.amount_paise / 100, 2),
            'status':             latest_order.status,
            'signature_verified': latest_order.signature_verified,
        }

    cart = get_session_cart(db, session.id)

    return {
        'session_key':    session_key,
        'session_status': session.status,
        'customer_name':  session.customer_name,
        'customer_email': session.customer_email,
        'created_at':     session.created_at.isoformat() if session.created_at else None,
        'updated_at':     session.updated_at.isoformat() if session.updated_at else None,
        'latest_order':   order_info,
        'cart':           cart,
    }
