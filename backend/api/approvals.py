from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from backend.db.database import get_db
from backend.db.models import ActionExecution, AuditLog, AgentDecision, PolicyCheck, Opportunity, Customer, Cart
from backend.execution.executor import execute_action
from backend.api.agent_api import serialize_decision, serialize_execution, serialize_policy_check
from datetime import datetime
import json

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


@router.get("/pending")
def list_pending(db: Session = Depends(get_db)):
    executions = db.query(ActionExecution).filter(ActionExecution.status == "pending_approval").all()
    result = []
    for ex in executions:
        decision = db.query(AgentDecision).filter(AgentDecision.id == ex.decision_id).first()
        checks   = db.query(PolicyCheck).filter(PolicyCheck.decision_id == ex.decision_id).all()
        opp      = db.query(Opportunity).filter(Opportunity.id == decision.opportunity_id).first() if decision else None
        customer = db.query(Customer).filter(Customer.id == opp.customer_id).first() if opp else None
        cart     = db.query(Cart).filter(Cart.id == opp.cart_id).first() if (opp and opp.cart_id) else None
        result.append({
            "execution": serialize_execution(ex),
            "decision": serialize_decision(
                decision, policy_checks=checks,
                customer_name=customer.name if customer else None,
                cart_total=cart.total_value if cart else None
            ) if decision else None
        })
    return result


@router.post("/{decision_id}/approve")
def approve_action(decision_id: int, db: Session = Depends(get_db)):
    execution = db.query(ActionExecution).filter(ActionExecution.decision_id == decision_id).first()
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found")
    if execution.status != "pending_approval":
        raise HTTPException(status_code=400, detail=f"Cannot approve from status: {execution.status}")

    execution.status = "approved"
    execution.merchant_approved_at = datetime.utcnow()
    db.commit()

    decision = db.query(AgentDecision).filter(AgentDecision.id == decision_id).first()
    db.add(AuditLog(
        opportunity_id=decision.opportunity_id,
        event_type="ACTION_APPROVED",
        payload_json=json.dumps({
            "decision_id": decision_id,
            "merchant": "manual_approval",
            "approved_at": execution.merchant_approved_at.isoformat(),
            "no_action_taken": False,
        })
    ))
    db.commit()

    # Execute — fail closed: Razorpay failure → status=failed, no false success
    res = execute_action(db, decision_id)
    db.refresh(execution)

    if res.status == "executed":
        audit_payload = {
            "provider": "Razorpay",
            "mode": "test",
            "payment_link_id": res.razorpay_payment_link_id,
            "payment_link_url": res.razorpay_payment_link_url,
            "amount_paise": res.amount_paise,
            "amount_inr": (res.amount_paise / 100.0) if res.amount_paise else None,
            "status": "LINK_CREATED",
            "no_action_taken": False,
        }
        event = "ACTION_EXECUTED"
    else:
        audit_payload = {
            "provider": "Razorpay",
            "status": "FAILED",
            "error": res.error,
            "no_action_taken": True,    # FAIL CLOSED — payment not marked successful
            "fail_closed": True,
        }
        event = "ACTION_FAILED"

    db.add(AuditLog(
        opportunity_id=decision.opportunity_id,
        event_type=event,
        payload_json=json.dumps(audit_payload)
    ))
    db.commit()

    return {
        "execution": serialize_execution(execution),
        "execution_result": res.model_dump()
    }


@router.post("/{decision_id}/reject")
def reject_action(decision_id: int, db: Session = Depends(get_db)):
    execution = db.query(ActionExecution).filter(ActionExecution.decision_id == decision_id).first()
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found")
    if execution.status != "pending_approval":
        raise HTTPException(status_code=400, detail=f"Cannot reject from status: {execution.status}")

    execution.status = "rejected"
    execution.merchant_rejected_at = datetime.utcnow()
    db.commit()

    decision = db.query(AgentDecision).filter(AgentDecision.id == decision_id).first()
    db.add(AuditLog(
        opportunity_id=decision.opportunity_id,
        event_type="ACTION_REJECTED",
        payload_json=json.dumps({
            "decision_id": decision_id,
            "merchant": "manual_rejection",
            "rejected_at": execution.merchant_rejected_at.isoformat(),
            "no_action_taken": True,    # Explicit: no Razorpay call made
            "reason": "merchant_rejected",
        })
    ))
    db.commit()

    return {"execution": serialize_execution(execution)}
