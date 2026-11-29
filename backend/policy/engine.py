from backend.agent.schemas import AgentProposal, PolicyResult, RuleResult
from backend.db.models import MerchantPolicy, Customer, ActionExecution, AgentDecision, PreviousAction, CartItem, Product
from sqlalchemy.orm import Session
from datetime import datetime

def evaluate_policy(db: Session, proposal: AgentProposal, opportunity) -> PolicyResult:
    rule_results = []
    
    policy = db.query(MerchantPolicy).first()
    if not policy:
        return PolicyResult(
            final_status="HARD_BLOCKED",
            rule_results=[RuleResult(rule_name="POLICY_LOAD", passed=False, message="Merchant policy not found — failing closed", is_hard_block=True)],
            blocking_rule="POLICY_LOAD"
        )
    
    customer = db.query(Customer).filter(Customer.id == opportunity.customer_id).first()
    if not customer:
        return PolicyResult(
            final_status="HARD_BLOCKED",
            rule_results=[RuleResult(rule_name="CUSTOMER_LOAD", passed=False, message="Customer not found — failing closed", is_hard_block=True)],
            blocking_rule="CUSTOMER_LOAD"
        )

    # Rule 1: IDEMPOTENCY — check if an action for this opportunity has already been *executed*
    # We join ActionExecution → AgentDecision to find executions for this opportunity
    already_executed = (
        db.query(ActionExecution)
        .join(AgentDecision, ActionExecution.decision_id == AgentDecision.id)
        .filter(
            AgentDecision.opportunity_id == opportunity.id,
            ActionExecution.status == "executed"
        )
        .first()
    )
    rule_results.append(RuleResult(
        rule_name="IDEMPOTENCY",
        passed=already_executed is None,
        message="Action already executed for this opportunity — preventing duplicate" if already_executed else "No prior execution found",
        is_hard_block=True
    ))

    # Rule 2: CUSTOMER_OPT_OUT (hard block)
    rule_results.append(RuleResult(
        rule_name="CUSTOMER_OPT_OUT",
        passed=not customer.opted_out,
        proposed_value="true" if customer.opted_out else "false",
        allowed_value="false (must not be opted out)",
        message="Customer has opted out of all marketing communications" if customer.opted_out else "Customer is opted in",
        is_hard_block=True
    ))

    # Rule 3: MAX_DISCOUNT (hard block)
    discount = proposal.discount_percent or 0.0
    rule_results.append(RuleResult(
        rule_name="MAX_DISCOUNT",
        passed=discount <= policy.max_discount_percent,
        proposed_value=f"{discount}%",
        allowed_value=f"{policy.max_discount_percent}%",
        message=(
            f"Proposed discount {discount}% exceeds maximum allowed {policy.max_discount_percent}%"
            if discount > policy.max_discount_percent
            else f"Discount {discount}% is within the {policy.max_discount_percent}% limit"
        ),
        is_hard_block=True
    ))

    # Rule 4: MAX_ACTIONS_PER_CUSTOMER (soft — warning, not hard block)
    actions_count = db.query(PreviousAction).filter(PreviousAction.customer_id == customer.id).count()
    rule_results.append(RuleResult(
        rule_name="MAX_ACTIONS_PER_CUSTOMER",
        passed=actions_count < policy.max_actions_per_customer,
        proposed_value=str(actions_count + 1),
        allowed_value=str(policy.max_actions_per_customer),
        message=(
            f"Customer already has {actions_count} actions (limit: {policy.max_actions_per_customer})"
            if actions_count >= policy.max_actions_per_customer
            else f"Customer has {actions_count} prior actions (limit: {policy.max_actions_per_customer})"
        ),
        is_hard_block=False
    ))

    # Rule 5: CAMPAIGN_BUDGET (soft — warning)
    executed_records = db.query(ActionExecution).filter(ActionExecution.status == "executed").all()
    total_spent_paise = sum(e.amount_paise for e in executed_records if e.amount_paise)
    total_spent_inr = total_spent_paise / 100.0
    budget_passed = total_spent_inr < policy.campaign_budget
    rule_results.append(RuleResult(
        rule_name="CAMPAIGN_BUDGET",
        passed=budget_passed,
        proposed_value=f"₹{total_spent_inr:.0f} total spent",
        allowed_value=f"₹{policy.campaign_budget:.0f} budget",
        message=f"Campaign: ₹{total_spent_inr:.0f} spent of ₹{policy.campaign_budget:.0f} budget",
        is_hard_block=False
    ))

    # Rule 6: APPROVAL_THRESHOLD (not a hard block — determines routing)
    requires_approval = discount > policy.auto_approval_limit
    rule_results.append(RuleResult(
        rule_name="APPROVAL_THRESHOLD",
        passed=not requires_approval,
        proposed_value=f"{discount}%",
        allowed_value=f"≤{policy.auto_approval_limit}% for auto-approval",
        message=(
            f"Discount {discount}% exceeds auto-approval limit {policy.auto_approval_limit}% — merchant approval required"
            if requires_approval
            else f"Discount {discount}% is within auto-approval limit {policy.auto_approval_limit}%"
        ),
        is_hard_block=False
    ))

    # Rule 7: INVENTORY_CHECK (hard block if insufficient stock)
    inventory_passed = True
    inventory_message = "Sufficient inventory for all cart items"
    if opportunity.cart_id:
        items = db.query(CartItem).filter(CartItem.cart_id == opportunity.cart_id).all()
        for item in items:
            p = db.query(Product).filter(Product.id == item.product_id).first()
            if p and p.inventory_count < item.quantity:
                inventory_passed = False
                inventory_message = (
                    f"Insufficient stock for '{p.name}': {p.inventory_count} available, {item.quantity} required"
                )
                break
        if not items:
            inventory_message = "No cart items to check"
    else:
        inventory_message = "No cart associated — inventory check skipped"
    rule_results.append(RuleResult(
        rule_name="INVENTORY_CHECK",
        passed=inventory_passed,
        message=inventory_message,
        is_hard_block=True
    ))

    # Determine final status
    hard_blocks = [r for r in rule_results if r.is_hard_block and not r.passed]
    if hard_blocks:
        return PolicyResult(
            final_status="HARD_BLOCKED",
            rule_results=rule_results,
            blocking_rule=hard_blocks[0].rule_name
        )

    if requires_approval:
        return PolicyResult(final_status="PENDING_APPROVAL", rule_results=rule_results)

    return PolicyResult(final_status="AUTO_APPROVED", rule_results=rule_results)
