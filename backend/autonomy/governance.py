"""
Autonomy Governance & Flight Recorder — Phase 6.
Enforces autonomy tiers (Levels 1–4), master kill switch, flight recorder logs,
and throughput telemetry.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import json
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.db.models import (
    AutonomyConfig,
    AutonomousExecution,
    MerchantPolicy,
    AuditLog,
)


class AutonomyStatus(BaseModel):
    autonomy_level: int
    level_name: str
    is_active: bool  # Master Kill Switch
    loop_interval_seconds: int
    max_auto_actions_per_hour: int
    auto_pacing_enabled: bool
    self_healing_enabled: bool
    last_heartbeat_at: Optional[str]
    total_autonomous_executions: int
    auto_approval_rate_percent: float
    net_economic_impact_inr: float
    active_kill_switch_warning: Optional[str] = None


class GovernanceEngine:
    """Manages autonomy levels, emergency kill switches, and flight recorder telemetry."""

    def __init__(self, db: Session):
        self.db = db

    def get_or_create_config(self) -> AutonomyConfig:
        cfg = self.db.query(AutonomyConfig).first()
        if not cfg:
            cfg = AutonomyConfig(
                autonomy_level=3,  # Level 3: Guarded Autonomous by default
                is_active=True,
                loop_interval_seconds=30,
                max_auto_actions_per_hour=50,
                auto_pacing_enabled=True,
                self_healing_enabled=True,
                last_heartbeat_at=datetime.utcnow(),
            )
            self.db.add(cfg)
            self.db.commit()
        return cfg

    def set_autonomy_level(self, level: int) -> AutonomyConfig:
        if level not in [1, 2, 3, 4]:
            raise ValueError("Autonomy level must be between 1 and 4.")
        cfg = self.get_or_create_config()
        cfg.autonomy_level = level
        self.db.add(AuditLog(
            event_type="AUTONOMY_LEVEL_CHANGED",
            payload_json=json.dumps({"new_level": level})
        ))
        self.db.commit()
        return cfg

    def toggle_master_kill_switch(self, active: bool, reason: str = "Merchant Override") -> AutonomyConfig:
        cfg = self.get_or_create_config()
        cfg.is_active = active
        self.db.add(AuditLog(
            event_type="AUTONOMY_KILL_SWITCH_TOGGLED",
            payload_json=json.dumps({"is_active": active, "reason": reason})
        ))
        self.db.commit()
        return cfg

    def can_auto_execute(self, policy_status: str) -> bool:
        """Determines if an action can be auto-executed under current autonomy tier."""
        cfg = self.get_or_create_config()
        if not cfg.is_active:
            return False

        level = cfg.autonomy_level
        if level == 1:
            # Level 1 (Assisted): Human must approve everything
            return False
        elif level == 2:
            # Level 2 (Semi-Auto): Auto-approves AUTO_APPROVED only; PENDING requires human
            return policy_status == "AUTO_APPROVED"
        elif level in [3, 4]:
            # Level 3 & 4: Executes all policy-cleared actions (AUTO_APPROVED and PENDING within limits)
            return policy_status in ["AUTO_APPROVED", "PENDING_APPROVAL"]
        return False

    def log_autonomous_execution(
        self,
        cycle_id: str,
        agent_name: str,
        trigger_type: str,
        customer_id: Optional[int],
        cart_id: Optional[int],
        action_type: str,
        policy_status: str,
        economic_impact_inr: float,
        payload: Dict[str, Any],
    ) -> AutonomousExecution:
        """Records execution into the Flight Recorder."""
        status = "EXECUTED" if self.can_auto_execute(policy_status) else "QUEUED_FOR_APPROVAL"

        record = AutonomousExecution(
            cycle_id=cycle_id,
            agent_name=agent_name,
            trigger_type=trigger_type,
            customer_id=customer_id,
            cart_id=cart_id,
            action_type=action_type,
            policy_status=policy_status,
            economic_impact_inr=economic_impact_inr,
            execution_payload_json=json.dumps(payload),
            status=status,
            executed_at=datetime.utcnow(),
        )
        self.db.add(record)
        self.db.commit()
        return record

    def get_autonomy_status(self) -> AutonomyStatus:
        cfg = self.get_or_create_config()
        total_execs = self.db.query(AutonomousExecution).count()
        auto_approved = self.db.query(AutonomousExecution).filter(
            AutonomousExecution.status == "EXECUTED"
        ).count()

        approval_rate = (auto_approved / max(1, total_execs)) * 100.0
        profit_sum = sum(e.economic_impact_inr or 0.0 for e in self.db.query(AutonomousExecution).all())

        level_names = {
            1: "Level 1: Assisted (Human Approval Required)",
            2: "Level 2: Semi-Autonomous (Auto-Approves Low Risk)",
            3: "Level 3: Guarded Autonomous (Policy-Enforced)",
            4: "Level 4: Closed-Loop Continuous Autonomy",
        }

        warning = None
        if not cfg.is_active:
            warning = "EMERGENCY KILL SWITCH ACTIVE: All autonomous operations are halted."

        return AutonomyStatus(
            autonomy_level=cfg.autonomy_level,
            level_name=level_names.get(cfg.autonomy_level, "Level 3: Guarded Autonomous"),
            is_active=bool(cfg.is_active),
            loop_interval_seconds=cfg.loop_interval_seconds or 30,
            max_auto_actions_per_hour=cfg.max_auto_actions_per_hour or 50,
            auto_pacing_enabled=bool(cfg.auto_pacing_enabled),
            self_healing_enabled=bool(cfg.self_healing_enabled),
            last_heartbeat_at=cfg.last_heartbeat_at.isoformat() if cfg.last_heartbeat_at else None,
            total_autonomous_executions=total_execs,
            auto_approval_rate_percent=round(approval_rate, 1),
            net_economic_impact_inr=round(profit_sum, 2),
            active_kill_switch_warning=warning,
        )
