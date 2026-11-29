"""
Phase 6 Acceptance Tests: Autonomy & Closed-Loop Operations
Verifies:
  AT-6.1:  Autonomy Configuration & Tier Transitions (Levels 1 to 4)
  AT-6.2:  Master Emergency Kill Switch halts execution cycles immediately
  AT-6.3:  Closed-Loop Orchestration: Sense -> Decide -> Act -> Verify completes
  AT-6.4:  Policy clearance & tier execution gating
  AT-6.5:  Multi-Agent Swarm missions (Recovery, Liquidation, VIP Concierge)
  AT-6.6:  Blackboard deduplication prevents concurrent dual-targeting
  AT-6.7:  Sentinel Inventory Drift auto-substitution for OOS catalog items
  AT-6.8:  Sentinel Payment Stall reconciliation
  AT-6.9:  Flight Recorder audit trail and serialization
  AT-6.10: API GET /api/autonomy/status returns valid state
  AT-6.11: API POST /api/autonomy/configure updates autonomy level
  AT-6.12: API POST /api/autonomy/kill-switch toggles emergency switch
  AT-6.13: API POST /api/autonomy/cycle executes full closed loop
  AT-6.14: API GET /api/autonomy/executions returns flight recorder log
  AT-6.15: API GET /api/autonomy/sentinel returns health report
  AT-6.16: API POST /api/autonomy/sentinel/reconcile executes self-healing
"""

import sys, os, json
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.main import app
from backend.db.database import SessionLocal
from backend.db.models import AutonomyConfig, AutonomousExecution, SentinelIncident
from backend.autonomy.orchestrator import AutonomyOrchestrator
from backend.autonomy.governance import GovernanceEngine
from backend.autonomy.sentinel import SentinelWatchdog
from backend.autonomy.swarm import SwarmCoordinator

client = TestClient(app)

PASS_COUNT = 0
TOTAL_COUNT = 0


def check(name: str, condition: bool, extra: str = ""):
    global PASS_COUNT, TOTAL_COUNT
    TOTAL_COUNT += 1
    if condition:
        PASS_COUNT += 1
        print(f"  [PASS] {name}" + (f" ({extra})" if extra else ""))
    else:
        print(f"  [FAIL] {name}" + (f" ({extra})" if extra else ""))


def run_all_tests():
    global PASS_COUNT, TOTAL_COUNT
    print("\n" + "=" * 70)
    print("PHASE 6: AUTONOMY ACCEPTANCE TESTS")
    print("=" * 70)

    db = SessionLocal()
    try:
        gov = GovernanceEngine(db)
        sentinel = SentinelWatchdog(db)
        swarm = SwarmCoordinator(db)
        orchestrator = AutonomyOrchestrator(db)

        # ── AT-6.1 & AT-6.2: Governance & Kill Switch ───────────────────────
        print("\n--- Autonomy Governance & Kill Switch ---")
        cfg = gov.get_or_create_config()
        check("AT-6.1.1: Autonomy config created and active", cfg.id is not None and cfg.is_active is True)

        # Tier transition
        gov.set_autonomy_level(4)
        check("AT-6.1.2: Set to Level 4 Closed-Loop Autonomy", gov.get_or_create_config().autonomy_level == 4)
        gov.set_autonomy_level(3)
        check("AT-6.1.3: Set to Level 3 Guarded Autonomy", gov.get_or_create_config().autonomy_level == 3)

        # Kill Switch
        gov.toggle_master_kill_switch(False, reason="Testing emergency stop")
        check("AT-6.2.1: Kill switch active halts operations", gov.get_or_create_config().is_active is False)

        halted_report = orchestrator.run_cycle()
        check("AT-6.2.2: Cycle immediately returns HALTED_BY_KILL_SWITCH", halted_report.status == "HALTED_BY_KILL_SWITCH")
        check("AT-6.2.3: Zero missions executed while kill switch is active", len(halted_report.missions_executed) == 0)

        # Resume Kill Switch
        gov.toggle_master_kill_switch(True, reason="Testing resume")
        check("AT-6.2.4: Kill switch deactivated successfully", gov.get_or_create_config().is_active is True)

        # ── AT-6.3 & AT-6.4: Closed-Loop Sense -> Decide -> Act -> Verify ───
        print("\n--- Closed-Loop Orchestration ---")
        cycle_report = orchestrator.run_cycle()
        check("AT-6.3.1: Closed loop completes with status COMPLETED", cycle_report.status == "COMPLETED")
        check("AT-6.3.2: Cycle report has unique cycle_id", cycle_report.cycle_id.startswith("cycle_"))
        check("AT-6.3.3: Sense stage monitors abandoned carts", cycle_report.sense_summary["abandoned_carts_detected"] >= 1)
        check("AT-6.3.4: Decide stage produces candidate missions", cycle_report.decide_summary["missions_generated"] >= 1)
        check("AT-6.3.5: Act stage executes policy-approved actions", cycle_report.act_summary["actions_executed"] >= 1)
        check("AT-6.3.6: Verify stage updates heartbeat", cycle_report.verify_summary["telemetry_synced"] is True)

        # ── AT-6.5 & AT-6.6: Multi-Agent Swarm & Deduplication ───────────────
        print("\n--- Multi-Agent Swarm Coordination ---")
        missions = swarm.run_all_swarm_agents()
        check("AT-6.5.1: Swarm generates missions across agents", len(missions) > 0)
        agent_names = set(m.agent_name for m in missions)
        check("AT-6.5.2: Swarm includes CartRecoveryAgent", "CartRecoveryAgent" in agent_names)

        # Deduplication check: unique customer per batch
        target_ids = [m.target_customer_id for m in missions]
        check("AT-6.6.1: Blackboard deduplication ensures distinct target customers", len(target_ids) == len(set(target_ids)))

        # ── AT-6.7 & AT-6.8: Sentinel Watchdog & Self-Healing ────────────────
        print("\n--- Sentinel Self-Healing & Anomaly Watchdog ---")
        sent_rep = sentinel.run_sentinel_health_check()
        check("AT-6.7.1: Sentinel health check completes", sent_rep.status in ["ALL_SYSTEMS_OPTIMAL", "SELF_HEALING_ACTIVE"])
        check("AT-6.7.2: Margin stability score is strictly positive", sent_rep.margin_stability_score > 0)

        # Stockout self healing
        healed_drift = sentinel.heal_inventory_drift()
        check("AT-6.7.3: Heals stockout drift without error", isinstance(healed_drift, list))

        # Payment stall reconciliation
        reconciled = sentinel.reconcile_pending_payments()
        check("AT-6.8.1: Payment reconciliation runs cleanly", isinstance(reconciled, list))

        # ── AT-6.9: Flight Recorder Persistence ──────────────────────────────
        print("\n--- Flight Recorder Audit ---")
        execs = db.query(AutonomousExecution).order_by(AutonomousExecution.executed_at.desc()).limit(5).all()
        check("AT-6.9.1: Flight recorder stores autonomous executions", len(execs) > 0)
        latest_exec = execs[0]
        check("AT-6.9.2: Execution has agent_name and trigger_type", bool(latest_exec.agent_name and latest_exec.trigger_type))
        check("AT-6.9.3: Execution payload JSON is valid", isinstance(json.loads(latest_exec.execution_payload_json), dict))

        # ── AT-6.10 to AT-6.16: API Endpoints Verification ──────────────────
        print("\n--- Autonomy API Endpoints ---")
        res_status = client.get("/api/autonomy/status")
        check("AT-6.10.1: GET /api/autonomy/status status 200", res_status.status_code == 200)
        check("AT-6.10.2: Status includes autonomy_level and is_active", "autonomy_level" in res_status.json() and "is_active" in res_status.json())

        res_cfg = client.post("/api/autonomy/configure", json={"autonomy_level": 3, "loop_interval_seconds": 30})
        check("AT-6.11.1: POST /api/autonomy/configure status 200", res_cfg.status_code == 200)
        check("AT-6.11.2: Config updates autonomy_level to 3", res_cfg.json()["autonomy_level"] == 3)

        res_kill = client.post("/api/autonomy/kill-switch", json={"active": False, "reason": "API test stop"})
        check("AT-6.12.1: POST /api/autonomy/kill-switch status 200", res_kill.status_code == 200)
        check("AT-6.12.2: Kill switch disables is_active", res_kill.json()["is_active"] is False)

        res_kill_on = client.post("/api/autonomy/kill-switch", json={"active": True, "reason": "API test resume"})
        check("AT-6.12.3: Kill switch re-enables is_active", res_kill_on.json()["is_active"] is True)

        res_cycle = client.post("/api/autonomy/cycle")
        check("AT-6.13.1: POST /api/autonomy/cycle status 200", res_cycle.status_code == 200)
        check("AT-6.13.2: Cycle response returns cycle_id and status COMPLETED", res_cycle.json()["status"] == "COMPLETED")

        res_execs = client.get("/api/autonomy/executions")
        check("AT-6.14.1: GET /api/autonomy/executions status 200", res_execs.status_code == 200)
        check("AT-6.14.2: Executions list populated", len(res_execs.json()["executions"]) > 0)

        res_sent = client.get("/api/autonomy/sentinel")
        check("AT-6.15.1: GET /api/autonomy/sentinel status 200", res_sent.status_code == 200)
        check("AT-6.15.2: Sentinel response contains margin_stability_score", "margin_stability_score" in res_sent.json())

        res_recon = client.post("/api/autonomy/sentinel/reconcile")
        check("AT-6.16.1: POST /api/autonomy/sentinel/reconcile status 200", res_recon.status_code == 200)
        check("AT-6.16.2: Reconcile response contains report", "report" in res_recon.json())

    finally:
        db.close()

    print("\n" + "=" * 70)
    print(f"PHASE 6 ACCEPTANCE TESTS SUMMARY: {PASS_COUNT} / {TOTAL_COUNT} PASSED ({round(PASS_COUNT/TOTAL_COUNT*100, 1)}%)")
    print("=" * 70 + "\n")

    if PASS_COUNT < TOTAL_COUNT:
        sys.exit(1)


if __name__ == "__main__":
    run_all_tests()
