from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from backend.db.database import get_db
from backend.db.models import (
    Opportunity, AgentDecision, PolicyCheck, ActionExecution, AuditLog, Customer, Cart
)
from backend.agent.gemini_agent import run_agent
from backend.policy.engine import evaluate_policy
from backend.execution.executor import execute_action
import json, logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent", tags=["agent"])


# ── Serializers ──────────────────────────────────────────────────────────────

def serialize_policy_check(pc: PolicyCheck) -> dict:
    return {
        "id": pc.id, "decision_id": pc.decision_id,
        "rule_name": pc.rule_name, "passed": pc.passed,
        "proposed_value": pc.proposed_value, "allowed_value": pc.allowed_value,
        "message": pc.message, "is_hard_block": pc.is_hard_block,
        "checked_at": pc.checked_at.isoformat() if pc.checked_at else None,
    }

def serialize_execution(ex: ActionExecution) -> dict:
    return {
        "id": ex.id, "decision_id": ex.decision_id, "status": ex.status,
        "razorpay_order_id": ex.razorpay_order_id,
        "razorpay_payment_link_id": ex.razorpay_payment_link_id,
        "razorpay_payment_link_url": ex.razorpay_payment_link_url,
        "amount_paise": ex.amount_paise,
        "amount_inr": (ex.amount_paise / 100.0) if ex.amount_paise else None,
        # Payment verification fields (set by webhook or manual verify)
        "razorpay_payment_id": ex.razorpay_payment_id,
        "payment_status": ex.payment_status,
        "payment_verified_at": ex.payment_verified_at.isoformat() if ex.payment_verified_at else None,
        "executed_at": ex.executed_at.isoformat() if ex.executed_at else None,
        "merchant_approved_at": ex.merchant_approved_at.isoformat() if ex.merchant_approved_at else None,
        "merchant_rejected_at": ex.merchant_rejected_at.isoformat() if ex.merchant_rejected_at else None,
        "error_message": ex.error_message,
    }

def serialize_decision(decision: AgentDecision, policy_checks=None, execution=None,
                        customer_name=None, cart_total=None) -> dict:
    result = {
        "id": decision.id, "opportunity_id": decision.opportunity_id,
        "proposed_action": decision.proposed_action,
        "discount_percent": decision.discount_percent,
        "confidence": decision.confidence,
        "reasoning": json.loads(decision.reasoning_json or "[]"),
        "tools_called": json.loads(decision.tools_called_json or "[]"),
        "policy_status": decision.policy_status,
        "created_at": decision.created_at.isoformat() if decision.created_at else None,
        "customer_name": customer_name,
        "cart_total": cart_total,
    }
    if policy_checks is not None:
        result["policy_checks"] = [serialize_policy_check(pc) for pc in policy_checks]
    if execution is not None:
        result["execution"] = serialize_execution(execution)
    return result


# ── Run agent ─────────────────────────────────────────────────────────────────

@router.post("/run/{opportunity_id}")
def run_agent_api(opportunity_id: int, db: Session = Depends(get_db)):
    opportunity = db.query(Opportunity).filter(Opportunity.id == opportunity_id).first()
    if not opportunity:
        raise HTTPException(status_code=404, detail="Opportunity not found")

    opportunity.status = "PROCESSING"
    db.commit()

    # ── 1. Run Gemini agent — always returns, never raises ──
    try:
        proposal = run_agent(db, opportunity)
    except Exception as e:
        # Absolute last-resort fail-closed handler
        logger.exception("Unexpected crash in run_agent")
        proposal_error = f"System error: {type(e).__name__}: {e}"
        opportunity.status = "FAILED"
        db.add(AuditLog(
            opportunity_id=opportunity.id, event_type="AGENT_CRASHED",
            payload_json=json.dumps({"error": proposal_error})
        ))
        db.commit()
        raise HTTPException(status_code=500, detail=proposal_error)

    db.add(AuditLog(
        opportunity_id=opportunity.id, event_type="AGENT_RAN",
        payload_json=json.dumps({
            "status": proposal.status, "action": proposal.action,
            "discount_proposed": proposal.discount_percent,
            "tools_called": [t.tool_name for t in proposal.tools_called],
            "error": proposal.error,
        })
    ))
    db.commit()

    # ── 2. Agent failed — fail CLOSED, no action ──
    if proposal.status == "FAILED":
        decision = AgentDecision(
            opportunity_id=opportunity.id, proposed_action="NONE",
            confidence=0.0,
            reasoning_json=json.dumps([f"Agent error: {proposal.error}"]),
            tools_called_json=json.dumps([t.model_dump() for t in proposal.tools_called]),
            policy_status="FAILED"
        )
        db.add(decision)
        opportunity.status = "FAILED"
        db.commit()
        db.add(AuditLog(
            opportunity_id=opportunity.id, event_type="ACTION_FAILED",
            payload_json=json.dumps({
                "reason": "agent_error", "error": proposal.error,
                "no_action_taken": True, "fail_closed": True
            })
        ))
        db.commit()
        return {
            "opportunity_id": opportunity_id, "policy_status": "FAILED",
            "error": proposal.error, **serialize_decision(decision)
        }

    # ── 3. Policy evaluation — pure deterministic logic, no LLM ──
    policy_result = evaluate_policy(db, proposal, opportunity)

    db.add(AuditLog(
        opportunity_id=opportunity.id, event_type="POLICY_EVALUATED",
        payload_json=json.dumps({
            "final_status": policy_result.final_status,
            "blocking_rule": policy_result.blocking_rule,
            "discount_proposed": proposal.discount_percent,
            "rules_evaluated": len(policy_result.rule_results),
            "rules": [{"rule": r.rule_name, "passed": r.passed, "is_hard_block": r.is_hard_block} for r in policy_result.rule_results]
        })
    ))
    db.commit()

    # ── 4. Persist decision ──
    decision = AgentDecision(
        opportunity_id=opportunity.id,
        proposed_action=proposal.action or "NO_ACTION",
        discount_percent=proposal.discount_percent,
        confidence=proposal.confidence or 0.0,
        reasoning_json=json.dumps(proposal.reasoning or []),
        tools_called_json=json.dumps([t.model_dump() for t in proposal.tools_called]),
        policy_status=policy_result.final_status
    )
    db.add(decision)
    db.commit()

    for r in policy_result.rule_results:
        db.add(PolicyCheck(
            decision_id=decision.id, rule_name=r.rule_name, passed=r.passed,
            proposed_value=r.proposed_value, allowed_value=r.allowed_value,
            message=r.message, is_hard_block=r.is_hard_block
        ))

    execution = ActionExecution(
        decision_id=decision.id,
        status=policy_result.final_status.lower()
    )
    db.add(execution)
    db.commit()

    # ── 5. Routing audit ──
    event_map = {
        "AUTO_APPROVED":    "ACTION_AUTO_APPROVED",
        "PENDING_APPROVAL": "ACTION_PENDING_APPROVAL",
        "HARD_BLOCKED":     "ACTION_HARD_BLOCKED",
    }
    db.add(AuditLog(
        opportunity_id=opportunity.id,
        event_type=event_map.get(policy_result.final_status, "ACTION_UNKNOWN"),
        payload_json=json.dumps({
            "decision_id": decision.id,
            "action": proposal.action,
            "discount_percent": proposal.discount_percent,
            "blocking_rule": policy_result.blocking_rule,
        })
    ))
    db.commit()

    # ── 6. Auto-execute if approved ──
    exec_result_data = None
    if policy_result.final_status == "AUTO_APPROVED":
        exec_res = execute_action(db, decision.id)
        exec_result_data = exec_res.model_dump()
        db.refresh(execution)

        # Rich Razorpay audit entry
        razorpay_details = {}
        if exec_res.status == "executed":
            razorpay_details = {
                "provider": "Razorpay",
                "mode": "test",
                "payment_link_id": exec_res.razorpay_payment_link_id,
                "payment_link_url": exec_res.razorpay_payment_link_url,
                "amount_paise": exec_res.amount_paise,
                "amount_inr": (exec_res.amount_paise / 100.0) if exec_res.amount_paise else None,
                "status": "LINK_CREATED",
                "no_action_taken": False,
            }
        else:
            razorpay_details = {
                "provider": "Razorpay",
                "status": "FAILED",
                "error": exec_res.error,
                "no_action_taken": True,   # fail closed — payment NOT marked as success
                "fail_closed": True,
            }

        db.add(AuditLog(
            opportunity_id=opportunity.id,
            event_type="ACTION_EXECUTED" if exec_res.status == "executed" else "ACTION_FAILED",
            payload_json=json.dumps(razorpay_details)
        ))
        db.commit()

    opportunity.status = "COMPLETED"
    db.commit()

    policy_checks = db.query(PolicyCheck).filter(PolicyCheck.decision_id == decision.id).all()
    customer = db.query(Customer).filter(Customer.id == opportunity.customer_id).first()
    cart = db.query(Cart).filter(Cart.id == opportunity.cart_id).first() if opportunity.cart_id else None

    return {
        "opportunity_id": opportunity_id,
        "policy_status": policy_result.final_status,
        "blocking_rule": policy_result.blocking_rule,
        "execution_result": exec_result_data,
        **serialize_decision(
            decision, policy_checks=policy_checks, execution=execution,
            customer_name=customer.name if customer else None,
            cart_total=cart.total_value if cart else None
        )
    }


@router.get("/decisions")
def list_decisions(db: Session = Depends(get_db)):
    decisions = db.query(AgentDecision).order_by(AgentDecision.created_at.desc()).all()
    result = []
    for d in decisions:
        checks = db.query(PolicyCheck).filter(PolicyCheck.decision_id == d.id).all()
        ex     = db.query(ActionExecution).filter(ActionExecution.decision_id == d.id).first()
        opp    = db.query(Opportunity).filter(Opportunity.id == d.opportunity_id).first()
        cust   = db.query(Customer).filter(Customer.id == opp.customer_id).first() if opp else None
        cart   = db.query(Cart).filter(Cart.id == opp.cart_id).first() if (opp and opp.cart_id) else None
        result.append(serialize_decision(d, policy_checks=checks, execution=ex,
            customer_name=cust.name if cust else None,
            cart_total=cart.total_value if cart else None))
    return result


@router.get("/decisions/{id}")
def get_decision(id: int, db: Session = Depends(get_db)):
    d = db.query(AgentDecision).filter(AgentDecision.id == id).first()
    if not d:
        raise HTTPException(status_code=404, detail="Decision not found")
    checks = db.query(PolicyCheck).filter(PolicyCheck.decision_id == id).all()
    ex     = db.query(ActionExecution).filter(ActionExecution.decision_id == id).first()
    opp    = db.query(Opportunity).filter(Opportunity.id == d.opportunity_id).first()
    cust   = db.query(Customer).filter(Customer.id == opp.customer_id).first() if opp else None
    cart   = db.query(Cart).filter(Cart.id == opp.cart_id).first() if (opp and opp.cart_id) else None
    return serialize_decision(d, policy_checks=checks, execution=ex,
        customer_name=cust.name if cust else None,
        cart_total=cart.total_value if cart else None)

