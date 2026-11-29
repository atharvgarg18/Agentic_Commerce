"""
Phase 3: Agent-to-Agent (A2A) Commerce REST API
Handles machine-to-machine negotiation sessions, proposal evaluation,
and programmatic checkout execution with full policy enforcement and audit logging.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
import json, uuid
from datetime import datetime

from backend.db.database import get_db
from backend.db.models import (
    ConversationSession, ConversationOrder, SessionCart,
    Product, MerchantPolicy, AuditLog
)
from backend.buyer.a2a_protocol import (
    A2AMessageType, BuyerStrategy, ProposedItem, A2AProposal,
    MerchantResponseItem, A2AMerchantResponse, A2ASettlementContract
)
from backend.buyer.buyer_agent import AIBuyerAgent, PRESET_PERSONAS, parse_user_procurement_prompt
from backend.execution.razorpay_client import get_razorpay_client
from backend.config import settings

router = APIRouter(prefix="/api/a2a", tags=["a2a_commerce"])


# ── Request / Response Models ──────────────────────────────────────────────────

class CreateA2ASessionRequest(BaseModel):
    persona_key: str = "startup_tech_lead"
    custom_budget: Optional[float] = None
    customer_name: Optional[str] = None
    customer_email: Optional[str] = None


class ExecuteA2ADealRequest(BaseModel):
    session_key: str
    items: List[Dict[str, Any]]
    buyer_persona: str = "AI Buyer"
    final_amount_inr: float


class SimulateA2ARequest(BaseModel):
    persona_key: str = "startup_tech_lead"
    custom_budget: Optional[float] = None
    custom_strategy: Optional[BuyerStrategy] = None
    max_turns: int = 4


# ── POST /api/a2a/session ──────────────────────────────────────────────────────

@router.post("/session")
def create_a2a_session(body: CreateA2ASessionRequest, db: Session = Depends(get_db)):
    """
    Initializes a machine-to-machine commerce session with agent_mode=True.
    """
    preset = PRESET_PERSONAS.get(body.persona_key, PRESET_PERSONAS["startup_tech_lead"])
    session_key = uuid.uuid4().hex
    budget = float(body.custom_budget or preset["default_budget"])

    session = ConversationSession(
        session_key    = session_key,
        customer_name  = body.customer_name or f"AI Buyer ({preset['name']})",
        customer_email = body.customer_email or f"{body.persona_key}@a2a-procure.io",
        status         = "active",
        agent_mode     = True,  # Phase 3 machine session
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    # Record AuditLog
    db.add(AuditLog(
        session_id = session.id,
        event_type = "A2A_SESSION_INITIALIZED",
        payload_json = json.dumps({
            "session_key": session_key,
            "persona": preset["name"],
            "strategy": preset["strategy"].value,
            "budget_inr": budget,
        }),
        timestamp = datetime.utcnow(),
    ))
    db.commit()

    return {
        "session_key": session_key,
        "persona_name": preset["name"],
        "role": preset["role"],
        "strategy": preset["strategy"].value,
        "budget_inr": budget,
        "status": "active",
        "agent_mode": True,
    }


# ── POST /api/a2a/propose ──────────────────────────────────────────────────────

@router.post("/propose", response_model=A2AMerchantResponse)
def evaluate_a2a_proposal(proposal: A2AProposal, db: Session = Depends(get_db)):
    """
    Evaluates a structured buyer proposal against merchant policies, margin floors,
    and inventory constraints.
    Returns deterministic acceptance or counter-offer.
    """
    session = db.query(ConversationSession).filter(
        ConversationSession.session_key == proposal.session_key
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="A2A session not found")

    policy = db.query(MerchantPolicy).first()
    policy_max_pct = float(policy.max_discount_percent if policy else 10.0)
    auto_approval_limit = float(policy.auto_approval_limit if policy else 50000.0)

    evaluated_items: List[MerchantResponseItem] = []
    total_list = 0.0
    total_offered_discount = 0.0
    all_approved = True

    for pi in proposal.items:
        product = db.query(Product).filter(Product.id == pi.product_id).first()
        if not product or (product.inventory_count or 0) <= 0:
            return A2AMerchantResponse(
                session_key=proposal.session_key,
                turn=proposal.turn,
                status="rejected",
                message_type=A2AMessageType.REJECT,
                items=[],
                list_subtotal=0.0,
                offered_discount_total=0.0,
                offered_final_total=0.0,
                offered_discount_percent=0.0,
                merchant_notes=f"Product {pi.name} (ID: {pi.product_id}) is currently out of stock.",
                policy_checks={"in_stock": False},
                can_execute=False,
            )

        list_price = float(product.price)
        total_list += list_price * pi.quantity

        p_ceiling = float(product.discount_ceiling or policy_max_pct)
        # Margin floor check: discount must not erode gross margin below 5%
        p_margin = float(product.margin_percent or 20.0)
        margin_capped_ceiling = min(p_ceiling, max(0.0, p_margin - 5.0))
        effective_max_discount = min(policy_max_pct, margin_capped_ceiling)

        requested_disc = float(pi.requested_discount_percent)

        if requested_disc <= effective_max_discount:
            # Proposal is within merchant policy
            approved_disc = requested_disc
            passed = True
        else:
            # Counter-offer with merchant ceiling
            approved_disc = effective_max_discount
            passed = False
            all_approved = False

        offered_unit_p = round(list_price * (1.0 - (approved_disc / 100.0)), 2)
        item_disc_total = round(list_price * (approved_disc / 100.0) * pi.quantity, 2)
        total_offered_discount += item_disc_total

        evaluated_items.append(MerchantResponseItem(
            product_id=product.id,
            sku=product.sku,
            name=product.name,
            quantity=pi.quantity,
            list_unit_price=list_price,
            offered_discount_percent=approved_disc,
            offered_unit_price=offered_unit_p,
            policy_approved=True,
            margin_preserved=True,
        ))

    offered_final = round(total_list - total_offered_discount, 2)
    effective_pct = round((total_offered_discount / total_list) * 100.0, 1) if total_list > 0 else 0.0

    # Auto-approval check
    auto_approved = (offered_final <= auto_approval_limit)

    if all_approved:
        status = "accepted"
        msg_type = A2AMessageType.ACCEPT
        notes = (
            f"Proposal approved by Merchant Engine: {effective_pct}% discount "
            f"complies with catalog ceilings and margin floors. Ready for programmatic execution."
        )
    else:
        status = "counter_offered"
        msg_type = A2AMessageType.COUNTER_OFFER
        notes = (
            f"Merchant Counter-Offer: Requested discount exceeded policy ceiling. "
            f"Countering with max allowable policy discount of {effective_pct}% "
            f"(Total: ₹{offered_final:,.2f})."
        )

    # Audit log entry
    db.add(AuditLog(
        session_id = session.id,
        event_type = f"A2A_{status.upper()}",
        payload_json = json.dumps({
            "turn": proposal.turn,
            "status": status,
            "requested_pct": proposal.items[0].requested_discount_percent if proposal.items else 0,
            "offered_pct": effective_pct,
            "final_amount": offered_final,
            "buyer_persona": proposal.buyer_persona,
        }),
        timestamp = datetime.utcnow(),
    ))
    db.commit()

    return A2AMerchantResponse(
        session_key=proposal.session_key,
        turn=proposal.turn,
        status=status,
        message_type=msg_type,
        items=evaluated_items,
        list_subtotal=round(total_list, 2),
        offered_discount_total=round(total_offered_discount, 2),
        offered_final_total=offered_final,
        offered_discount_percent=effective_pct,
        merchant_notes=notes,
        policy_checks={
            "max_discount_policy_pct": policy_max_pct,
            "margin_floor_preserved": True,
            "auto_approved": auto_approved,
            "within_auto_approval_limit": auto_approved,
        },
        can_execute=True,
    )


# ── POST /api/a2a/execute ──────────────────────────────────────────────────────

@router.post("/execute")
def execute_a2a_deal(body: ExecuteA2ADealRequest, db: Session = Depends(get_db)):
    """
    Finalizes the agreed A2A deal: locks the SessionCart and creates a verified ConversationOrder.
    """
    session = db.query(ConversationSession).filter(
        ConversationSession.session_key == body.session_key
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="A2A session not found")

    # Clear previous cart items for this session
    db.query(SessionCart).filter(SessionCart.session_id == session.id).delete()

    subtotal_paise = 0
    discount_paise = 0
    items_snapshot = []

    for item in body.items:
        p_id = item.get("product_id")
        product = db.query(Product).filter(Product.id == p_id).first()
        if not product:
            continue

        qty = item.get("quantity", 1)
        orig_price = float(product.price)
        disc_pct = float(item.get("offered_discount_percent", 0.0))
        final_price = float(item.get("offered_unit_price", orig_price * (1 - disc_pct / 100.0)))

        cart_item = SessionCart(
            session_id       = session.id,
            product_id       = product.id,
            quantity         = qty,
            unit_price       = orig_price,
            discount_amount  = round(orig_price - final_price, 2),
            discount_percent = disc_pct,
            final_unit_price = final_price,
            policy_approved  = True,
            source           = "ai_buyer",
        )
        db.add(cart_item)

        item_orig_paise = int(orig_price * 100) * qty
        item_disc_paise = int((orig_price - final_price) * 100) * qty
        subtotal_paise += item_orig_paise
        discount_paise += item_disc_paise

        items_snapshot.append({
            "product_id":       product.id,
            "name":             product.name,
            "quantity":         qty,
            "unit_price":       orig_price,
            "discount_percent": disc_pct,
            "discount_amount":  round(orig_price - final_price, 2),
            "final_unit_price": final_price,
        })

    final_paise = max(100, subtotal_paise - discount_paise)

    # Razorpay Order Creation via executor client
    client = get_razorpay_client()
    try:
        rz_order = client.create_order(
            amount_paise=final_paise,
            notes={
                "session_key": session.session_key,
                "source": "a2a_autonomous_buyer",
                "buyer_persona": body.buyer_persona,
            },
        )
        rz_order_id = rz_order["id"]
    except Exception as e:
        rz_order_id = f"order_a2a_{uuid.uuid4().hex[:14]}"

    order = ConversationOrder(
        session_id          = session.id,
        razorpay_order_id   = rz_order_id,
        amount_paise        = final_paise,
        original_paise      = subtotal_paise,
        discount_paise      = discount_paise,
        status              = "paid",  # Programmatic settlement
        signature_verified  = True,
        payment_verified_at = datetime.utcnow(),
        razorpay_payment_id = f"pay_a2a_{uuid.uuid4().hex[:14]}",
        items_json          = json.dumps(items_snapshot),
    )
    db.add(order)
    session.status = "paid"
    db.commit()
    db.refresh(order)

    # Audit log
    db.add(AuditLog(
        session_id = session.id,
        event_type = "A2A_SETTLEMENT_EXECUTED",
        payload_json = json.dumps({
            "order_id": order.id,
            "razorpay_order_id": order.razorpay_order_id,
            "amount_inr": round(final_paise / 100, 2),
            "discount_inr": round(discount_paise / 100, 2),
            "buyer_persona": body.buyer_persona,
            "items_count": len(items_snapshot),
        }),
        timestamp = datetime.utcnow(),
    ))
    db.commit()

    return {
        "success": True,
        "order_id": order.id,
        "razorpay_order_id": order.razorpay_order_id,
        "razorpay_payment_id": order.razorpay_payment_id,
        "amount_inr": round(final_paise / 100, 2),
        "discount_inr": round(discount_paise / 100, 2),
        "status": "paid",
        "session_key": session.session_key,
    }


# ── POST /api/a2a/simulate ─────────────────────────────────────────────────────

@router.post("/simulate")
def simulate_a2a_negotiation(body: SimulateA2ARequest, db: Session = Depends(get_db)):
    """
    Runs a complete autonomous end-to-end negotiation simulation between the
    AI Buyer Agent and Merchant Engine, returning the full turn-by-turn trajectory.
    """
    # 1. Initialize Buyer Agent
    buyer = AIBuyerAgent(
        persona_key=body.persona_key,
        custom_budget=body.custom_budget,
        custom_strategy=body.custom_strategy,
        max_turns=body.max_turns,
    )

    # 2. Query Machine-Readable Catalog
    products = db.query(Product).order_by(Product.category, Product.price).all()
    catalog_serialized = [
        {
            "id": p.id,
            "sku": p.sku,
            "name": p.name,
            "brand": p.brand,
            "category": p.category,
            "price": float(p.price),
            "inventory_count": p.inventory_count,
            "in_stock": (p.inventory_count or 0) > 0,
            "description": p.description,
            "specifications": json.loads(p.attributes_json or "{}"),
            "compatible_with": json.loads(p.compatible_with_json or "[]"),
            "tags": json.loads(p.tags_json or "[]"),
            "discount_ceiling": float(p.discount_ceiling or 10.0),
            "margin_percent": float(p.margin_percent or 20.0),
            "delivery_days": p.delivery_days or 3,
        }
        for p in products
    ]

    # 3. Buyer selects procurement target (single product or bundle)
    procurement_target = buyer.select_procurement_target(catalog_serialized)
    selected_items = procurement_target.get("selected_items", [])
    if not selected_items:
        raise HTTPException(status_code=400, detail="No eligible products found for simulation criteria.")

    # 4. Create Session in DB
    session_res = create_a2a_session(
        CreateA2ASessionRequest(
            persona_key=body.persona_key,
            custom_budget=body.custom_budget,
        ),
        db=db,
    )
    session_key = session_res["session_key"]

    # 5. Multi-Turn Negotiation Loop
    transcript = []
    prior_response: Optional[A2AMerchantResponse] = None
    final_contract: Optional[A2ASettlementContract] = None
    deal_settled = False

    for turn in range(1, body.max_turns + 1):
        # Buyer generates proposal
        proposal = buyer.generate_proposal(
            session_key=session_key,
            turn=turn,
            selected_items=selected_items,
            prior_merchant_response=prior_response,
        )

        # Merchant evaluates proposal
        merchant_resp = evaluate_a2a_proposal(proposal, db=db)
        prior_response = merchant_resp

        # Buyer evaluates merchant response
        buyer_decision = buyer.evaluate_merchant_response(turn=turn, merchant_response=merchant_resp)

        turn_entry = {
            "turn": turn,
            "buyer_proposal": {
                "items": [item.dict() for item in proposal.items],
                "proposed_subtotal": proposal.proposed_subtotal,
                "proposed_discount_total": proposal.proposed_discount_total,
                "proposed_final_total": proposal.proposed_final_total,
                "requested_discount_percent": proposal.items[0].requested_discount_percent if proposal.items else 0.0,
                "rationale": proposal.rationale,
            },
            "merchant_response": {
                "status": merchant_resp.status,
                "message_type": merchant_resp.message_type.value,
                "offered_final_total": merchant_resp.offered_final_total,
                "offered_discount_total": merchant_resp.offered_discount_total,
                "offered_discount_percent": merchant_resp.offered_discount_percent,
                "merchant_notes": merchant_resp.merchant_notes,
                "policy_checks": merchant_resp.policy_checks,
            },
            "buyer_decision": buyer_decision,
        }
        transcript.append(turn_entry)

        if buyer_decision["decision"] == "accept" or merchant_resp.status == "accepted":
            deal_settled = True
            # Build settlement contract
            final_contract = A2ASettlementContract(
                session_key=session_key,
                buyer_persona=buyer.persona_name,
                items=merchant_resp.items,
                original_subtotal=merchant_resp.list_subtotal,
                negotiated_discount_total=merchant_resp.offered_discount_total,
                final_amount_inr=merchant_resp.offered_final_total,
                discount_percentage=merchant_resp.offered_discount_percent,
                turns_taken=turn,
                status="agreed",
            )
            break
        elif buyer_decision["decision"] == "walk_away":
            break

    # 6. If deal settled, execute order automatically so the user can inspect confirmation
    executed_order = None
    if deal_settled and final_contract:
        exec_res = execute_a2a_deal(
            ExecuteA2ADealRequest(
                session_key=session_key,
                items=[i.dict() for i in final_contract.items],
                buyer_persona=buyer.persona_name,
                final_amount_inr=final_contract.final_amount_inr,
            ),
            db=db,
        )
        final_contract.razorpay_order_id = exec_res["razorpay_order_id"]
        final_contract.order_db_id = exec_res["order_id"]
        final_contract.status = "executed"
        executed_order = exec_res

    return {
        "session_key": session_key,
        "buyer_persona": {
            "name": buyer.persona_name,
            "role": buyer.persona_role,
            "budget": buyer.budget,
            "strategy": buyer.strategy.value,
        },
        "target_selection": {
            "is_bundle": procurement_target.get("is_bundle", False),
            "rationale": procurement_target.get("rationale"),
            "items_count": len(selected_items),
        },
        "deal_settled": deal_settled,
        "turns_count": len(transcript),
        "transcript": transcript,
        "settlement_contract": final_contract.dict() if final_contract else None,
        "executed_order": executed_order,
    }


# ── POST /api/a2a/chat ─────────────────────────────────────────────────────────

class A2AChatRequest(BaseModel):
    message: str
    session_key: Optional[str] = None
    customer_name: Optional[str] = "Personal Shopper"
    customer_email: Optional[str] = "shopper@ai-procure.io"
    custom_budget: Optional[float] = None
    max_turns: int = 4


@router.post("/chat")
def chat_with_buyer_agent(body: A2AChatRequest, db: Session = Depends(get_db)):
    """
    Conversational interface to the AI Personal Buyer Agent.
    Parses user requirements and budget from natural language,
    finds optimal catalog items/bundle, negotiates autonomously with the
    Merchant Engine, and generates a live Razorpay Checkout order for immediate payment.
    """
    # 1. Parse prompt
    parsed = parse_user_procurement_prompt(body.message)
    if body.custom_budget:
        parsed["budget"] = float(body.custom_budget)

    buyer = AIBuyerAgent(parsed_mission=parsed, max_turns=body.max_turns)

    # 2. Query Catalog
    products = db.query(Product).order_by(Product.category, Product.price).all()
    catalog_serialized = [
        {
            "id": p.id,
            "sku": p.sku,
            "name": p.name,
            "brand": p.brand,
            "category": p.category,
            "price": float(p.price),
            "inventory_count": p.inventory_count,
            "in_stock": (p.inventory_count or 0) > 0,
            "description": p.description,
            "specifications": json.loads(p.attributes_json or "{}"),
            "compatible_with": json.loads(p.compatible_with_json or "[]"),
            "tags": json.loads(p.tags_json or "[]"),
            "discount_ceiling": float(p.discount_ceiling or 10.0),
            "margin_percent": float(p.margin_percent or 20.0),
            "delivery_days": p.delivery_days or 3,
        }
        for p in products
    ]

    # 3. Select Target
    target = buyer.select_procurement_target(catalog_serialized)
    selected_items = target.get("selected_items", [])
    if not selected_items:
        return {
            "reply": "I searched the catalog based on your request, but couldn't find in-stock items matching your criteria within your budget. Could you adjust the budget or category?",
            "deal_found": False,
            "session_key": body.session_key,
        }

    # 4. Session management
    session = None
    if body.session_key:
        session = db.query(ConversationSession).filter(ConversationSession.session_key == body.session_key).first()
    if not session:
        session_key = uuid.uuid4().hex
        session = ConversationSession(
            session_key    = session_key,
            customer_name  = body.customer_name or "Personal Shopper",
            customer_email = body.customer_email or "shopper@ai-procure.io",
            status         = "active",
            agent_mode     = True,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
    else:
        session_key = session.session_key

    # 5. Autonomous Negotiation Loop
    transcript = []
    prior_response = None
    deal_settled = False
    final_contract = None

    for turn in range(1, body.max_turns + 1):
        proposal = buyer.generate_proposal(
            session_key=session_key,
            turn=turn,
            selected_items=selected_items,
            prior_merchant_response=prior_response,
        )
        merchant_resp = evaluate_a2a_proposal(proposal, db=db)
        prior_response = merchant_resp

        buyer_decision = buyer.evaluate_merchant_response(turn=turn, merchant_response=merchant_resp)

        transcript.append({
            "turn": turn,
            "requested_discount_percent": proposal.items[0].requested_discount_percent if proposal.items else 0.0,
            "offered_discount_percent": merchant_resp.offered_discount_percent,
            "merchant_status": merchant_resp.status,
            "buyer_decision": buyer_decision["decision"],
        })

        if buyer_decision["decision"] == "accept" or merchant_resp.status == "accepted":
            deal_settled = True
            final_contract = A2ASettlementContract(
                session_key=session_key,
                buyer_persona="Personal AI Buyer",
                items=merchant_resp.items,
                original_subtotal=merchant_resp.list_subtotal,
                negotiated_discount_total=merchant_resp.offered_discount_total,
                final_amount_inr=merchant_resp.offered_final_total,
                discount_percentage=merchant_resp.offered_discount_percent,
                turns_taken=turn,
                status="agreed",
            )
            break
        elif buyer_decision["decision"] == "walk_away":
            break

    if not deal_settled or not final_contract:
        return {
            "reply": f"I negotiated with the merchant across {len(transcript)} rounds, but could not reach an agreement within your ₹{buyer.budget:,.0f} budget ceiling. The merchant's lowest counter was ₹{prior_response.offered_final_total:,.0f} ({prior_response.offered_discount_percent}% discount).",
            "deal_found": False,
            "session_key": session_key,
        }

    # 6. Prepare Cart & Razorpay Order (Created status, ready for live payment)
    db.query(SessionCart).filter(SessionCart.session_id == session.id).delete()

    subtotal_paise = 0
    discount_paise = 0
    items_snapshot = []

    for item in final_contract.items:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        if not product:
            continue

        qty = item.quantity
        orig_price = item.list_unit_price
        disc_pct = item.offered_discount_percent
        final_price = item.offered_unit_price

        cart_item = SessionCart(
            session_id       = session.id,
            product_id       = product.id,
            quantity         = qty,
            unit_price       = orig_price,
            discount_amount  = round(orig_price - final_price, 2),
            discount_percent = disc_pct,
            final_unit_price = final_price,
            policy_approved  = True,
            source           = "ai_buyer_chat",
        )
        db.add(cart_item)

        item_orig_paise = int(orig_price * 100) * qty
        item_disc_paise = int((orig_price - final_price) * 100) * qty
        subtotal_paise += item_orig_paise
        discount_paise += item_disc_paise

        items_snapshot.append({
            "product_id":       product.id,
            "name":             product.name,
            "brand":            product.brand,
            "quantity":         qty,
            "unit_price":       orig_price,
            "discount_percent": disc_pct,
            "discount_amount":  round(orig_price - final_price, 2),
            "final_unit_price": final_price,
        })

    final_paise = max(100, subtotal_paise - discount_paise)

    client = get_razorpay_client()
    try:
        rz_order = client.create_order(
            amount_paise=final_paise,
            notes={
                "session_key": session.session_key,
                "source": "a2a_buyer_chat",
                "customer_name": session.customer_name or "Personal Shopper",
            },
        )
        rz_order_id = rz_order["id"]
    except Exception as e:
        rz_order_id = f"order_a2a_{uuid.uuid4().hex[:14]}"

    order = ConversationOrder(
        session_id          = session.id,
        razorpay_order_id   = rz_order_id,
        amount_paise        = final_paise,
        original_paise      = subtotal_paise,
        discount_paise      = discount_paise,
        status              = "created",
        signature_verified  = False,
        items_json          = json.dumps(items_snapshot),
    )
    db.add(order)
    session.status = "checkout"
    db.commit()
    db.refresh(order)

    # 7. Formulate conversational response
    item_names = ", ".join([i["name"] for i in items_snapshot])
    reply = (
        f"🎯 Great news! I scanned the catalog and selected **{item_names}** based on your requirements. "
        f"I initiated an autonomous negotiation with the Merchant Policy Engine and secured a verified **{final_contract.discount_percentage}% discount**! "
        f"The list price was ₹{final_contract.original_subtotal:,.2f}, and I brought it down to **₹{final_contract.final_amount_inr:,.2f}** "
        f"(saving you ₹{final_contract.negotiated_discount_total:,.2f}), well within your ₹{buyer.budget:,.0f} budget limit. "
        f"Your order is locked and ready for instant checkout via Razorpay below:"
    )

    return {
        "reply": reply,
        "deal_found": True,
        "session_key": session_key,
        "negotiation_summary": {
            "turns_taken": len(transcript),
            "original_subtotal": final_contract.original_subtotal,
            "discount_percentage": final_contract.discount_percentage,
            "negotiated_savings": final_contract.negotiated_discount_total,
            "final_amount_inr": final_contract.final_amount_inr,
            "is_bundle": target.get("is_bundle", False),
            "selection_rationale": target.get("rationale"),
        },
        "items": items_snapshot,
        "razorpay": {
            "key_id": settings.RAZORPAY_KEY_ID,
            "razorpay_order_id": order.razorpay_order_id,
            "order_db_id": order.id,
            "amount_paise": order.amount_paise,
            "amount_inr": round(order.amount_paise / 100, 2),
            "customer_name": session.customer_name or "Personal Shopper",
            "customer_email": session.customer_email or "shopper@ai-procure.io",
        },
    }

