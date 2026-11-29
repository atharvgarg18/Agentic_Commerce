from sqlalchemy.orm import Session
from backend.db.models import AgentDecision, ActionExecution, Opportunity, Cart, Customer
from backend.agent.schemas import ExecutionResult
from backend.execution.razorpay_client import get_razorpay_client
from backend.execution.mock_executor import execute_mock_upsell, execute_mock_reengagement
from datetime import datetime

def execute_action(db: Session, decision_id: int) -> ExecutionResult:
    decision = db.query(AgentDecision).filter(AgentDecision.id == decision_id).first()
    if not decision:
        return ExecutionResult(status="failed", error="Decision not found")
        
    execution = db.query(ActionExecution).filter(ActionExecution.decision_id == decision_id).first()
    if not execution:
        return ExecutionResult(status="failed", error="Execution record not found")
    
    if execution.status == "executed":
        return ExecutionResult(
            status="executed",
            razorpay_order_id=execution.razorpay_order_id,
            razorpay_payment_link_id=execution.razorpay_payment_link_id,
            razorpay_payment_link_url=execution.razorpay_payment_link_url,
            amount_paise=execution.amount_paise
        )

    if execution.status not in ["approved", "auto_approved"]:
        return ExecutionResult(status="failed", error=f"Cannot execute from status: {execution.status}")

    opportunity = db.query(Opportunity).filter(Opportunity.id == decision.opportunity_id).first()
    customer = db.query(Customer).filter(Customer.id == opportunity.customer_id).first()

    try:
        if decision.proposed_action == "ABANDONED_CART_RECOVERY":
            cart = db.query(Cart).filter(Cart.id == opportunity.cart_id).first()
            discount = decision.discount_percent or 0.0
            amount_inr = cart.total_value * (1 - discount/100.0)
            amount_paise = int(amount_inr * 100)
            
            client = get_razorpay_client()
            link = client.create_payment_link(
                amount_paise=amount_paise,
                customer_name=customer.name,
                customer_email=customer.email,
                customer_phone=customer.phone,
                description=f"Complete your purchase (Cart #{cart.id})",
                notes={"decision_id": str(decision_id)}
            )
            
            execution.status = "executed"
            execution.razorpay_payment_link_id = link.get("id")
            execution.razorpay_payment_link_url = link.get("short_url")
            execution.amount_paise = amount_paise
            execution.executed_at = datetime.utcnow()
            db.commit()
            return ExecutionResult(
                status="executed",
                razorpay_payment_link_id=link.get("id"),
                razorpay_payment_link_url=link.get("short_url"),
                amount_paise=amount_paise
            )
            
        elif decision.proposed_action == "UPSELL":
            res = execute_mock_upsell(customer, None, db)
            execution.status = "executed"
            execution.executed_at = datetime.utcnow()
            db.commit()
            return ExecutionResult(status="executed")
            
        elif decision.proposed_action == "RE_ENGAGEMENT":
            res = execute_mock_reengagement(customer, db)
            execution.status = "executed"
            execution.executed_at = datetime.utcnow()
            db.commit()
            return ExecutionResult(status="executed")
        else:
            execution.status = "executed"
            execution.executed_at = datetime.utcnow()
            db.commit()
            return ExecutionResult(status="executed")
            
    except Exception as e:
        execution.status = "failed"
        execution.error_message = str(e)
        db.commit()
        return ExecutionResult(status="failed", error=str(e))
