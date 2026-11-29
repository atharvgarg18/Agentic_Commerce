from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from backend.db.database import get_db
from backend.db.models import Opportunity, AgentDecision, ActionExecution, MerchantPolicy

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

@router.get("/summary")
def get_summary(db: Session = Depends(get_db)):
    opps    = db.query(Opportunity).count()
    auto    = db.query(AgentDecision).filter(AgentDecision.policy_status == "AUTO_APPROVED").count()
    pending = db.query(AgentDecision).filter(AgentDecision.policy_status == "PENDING_APPROVAL").count()
    hard    = db.query(AgentDecision).filter(AgentDecision.policy_status == "HARD_BLOCKED").count()

    # "Executed" = payment link created (Razorpay link exists)
    link_created = db.query(ActionExecution).filter(
        ActionExecution.status.in_(["executed", "completed"])
    ).all()

    # "Completed" = payment actually verified as PAID by Razorpay
    completed = db.query(ActionExecution).filter(
        ActionExecution.status == "completed"
    ).all()

    # Revenue: only count verified PAID payments (not just link creation)
    verified_paise = sum(e.amount_paise for e in completed if e.amount_paise)
    verified_inr   = verified_paise / 100.0

    # Payment failures
    payment_failed = db.query(ActionExecution).filter(
        ActionExecution.status == "payment_failed"
    ).count()

    abandoned_recovered = (
        db.query(ActionExecution)
          .join(AgentDecision)
          .filter(
              ActionExecution.status == "completed",
              AgentDecision.proposed_action == "ABANDONED_CART_RECOVERY"
          ).count()
    )

    return {
        "opportunities_detected":         opps,
        "actions_auto_approved":          auto,
        "actions_pending_approval":       pending,
        "actions_hard_blocked":           hard,
        "actions_link_created":           len(link_created),    # Razorpay link sent
        "actions_payment_verified":       len(completed),       # PAID confirmed
        "actions_payment_failed":         payment_failed,
        "total_revenue_recovered_paise":  verified_paise,
        "total_revenue_recovered_inr":    verified_inr,         # VERIFIED payments only
        "abandoned_carts_recovered":      abandoned_recovered,
        "estimated_revenue_simulated_inr": verified_inr,
        "note": (
            "Revenue counts ONLY Razorpay-verified PAID transactions. "
            "Payment link creation alone does NOT count as revenue."
        ),
    }

@router.get("/policy")
def get_policy(db: Session = Depends(get_db)):
    p = db.query(MerchantPolicy).first()
    if not p:
        return {}
    return {
        "id":                         p.id,
        "max_discount_percent":       p.max_discount_percent,
        "auto_approval_limit":        p.auto_approval_limit,
        "auto_approval_limit_label":  f"{p.auto_approval_limit}%",
        "campaign_budget":            p.campaign_budget,
        "campaign_budget_remaining_inr": p.campaign_budget,
        "max_actions_per_customer":   p.max_actions_per_customer,
        "approval_required_above":    p.approval_required_above,
        "summary": {
            "auto_approved_if":    f"discount <= {p.auto_approval_limit}%",
            "approval_required_if": f"{p.auto_approval_limit}% < discount <= {p.max_discount_percent}%",
            "hard_blocked_if":     f"discount > {p.max_discount_percent}%",
        }
    }
