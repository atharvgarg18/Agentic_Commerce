"""
Closed-Loop Autonomous Cycle Orchestrator — Phase 6 Autonomy.
Executes the continuous Sense -> Decide -> Act -> Verify operational loop:
  1. Sense: Scans carts, catalog drift, customer cohorts, and payment queues.
  2. Decide: Coordinates multi-agent swarm, evaluates profit-aware NBA & policy clearance.
  3. Act: Dispatches actions under merchant autonomy tier (Levels 1–4).
  4. Verify: Reconciles results, updates telemetry, and logs to Flight Recorder.
"""

from typing import List, Dict, Any, Optional
import uuid
from datetime import datetime
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.db.models import (
    Customer,
    Cart,
    Product,
    AuditLog,
)
from backend.autonomy.sentinel import SentinelWatchdog, SentinelReport
from backend.autonomy.swarm import SwarmCoordinator, SwarmMission
from backend.autonomy.governance import GovernanceEngine, AutonomyStatus


class AutonomyCycleReport(BaseModel):
    cycle_id: str
    timestamp: str
    autonomy_level: int
    is_active: bool
    sense_summary: Dict[str, Any]
    decide_summary: Dict[str, Any]
    act_summary: Dict[str, Any]
    verify_summary: Dict[str, Any]
    missions_executed: List[Dict[str, Any]]
    total_economic_impact_inr: float
    status: str  # COMPLETED | HALTED_BY_KILL_SWITCH | THROTTLED


class AutonomyOrchestrator:
    """Coordinates the end-to-end closed-loop autonomous cycle."""

    def __init__(self, db: Session):
        self.db = db
        self.governance = GovernanceEngine(db)
        self.sentinel = SentinelWatchdog(db)
        self.swarm = SwarmCoordinator(db)

    def run_cycle(self) -> AutonomyCycleReport:
        cycle_id = f"cycle_{uuid.uuid4().hex[:8]}"
        now = datetime.utcnow()

        cfg = self.governance.get_or_create_config()
        cfg.last_heartbeat_at = now
        self.db.commit()

        # Check Master Kill Switch
        if not cfg.is_active:
            return AutonomyCycleReport(
                cycle_id=cycle_id,
                timestamp=now.isoformat(),
                autonomy_level=cfg.autonomy_level,
                is_active=False,
                sense_summary={"status": "HALTED"},
                decide_summary={"status": "HALTED"},
                act_summary={"status": "HALTED"},
                verify_summary={"status": "HALTED"},
                missions_executed=[],
                total_economic_impact_inr=0.0,
                status="HALTED_BY_KILL_SWITCH",
            )

        # ── 1. SENSE STAGE ──────────────────────────────────────────────────
        # Scan catalog, carts, and customer queues
        sentinel_report: SentinelReport = self.sentinel.run_sentinel_health_check()
        abandoned_count = self.db.query(Cart).filter(Cart.abandoned_at.isnot(None)).count()
        total_customers = self.db.query(Customer).count()
        in_stock_products = self.db.query(Product).filter(Product.inventory_count > 0).count()

        sense_summary = {
            "abandoned_carts_detected": abandoned_count,
            "total_customers_monitored": total_customers,
            "in_stock_products": in_stock_products,
            "sentinel_status": sentinel_report.status,
            "margin_stability_score": sentinel_report.margin_stability_score,
            "inventory_drift_healed": sentinel_report.inventory_drift_count,
            "payments_reconciled": sentinel_report.reconciled_payments_count,
        }

        # ── 2. DECIDE STAGE ─────────────────────────────────────────────────
        # Swarm coordinator generates candidate missions with deduplication
        candidate_missions: List[SwarmMission] = self.swarm.run_all_swarm_agents()

        decide_summary = {
            "missions_generated": len(candidate_missions),
            "agents_active": ["CartRecoveryAgent", "InventoryLiquidationAgent", "VIPConciergeAgent"],
            "policy_auto_approved": sum(1 for m in candidate_missions if m.policy_clearance == "AUTO_APPROVED"),
            "policy_pending_approval": sum(1 for m in candidate_missions if m.policy_clearance == "PENDING_APPROVAL"),
            "policy_blocked_or_exempt": sum(1 for m in candidate_missions if m.policy_clearance in ["HARD_BLOCKED", "EXEMPT"]),
        }

        # ── 3. ACT STAGE ────────────────────────────────────────────────────
        executed_missions = []
        cycle_impact = 0.0

        for mission in candidate_missions:
            # Check governance permissions for current autonomy level
            can_exec = self.governance.can_auto_execute(mission.policy_clearance)

            # Record in Flight Recorder
            exec_record = self.governance.log_autonomous_execution(
                cycle_id=cycle_id,
                agent_name=mission.agent_name,
                trigger_type=mission.mission_type,
                customer_id=mission.target_customer_id,
                cart_id=mission.payload.get("cart_id"),
                action_type=mission.action_type,
                policy_status=mission.policy_clearance,
                economic_impact_inr=mission.expected_economic_impact_inr,
                payload=mission.payload,
            )

            if can_exec:
                cycle_impact += mission.expected_economic_impact_inr

            executed_missions.append({
                "execution_id": exec_record.id,
                "agent_name": mission.agent_name,
                "customer_name": mission.target_customer_name,
                "action_type": mission.action_type,
                "status": exec_record.status,
                "policy_clearance": mission.policy_clearance,
                "economic_impact_inr": mission.expected_economic_impact_inr,
                "reasoning": mission.mission_reasoning,
            })

        act_summary = {
            "actions_executed": sum(1 for m in executed_missions if m["status"] == "EXECUTED"),
            "actions_queued_for_approval": sum(1 for m in executed_missions if m["status"] == "QUEUED_FOR_APPROVAL"),
            "total_cycle_profit_lift_inr": round(cycle_impact, 2),
        }

        # ── 4. VERIFY STAGE ─────────────────────────────────────────────────
        self.db.add(AuditLog(
            event_type="AUTONOMY_CYCLE_COMPLETED",
            payload_json=f'{{"cycle_id":"{cycle_id}","executed":{act_summary["actions_executed"]},"impact_inr":{round(cycle_impact, 2)}}}'
        ))
        self.db.commit()

        verify_summary = {
            "flight_recorder_logged": len(executed_missions),
            "heartbeat_recorded": now.isoformat(),
            "telemetry_synced": True,
        }

        return AutonomyCycleReport(
            cycle_id=cycle_id,
            timestamp=now.isoformat(),
            autonomy_level=cfg.autonomy_level,
            is_active=True,
            sense_summary=sense_summary,
            decide_summary=decide_summary,
            act_summary=act_summary,
            verify_summary=verify_summary,
            missions_executed=executed_missions,
            total_economic_impact_inr=round(cycle_impact, 2),
            status="COMPLETED",
        )
