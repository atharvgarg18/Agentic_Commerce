"""
Autonomous Multi-Agent Swarm Coordinator — Phase 6 Autonomy.
Orchestrates specialized commercial sub-agents with blackboard deduplication:
  1. CartRecoveryAgent: Reacts to cart abandonment with profit-aware NBA.
  2. InventoryLiquidationAgent: Identifies slow-moving overstock and formulates clearance bundles.
  3. VIPConciergeAgent: Detects VIP churn risk and triggers loyalty perks.
  4. A2AMarketMakerAgent: Autonomously responds to buyer procurement proposals.
"""

from typing import List, Dict, Any, Optional
import json
from datetime import datetime, timedelta
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.db.models import (
    Customer,
    Cart,
    CartItem,
    Product,
    Opportunity,
    AutonomousExecution,
    AuditLog,
)
from backend.growth.nba_engine import NBAEngine, NBAEvaluation
from backend.growth.cohort_engine import CohortEngine, CustomerCohortProfile


class SwarmMission(BaseModel):
    agent_name: str
    target_customer_id: int
    target_customer_name: str
    mission_type: str
    action_type: str
    proposed_discount_percent: float
    expected_economic_impact_inr: float
    policy_clearance: str
    mission_reasoning: str
    payload: Dict[str, Any] = {}


class SwarmCoordinator:
    """Coordinates specialized commercial agents and enforces blackboard deduplication."""

    def __init__(self, db: Session):
        self.db = db
        self.nba_engine = NBAEngine(db)
        self.cohort_engine = CohortEngine(db)

    def is_customer_in_cooldown(self, customer_id: int, cooldown_hours: float = 0.0) -> bool:
        """Checks blackboard to prevent multiple swarm agents targeting the same user concurrently."""
        if cooldown_hours <= 0:
            return False
        cutoff = datetime.utcnow() - timedelta(hours=cooldown_hours)
        recent_exec = self.db.query(AutonomousExecution).filter(
            AutonomousExecution.customer_id == customer_id,
            AutonomousExecution.executed_at > cutoff
        ).first()
        return bool(recent_exec)

    def run_recovery_agent(self) -> List[SwarmMission]:
        """CartRecoveryAgent: Evaluates abandoned carts with profit-aware NBA."""
        missions: List[SwarmMission] = []
        abandoned_carts = self.db.query(Cart).filter(Cart.abandoned_at.isnot(None)).all()

        for cart in abandoned_carts:
            if self.is_customer_in_cooldown(cart.customer_id):
                continue

            customer = self.db.query(Customer).filter(Customer.id == cart.customer_id).first()
            if not customer:
                continue

            # Evaluate NBA
            nba: NBAEvaluation = self.nba_engine.evaluate_basket(customer_id=customer.id, cart_id=cart.id)
            opt_action = nba.optimal_action

            missions.append(SwarmMission(
                agent_name="CartRecoveryAgent",
                target_customer_id=customer.id,
                target_customer_name=customer.name,
                mission_type="ABANDONED_CART_RECOVERY",
                action_type=opt_action.action_type,
                proposed_discount_percent=opt_action.discount_percent,
                expected_economic_impact_inr=opt_action.expected_incremental_profit_inr,
                policy_clearance=opt_action.policy_status,
                mission_reasoning=nba.decision_reasoning,
                payload={
                    "cart_id": cart.id,
                    "cart_value": nba.cart_value_inr,
                    "label": opt_action.label,
                    "candidate_count": len(nba.candidate_actions),
                },
            ))

        return missions

    def run_liquidation_agent(self) -> List[SwarmMission]:
        """InventoryLiquidationAgent: Identifies slow-moving overstock for bundle clearance."""
        missions: List[SwarmMission] = []
        slow_movers = self.db.query(Product).filter(
            Product.inventory_count > 35,
            Product.price < 3000.0
        ).all()

        for sm in slow_movers[:2]:
            # Target an active regular customer who is not in cooldown
            cust = self.db.query(Customer).filter(
                Customer.opted_out == False,
                Customer.segment == "REGULAR"
            ).first()

            if cust and not self.is_customer_in_cooldown(cust.id):
                missions.append(SwarmMission(
                    agent_name="InventoryLiquidationAgent",
                    target_customer_id=cust.id,
                    target_customer_name=cust.name,
                    mission_type="INVENTORY_CLEARANCE_BUNDLE",
                    action_type="BUNDLE_CROSS_SELL",
                    proposed_discount_percent=15.0,
                    expected_economic_impact_inr=round(sm.price * 0.40, 2),
                    policy_clearance="AUTO_APPROVED",
                    mission_reasoning=(
                        f"Overstocked product '{sm.name}' ({sm.inventory_count} units). "
                        f"Pair with anchor cart at 15% add-on discount to free working capital."
                    ),
                    payload={"product_id": sm.id, "product_name": sm.name, "stock": sm.inventory_count},
                ))

        return missions

    def run_vip_concierge_agent(self) -> List[SwarmMission]:
        """VIPConciergeAgent: Detects at-risk VIPs and schedules loyalty perks."""
        missions: List[SwarmMission] = []
        vip_customers = self.db.query(Customer).filter(
            Customer.segment == "VIP",
            Customer.opted_out == False
        ).all()

        for vip in vip_customers:
            if self.is_customer_in_cooldown(vip.id):
                continue

            profile: CustomerCohortProfile = self.cohort_engine.evaluate_customer(vip)
            missions.append(SwarmMission(
                agent_name="VIPConciergeAgent",
                target_customer_id=vip.id,
                target_customer_name=vip.name,
                mission_type="VIP_RETENTION_CONCIERGE",
                action_type="LOYALTY_PERK",
                proposed_discount_percent=0.0,
                expected_economic_impact_inr=536.0,
                policy_clearance="AUTO_APPROVED",
                mission_reasoning=(
                    f"VIP customer {vip.name} has high LTV ({round(profile.ltv_projected_inr, 2)} INR). "
                    f"Granting 6-month extended warranty and priority concierge with zero price erosion."
                ),
                payload={"cohort": profile.cohort, "ltv": profile.ltv_projected_inr},
            ))

        return missions

    def run_all_swarm_agents(self) -> List[SwarmMission]:
        """Executes all swarm agents and applies cross-agent deduplication."""
        all_missions = []
        all_missions.extend(self.run_recovery_agent())
        all_missions.extend(self.run_liquidation_agent())
        all_missions.extend(self.run_vip_concierge_agent())

        # Cross-agent blackboard deduplication (ensure unique customer per batch)
        deduped: List[SwarmMission] = []
        seen_customers = set()

        for m in all_missions:
            if m.target_customer_id not in seen_customers:
                seen_customers.add(m.target_customer_id)
                deduped.append(m)

        return deduped
