"""
FastAPI router for Autonomy — Phase 6.
Exposes closed-loop orchestration, multi-agent swarm telemetry,
sentinel self-healing, emergency kill switch, and flight recorder audit logs.
"""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
import json

from backend.db.database import get_db
from backend.db.models import AutonomousExecution, AutonomyConfig
from backend.autonomy.orchestrator import AutonomyOrchestrator
from backend.autonomy.governance import GovernanceEngine
from backend.autonomy.sentinel import SentinelWatchdog

router = APIRouter(prefix="/api/autonomy", tags=["autonomy"])


class ConfigureAutonomyInput(BaseModel):
    autonomy_level: int  # 1 to 4
    loop_interval_seconds: Optional[int] = None
    max_auto_actions_per_hour: Optional[int] = None
    auto_pacing_enabled: Optional[bool] = None
    self_healing_enabled: Optional[bool] = None


class KillSwitchInput(BaseModel):
    active: bool
    reason: Optional[str] = "Merchant Manual Toggle"


# ── 1. Status & Configuration ──────────────────────────────────────────────────

@router.get("/status")
def get_autonomy_status(db: Session = Depends(get_db)):
    """Returns real-time autonomy level, kill switch status, throughput, and heartbeat."""
    gov = GovernanceEngine(db)
    status = gov.get_autonomy_status()
    return status.dict()


@router.post("/configure")
def configure_autonomy(input_data: ConfigureAutonomyInput, db: Session = Depends(get_db)):
    """Configures autonomy tier (Levels 1–4) and execution pacing parameters."""
    gov = GovernanceEngine(db)
    try:
        cfg = gov.set_autonomy_level(input_data.autonomy_level)
        if input_data.loop_interval_seconds is not None:
            cfg.loop_interval_seconds = input_data.loop_interval_seconds
        if input_data.max_auto_actions_per_hour is not None:
            cfg.max_auto_actions_per_hour = input_data.max_auto_actions_per_hour
        if input_data.auto_pacing_enabled is not None:
            cfg.auto_pacing_enabled = input_data.auto_pacing_enabled
        if input_data.self_healing_enabled is not None:
            cfg.self_healing_enabled = input_data.self_healing_enabled
        db.commit()
        return gov.get_autonomy_status().dict()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/kill-switch")
def toggle_emergency_kill_switch(input_data: KillSwitchInput, db: Session = Depends(get_db)):
    """Emergency master switch: Instantly halts or resumes all autonomous agent operations."""
    gov = GovernanceEngine(db)
    gov.toggle_master_kill_switch(active=input_data.active, reason=input_data.reason or "Merchant Manual Toggle")
    return gov.get_autonomy_status().dict()


# ── 2. Closed-Loop Execution Cycle ─────────────────────────────────────────────

@router.post("/cycle")
def trigger_autonomous_cycle(db: Session = Depends(get_db)):
    """Triggers an immediate closed-loop Sense -> Decide -> Act -> Verify cycle."""
    orchestrator = AutonomyOrchestrator(db)
    report = orchestrator.run_cycle()
    return report.dict()


# ── 3. Flight Recorder & Audit ─────────────────────────────────────────────────

@router.get("/executions")
def get_flight_recorder_executions(limit: int = 50, db: Session = Depends(get_db)):
    """Returns chronological audit log of all autonomous agent actions."""
    records = db.query(AutonomousExecution).order_by(AutonomousExecution.executed_at.desc()).limit(limit).all()
    serialized = []
    for r in records:
        serialized.append({
            "id": r.id,
            "cycle_id": r.cycle_id,
            "agent_name": r.agent_name,
            "trigger_type": r.trigger_type,
            "customer_id": r.customer_id,
            "cart_id": r.cart_id,
            "action_type": r.action_type,
            "policy_status": r.policy_status,
            "economic_impact_inr": r.economic_impact_inr,
            "status": r.status,
            "payload": json.loads(r.execution_payload_json or "{}"),
            "executed_at": r.executed_at.isoformat() if r.executed_at else None,
        })
    return {
        "count": len(serialized),
        "executions": serialized,
    }


# ── 4. Sentinel & Self-Healing Watchdog ────────────────────────────────────────

@router.get("/sentinel")
def get_sentinel_report(db: Session = Depends(get_db)):
    """Returns Sentinel health report, margin anomaly meters, and self-healing logs."""
    sentinel = SentinelWatchdog(db)
    report = sentinel.run_sentinel_health_check()
    return report.dict()


@router.post("/sentinel/reconcile")
def run_sentinel_reconcile(db: Session = Depends(get_db)):
    """Runs on-demand self-healing: replaces OOS products and reconciles stalled orders."""
    sentinel = SentinelWatchdog(db)
    drift = sentinel.heal_inventory_drift()
    stalled = sentinel.reconcile_pending_payments()
    report = sentinel.run_sentinel_health_check()
    return {
        "inventory_drift_healed": len(drift),
        "payments_reconciled": len(stalled),
        "report": report.dict(),
    }
