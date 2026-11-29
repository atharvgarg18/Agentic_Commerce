from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from backend.db.database import get_db
from backend.db.models import Opportunity, Cart, Customer, PurchaseHistory, AuditLog
from datetime import datetime, timedelta
import json

router = APIRouter(prefix="/api/opportunities", tags=["opportunities"])


def serialize_opportunity(opp: Opportunity, customer: Customer = None, cart: Cart = None) -> dict:
    return {
        "id": opp.id,
        "type": opp.type,
        "customer_id": opp.customer_id,
        "cart_id": opp.cart_id,
        "status": opp.status,
        "detected_at": opp.detected_at.isoformat() if opp.detected_at else None,
        "customer_name": customer.name if customer else None,
        "cart_value": cart.total_value if cart else None,
        "hours_since_abandoned": (
            (datetime.utcnow() - cart.abandoned_at).total_seconds() / 3600
            if cart and cart.abandoned_at else None
        ),
    }


def load_and_serialize(db: Session, opp: Opportunity) -> dict:
    customer = db.query(Customer).filter(Customer.id == opp.customer_id).first()
    cart = db.query(Cart).filter(Cart.id == opp.cart_id).first() if opp.cart_id else None
    return serialize_opportunity(opp, customer, cart)


@router.get("/")
def list_opportunities(db: Session = Depends(get_db)):
    opps = db.query(Opportunity).order_by(Opportunity.detected_at.desc()).all()
    return [load_and_serialize(db, o) for o in opps]


@router.post("/detect")
def detect_opportunities(db: Session = Depends(get_db)):
    detected = []

    # 1. Abandoned Carts
    abandoned_carts = db.query(Cart).filter(Cart.abandoned_at.isnot(None)).all()
    for cart in abandoned_carts:
        existing = db.query(Opportunity).filter(
            Opportunity.cart_id == cart.id,
            Opportunity.type == "ABANDONED_CART"
        ).first()
        if not existing:
            opp = Opportunity(type="ABANDONED_CART", customer_id=cart.customer_id, cart_id=cart.id, status="DETECTED")
            db.add(opp)
            db.commit()
            db.add(AuditLog(opportunity_id=opp.id, event_type="OPPORTUNITY_DETECTED",
                            payload_json=json.dumps({"type": "ABANDONED_CART", "cart_value": cart.total_value})))
            db.commit()
            detected.append(load_and_serialize(db, opp))

    # 2. Inactive Customers (30+ days)
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    inactive_customers = db.query(Customer).filter(Customer.last_active_at < thirty_days_ago).all()
    for customer in inactive_customers:
        existing = db.query(Opportunity).filter(
            Opportunity.customer_id == customer.id,
            Opportunity.type == "INACTIVE_CUSTOMER"
        ).first()
        if not existing:
            opp = Opportunity(type="INACTIVE_CUSTOMER", customer_id=customer.id, status="DETECTED")
            db.add(opp)
            db.commit()
            db.add(AuditLog(opportunity_id=opp.id, event_type="OPPORTUNITY_DETECTED",
                            payload_json=json.dumps({"type": "INACTIVE_CUSTOMER", "customer_id": customer.id})))
            db.commit()
            detected.append(load_and_serialize(db, opp))

    # 3. Upsell Candidates (active < 7 days, has purchase history, no abandoned cart)
    seven_days_ago = datetime.utcnow() - timedelta(days=7)
    recent_customers = db.query(Customer).filter(Customer.last_active_at > seven_days_ago).all()
    for customer in recent_customers:
        history_count = db.query(PurchaseHistory).filter(PurchaseHistory.customer_id == customer.id).count()
        cart_count = db.query(Cart).filter(Cart.customer_id == customer.id, Cart.abandoned_at.isnot(None)).count()
        if history_count > 0 and cart_count == 0:
            existing = db.query(Opportunity).filter(
                Opportunity.customer_id == customer.id,
                Opportunity.type == "UPSELL"
            ).first()
            if not existing:
                opp = Opportunity(type="UPSELL", customer_id=customer.id, status="DETECTED")
                db.add(opp)
                db.commit()
                db.add(AuditLog(opportunity_id=opp.id, event_type="OPPORTUNITY_DETECTED",
                                payload_json=json.dumps({"type": "UPSELL", "customer_id": customer.id})))
                db.commit()
                detected.append(load_and_serialize(db, opp))

    return {"detected": len(detected), "opportunities": detected}


@router.get("/{id}")
def get_opportunity(id: int, db: Session = Depends(get_db)):
    opp = db.query(Opportunity).filter(Opportunity.id == id).first()
    if not opp:
        return {"error": "Opportunity not found"}
    return load_and_serialize(db, opp)


