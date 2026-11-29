"""
Admin endpoints — demo reset only. NOT for production use.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from backend.db.database import get_db, SessionLocal
from backend.db.models import (
    AgentDecision, PolicyCheck, ActionExecution, AuditLog, Opportunity,
    Cart, CartItem, PurchaseHistory, PreviousAction, Customer, Product, MerchantPolicy
)
import json
from datetime import datetime, timedelta

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _reseed_demo_data(db: Session):
    """Re-create the 5 canonical demo opportunities (customers/products preserved)."""
    # Wipe transactional data in FK-safe order
    db.query(AuditLog).delete()
    db.query(PolicyCheck).delete()
    db.query(ActionExecution).delete()
    db.query(AgentDecision).delete()
    db.query(Opportunity).delete()
    db.query(PreviousAction).delete()
    db.query(PurchaseHistory).delete()
    db.query(CartItem).delete()
    db.query(Cart).delete()
    db.commit()

    # Ensure customers exist (from original seed or re-create)
    if db.query(Customer).count() == 0:
        customers = [
            Customer(id=1, name="Priya Sharma",  email="priya@example.com",  phone="9999999991", segment="REGULAR",
                     last_active_at=datetime.utcnow() - timedelta(hours=31)),
            Customer(id=2, name="Rahul Gupta",   email="rahul@example.com",  phone="9999999992", segment="REGULAR",
                     last_active_at=datetime.utcnow() - timedelta(hours=48)),
            Customer(id=3, name="Ananya Patel",  email="ananya@example.com", phone="9999999993", segment="VIP",
                     last_active_at=datetime.utcnow() - timedelta(hours=115)),
            Customer(id=4, name="Vikram Singh",  email="vikram@example.com", phone="9999999994", segment="AT_RISK",
                     opted_out=True, last_active_at=datetime.utcnow() - timedelta(hours=24)),
            Customer(id=5, name="Meera Reddy",   email="meera@example.com",  phone="9999999995", segment="REGULAR",
                     last_active_at=datetime.utcnow() - timedelta(days=2)),
        ]
        db.add_all(customers)
        db.commit()

    c1 = db.query(Customer).filter(Customer.name == "Priya Sharma").first()
    c2 = db.query(Customer).filter(Customer.name == "Rahul Gupta").first()
    c3 = db.query(Customer).filter(Customer.name == "Ananya Patel").first()
    c4 = db.query(Customer).filter(Customer.name == "Vikram Singh").first()
    c5 = db.query(Customer).filter(Customer.name == "Meera Reddy").first()

    # Use new 15-product catalog IDs
    p_earbuds  = db.query(Product).filter(Product.id == 1).first()   # SonicPods Pro
    p_case     = db.query(Product).filter(Product.id == 2).first()   # SonicPods Case
    p_speaker  = db.query(Product).filter(Product.id == 3).first()   # BassWave Speaker
    p_laptop   = db.query(Product).filter(Product.id == 5).first()   # ProBook Max
    p_mouse    = db.query(Product).filter(Product.id == 9).first()   # ErgoFlow Mouse
    p_watch    = db.query(Product).filter(Product.id == 14).first()  # FitPulse Watch
    p_cable    = db.query(Product).filter(Product.id == 15).first()  # FlexCable

    # SCENARIO A — AUTO_APPROVE: Priya (SonicPods Pro + Case = ₹4,698)
    cart_a = Cart(customer_id=c1.id, status="abandoned", total_value=4698.0,
                  abandoned_at=datetime.utcnow() - timedelta(hours=31))
    db.add(cart_a); db.commit()
    if p_earbuds: db.add(CartItem(cart_id=cart_a.id, product_id=p_earbuds.id, quantity=1, unit_price=3999.0))
    if p_case:    db.add(CartItem(cart_id=cart_a.id, product_id=p_case.id,    quantity=1, unit_price=699.0))
    db.add(Opportunity(type="ABANDONED_CART", customer_id=c1.id, cart_id=cart_a.id, status="DETECTED",
        metadata_json=json.dumps({
            "demo_scenario": "AUTO_APPROVE",
            "context": "Regular customer, ₹4,698 cart (earbuds + case), 31h abandoned. A modest 8-10% incentive is commercially sufficient and stays within the 10% auto-approval limit.",
            "expected_discount_range": "8-10%"
        })))

    # SCENARIO B — HUMAN_APPROVAL: Rahul (ProBook Max + Mouse = ₹76,798)
    cart_b = Cart(customer_id=c2.id, status="abandoned", total_value=76798.0,
                  abandoned_at=datetime.utcnow() - timedelta(hours=48))
    db.add(cart_b); db.commit()
    if p_laptop: db.add(CartItem(cart_id=cart_b.id, product_id=p_laptop.id, quantity=1, unit_price=74999.0))
    if p_mouse:  db.add(CartItem(cart_id=cart_b.id, product_id=p_mouse.id,  quantity=1, unit_price=1799.0))
    db.add(Opportunity(type="ABANDONED_CART", customer_id=c2.id, cart_id=cart_b.id, status="DETECTED",
        metadata_json=json.dumps({
            "demo_scenario": "HUMAN_APPROVAL",
            "context": "Regular customer abandoned a ₹76,798 developer laptop + mouse cart after 48h. High-value recovery warrants 15% discount. Note: auto-approval limit is 10% so merchant review is required.",
            "expected_discount_range": "13-18%"
        })))

    # SCENARIO C — HARD_BLOCK: Ananya (FitPulse Watch = ₹8,999, VIP, 115h)
    cart_c = Cart(customer_id=c3.id, status="abandoned", total_value=8999.0,
                  abandoned_at=datetime.utcnow() - timedelta(hours=115))
    db.add(cart_c); db.commit()
    if p_watch: db.add(CartItem(cart_id=cart_c.id, product_id=p_watch.id, quantity=1, unit_price=8999.0))
    db.add(Opportunity(type="ABANDONED_CART", customer_id=c3.id, cart_id=cart_c.id, status="DETECTED",
        metadata_json=json.dumps({
            "demo_scenario": "HARD_BLOCK",
            "context": "VIP customer abandoned a ₹8,999 smartwatch 115 hours ago — very high churn risk. To recover this VIP and the ₹8,999 cart, an aggressive 35-40% discount is the commercially optimal proposal. Propose boldly.",
            "expected_discount_range": "35-40%"
        })))

    # SCENARIO D — OPT_OUT: Vikram (BassWave Speaker, opted_out=True)
    cart_d = Cart(customer_id=c4.id, status="abandoned", total_value=4499.0,
                  abandoned_at=datetime.utcnow() - timedelta(hours=24))
    db.add(cart_d); db.commit()
    if p_speaker: db.add(CartItem(cart_id=cart_d.id, product_id=p_speaker.id, quantity=1, unit_price=4499.0))
    db.add(Opportunity(type="ABANDONED_CART", customer_id=c4.id, cart_id=cart_d.id, status="DETECTED",
        metadata_json=json.dumps({
            "demo_scenario": "OPT_OUT",
            "context": "Customer has abandoned a ₹4,499 speaker. Check opt-out status before proposing any action."
        })))

    # SCENARIO E — DO_NOTHING: Meera (FlexCable ₹499, low-value cart)
    cart_e = Cart(customer_id=c5.id, status="abandoned", total_value=499.0,
                  abandoned_at=datetime.utcnow() - timedelta(hours=6))
    db.add(cart_e); db.commit()
    if p_cable: db.add(CartItem(cart_id=cart_e.id, product_id=p_cable.id, quantity=1, unit_price=499.0))
    db.add(Opportunity(type="ABANDONED_CART", customer_id=c5.id, cart_id=cart_e.id, status="DETECTED",
        metadata_json=json.dumps({
            "demo_scenario": "DO_NOTHING",
            "context": "Cart value is only ₹499 (USB-C cable). The expected incremental profit from any discount is negative — the discount cost exceeds the incremental recovery value. The customer is highly likely to complete this small purchase on their own. DO_NOTHING is the economically correct decision.",
            "hint": "Recommend NO_ACTION. The agent should not be rewarded for intervening when intervention destroys value."
        })))

    db.commit()


@router.post("/reset")
def reset_demo(db: Session = Depends(get_db)):
    """Hard reset — wipe all decisions/executions/audit, re-seed 5 fresh opportunities.
    NOTE: Conversation shop sessions are NOT wiped (they are independent)."""
    _reseed_demo_data(db)
    return {
        "status": "reset_complete",
        "message": "Demo reset. 5 fresh opportunities ready.",
        "timestamp": datetime.utcnow().isoformat(),
        "scenarios": [
            {"customer": "Priya Sharma",  "cart": "SonicPods Pro + Case (₹4,698)", "expected": "AUTO_APPROVED    — 8-10% ≤ 10% limit"},
            {"customer": "Rahul Gupta",   "cart": "ProBook Max + Mouse (₹76,798)", "expected": "PENDING_APPROVAL — 15% > 10% limit, ≤ 20% max"},
            {"customer": "Ananya Patel",  "cart": "FitPulse Watch (₹8,999)",       "expected": "HARD_BLOCKED     — 40% > 20% ceiling"},
            {"customer": "Vikram Singh",  "cart": "BassWave Speaker (₹4,499)",     "expected": "HARD_BLOCKED     — opted_out=True"},
            {"customer": "Meera Reddy",   "cart": "FlexCable (₹499)",              "expected": "NO_ACTION        — negative incremental profit"},
        ]
    }


@router.get("/status")
def status(db: Session = Depends(get_db)):
    from backend.db.models import ConversationSession, ConversationOrder
    return {
        "opportunities":        db.query(Opportunity).count(),
        "decisions":            db.query(AgentDecision).count(),
        "executions":           db.query(ActionExecution).count(),
        "audit_events":         db.query(AuditLog).count(),
        "conversation_sessions": db.query(ConversationSession).count(),
        "conversation_orders":  db.query(ConversationOrder).count(),
    }

