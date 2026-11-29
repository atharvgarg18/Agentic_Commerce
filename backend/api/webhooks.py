"""
Razorpay webhooks + manual payment verification endpoint.

Webhook path:  POST /api/webhooks/razorpay
  - Receives Razorpay events (payment_link.paid, payment.failed, etc.)
  - Verifies HMAC-SHA256 signature before processing
  - Updates ActionExecution and creates PAYMENT_COMPLETED/PAYMENT_FAILED audit entries

Manual verify: POST /api/webhooks/verify/{execution_id}
  - Polls Razorpay API for current payment link status
  - Use this during demo when webhook cannot reach localhost
  - Identical result to webhook processing
"""
import hmac
import hashlib
import json
import logging
from datetime import datetime
from fastapi import APIRouter, Depends, Request, HTTPException
from sqlalchemy.orm import Session
from backend.db.database import get_db
from backend.db.models import ActionExecution, AgentDecision, AuditLog
from backend.execution.razorpay_client import get_razorpay_client
from backend.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


# ── Shared: mark payment as completed in DB ───────────────────────────────────

def _record_payment_completed(db: Session, execution: ActionExecution,
                               payment_id: str, amount_paise: int, source: str):
    """Update execution + create PAYMENT_COMPLETED audit entry."""
    execution.status = "completed"
    execution.razorpay_payment_id = payment_id
    execution.payment_status = "paid"
    execution.payment_verified_at = datetime.utcnow()
    db.commit()

    decision = db.query(AgentDecision).filter(AgentDecision.id == execution.decision_id).first()
    db.add(AuditLog(
        opportunity_id=decision.opportunity_id if decision else None,
        event_type="PAYMENT_COMPLETED",
        payload_json=json.dumps({
            "provider": "Razorpay",
            "mode": "test",
            "payment_id": payment_id,
            "payment_link_id": execution.razorpay_payment_link_id,
            "payment_link_url": execution.razorpay_payment_link_url,
            "amount_paise": amount_paise,
            "amount_inr": round(amount_paise / 100.0, 2) if amount_paise else None,
            "status": "PAID",
            "verified": True,
            "source": source,  # "webhook" or "api_poll"
        })
    ))
    db.commit()


def _record_payment_failed(db: Session, execution: ActionExecution,
                            razorpay_status: str, source: str, error: str = None):
    """Update execution + create PAYMENT_FAILED audit entry."""
    execution.status = "payment_failed"
    execution.payment_status = razorpay_status
    execution.payment_verified_at = datetime.utcnow()
    db.commit()

    decision = db.query(AgentDecision).filter(AgentDecision.id == execution.decision_id).first()
    db.add(AuditLog(
        opportunity_id=decision.opportunity_id if decision else None,
        event_type="PAYMENT_FAILED",
        payload_json=json.dumps({
            "provider": "Razorpay",
            "mode": "test",
            "payment_link_id": execution.razorpay_payment_link_id,
            "status": razorpay_status.upper(),
            "error": error,
            "no_revenue_counted": True,  # FAIL CLOSED — revenue NOT incremented
            "verified": True,
            "source": source,
        })
    ))
    db.commit()


# ── 1. Razorpay Webhook ───────────────────────────────────────────────────────

@router.post("/razorpay")
async def razorpay_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Receives Razorpay events. Verifies signature before ANY processing.
    Supports: payment_link.paid, payment.failed
    """
    body_bytes = await request.body()
    signature  = request.headers.get("X-Razorpay-Signature", "")

    # ── Signature verification ────────────────────────────────────────────────
    if not settings.RAZORPAY_KEY_SECRET:
        raise HTTPException(status_code=503, detail="Webhook secret not configured")

    expected_sig = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode("utf-8"),
        body_bytes,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected_sig, signature):
        logger.warning("Razorpay webhook: invalid signature")
        raise HTTPException(status_code=400, detail="Invalid webhook signature")

    event = json.loads(body_bytes)
    event_type = event.get("event", "")
    payload    = event.get("payload", {})
    logger.info(f"Razorpay webhook: {event_type}")

    # ── payment_link.paid ─────────────────────────────────────────────────────
    if event_type == "payment_link.paid":
        plink    = payload.get("payment_link", {}).get("entity", {})
        payment  = payload.get("payment", {}).get("entity", {})
        link_id  = plink.get("id")
        pay_id   = payment.get("id")
        amt_paid = payment.get("amount", plink.get("amount_paid", 0))

        if not link_id:
            return {"status": "ignored", "reason": "no payment_link id"}

        execution = db.query(ActionExecution).filter(
            ActionExecution.razorpay_payment_link_id == link_id
        ).first()
        if not execution:
            return {"status": "ignored", "reason": f"no execution for link {link_id}"}
        if execution.status == "completed":
            return {"status": "already_recorded"}

        _record_payment_completed(db, execution, pay_id, amt_paid, source="webhook")
        return {"status": "payment_completed", "payment_id": pay_id}

    # ── payment.failed ────────────────────────────────────────────────────────
    if event_type == "payment.failed":
        payment = payload.get("payment", {}).get("entity", {})
        pay_id  = payment.get("id")
        err     = payment.get("error_description", "Payment failed")

        # Find execution by order_id if available
        order_id = payment.get("order_id")
        execution = None
        if order_id:
            execution = db.query(ActionExecution).filter(
                ActionExecution.razorpay_order_id == order_id
            ).first()

        if execution and execution.status not in ["completed", "payment_failed"]:
            _record_payment_failed(db, execution, "failed", source="webhook", error=err)
            return {"status": "payment_failed_recorded"}

    return {"status": "ok", "event": event_type}


# ── 2. Manual verify (polling — works without public URL) ─────────────────────

@router.post("/verify/{execution_id}")
def verify_payment_manual(execution_id: int, db: Session = Depends(get_db)):
    """
    Poll Razorpay API for current payment link status.
    Use this during demo when webhook cannot reach localhost.
    Idempotent — safe to call multiple times.
    """
    execution = db.query(ActionExecution).filter(
        ActionExecution.id == execution_id
    ).first()
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found")

    # Already verified
    if execution.status in ["completed", "payment_failed", "rejected"]:
        return {
            "status": execution.status,
            "payment_status": execution.payment_status,
            "payment_id": execution.razorpay_payment_id,
            "already_verified": True,
        }

    if not execution.razorpay_payment_link_id:
        raise HTTPException(status_code=400, detail="No payment link on this execution")

    # Poll Razorpay
    client = get_razorpay_client()
    try:
        link_data = client.get_payment_link(execution.razorpay_payment_link_id)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Razorpay API error: {e}")

    rz_status  = link_data.get("status", "unknown")   # created / paid / cancelled / expired
    amount_paid = link_data.get("amount_paid", execution.amount_paise or 0)

    if rz_status == "paid":
        # Get pay_xxx ID from payment_link payments array
        payments = link_data.get("payments") or []
        pay_id = payments[0].get("payment_id") if payments else None

        if not pay_id and execution.razorpay_payment_id:
            pay_id = execution.razorpay_payment_id  # already recorded

        _record_payment_completed(db, execution, pay_id or "unknown", amount_paid, source="api_poll")
        return {
            "status": "paid",
            "payment_id": pay_id,
            "amount_inr": round(amount_paid / 100.0, 2),
            "verified": True,
        }

    elif rz_status in ("cancelled", "expired"):
        _record_payment_failed(db, execution, rz_status, source="api_poll")
        return {
            "status": rz_status,
            "no_revenue_counted": True,
            "verified": True,
        }

    # Still pending — return current state
    return {
        "status": rz_status,
        "payment_link_id": execution.razorpay_payment_link_id,
        "payment_link_url": execution.razorpay_payment_link_url,
        "verified": False,
    }


# ── 3. Simulate payment failure (demo only) ───────────────────────────────────

@router.post("/simulate-failure/{execution_id}")
def simulate_payment_failure(execution_id: int, db: Session = Depends(get_db)):
    """
    Demo endpoint: marks a payment as failed without calling Razorpay.
    Used to demonstrate the fail-closed path during showcase.
    """
    execution = db.query(ActionExecution).filter(
        ActionExecution.id == execution_id
    ).first()
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found")
    if execution.status in ["completed", "payment_failed", "rejected"]:
        raise HTTPException(status_code=400, detail=f"Cannot simulate from status: {execution.status}")

    _record_payment_failed(db, execution, "failed", source="demo_simulation",
                           error="Simulated payment failure for demo purposes")
    return {"status": "payment_failed", "no_revenue_counted": True}
