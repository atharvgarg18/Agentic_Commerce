"""
FastAPI router for Growth Intelligence — Phase 4.
Exposes NBA recommendations, RFM cohorts, inventory yield, campaign simulations, and growth triggers.
"""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
import json

from backend.db.database import get_db
from backend.db.models import AuditLog, Customer
from backend.growth.nba_engine import NBAEngine, NBAEvaluation
from backend.growth.cohort_engine import CohortEngine
from backend.growth.inventory_yield import InventoryYieldEngine
from backend.growth.growth_detector import GrowthTriggerDetector
from backend.growth.campaign_simulator import CampaignSimulator, CampaignSimulationInput, CampaignSimulationResult

router = APIRouter(prefix="/api/growth", tags=["growth"])


class EvaluateNBABody(BaseModel):
    customer_id: int
    cart_id: Optional[int] = None
    custom_cart_value: Optional[float] = None
    custom_margin_percent: Optional[float] = None


class ExecuteNBABody(BaseModel):
    customer_id: int
    action_type: str
    discount_percent: float = 0.0
    discount_amount_inr: float = 0.0
    note: Optional[str] = None


# ── 1. Next Best Action (NBA) ──────────────────────────────────────────────────

@router.get("/nba")
def get_all_nba_recommendations(db: Session = Depends(get_db)):
    """Returns profit-maximizing NBA evaluations across all customers and active carts."""
    engine = NBAEngine(db)
    evals = engine.evaluate_all_active()
    return {
        "count": len(evals),
        "evaluations": [e.dict() for e in evals],
    }


@router.post("/nba/evaluate")
def evaluate_customer_nba(body: EvaluateNBABody, db: Session = Depends(get_db)):
    """Calculates real-time NBA evaluation for a specific customer/basket."""
    engine = NBAEngine(db)
    try:
        evaluation = engine.evaluate_basket(
            customer_id=body.customer_id,
            cart_id=body.cart_id,
            custom_cart_value=body.custom_cart_value,
            custom_margin_percent=body.custom_margin_percent,
        )
        return evaluation.dict()
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/nba/execute")
def execute_nba_action(body: ExecuteNBABody, db: Session = Depends(get_db)):
    """Dispatches or executes an NBA recommendation, logging audit trail."""
    customer = db.query(Customer).filter(Customer.id == body.customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail=f"Customer {body.customer_id} not found")

    if customer.opted_out and body.action_type != "NO_ACTION":
        raise HTTPException(status_code=400, detail="Cannot execute marketing action for opted-out customer.")

    # Record in AuditLog
    log_entry = AuditLog(
        opportunity_id=None,
        session_id=None,
        event_type="NBA_ACTION_EXECUTED",
        payload_json=json.dumps({
            "customer_id": body.customer_id,
            "customer_name": customer.name,
            "action_type": body.action_type,
            "discount_percent": body.discount_percent,
            "discount_amount_inr": body.discount_amount_inr,
            "note": body.note or "Executed via Growth Intelligence Studio",
        }),
    )
    db.add(log_entry)
    db.commit()

    return {
        "status": "executed",
        "action_type": body.action_type,
        "customer_id": body.customer_id,
        "customer_name": customer.name,
        "message": f"Successfully recorded and triggered {body.action_type} for {customer.name}.",
        "audit_log_id": log_entry.id,
    }


# ── 2. Customer RFM & LTV Cohorts ─────────────────────────────────────────────

@router.get("/cohorts")
def get_customer_cohorts(db: Session = Depends(get_db)):
    """Returns predictive RFM segmentation, churn probabilities, and LTV projections."""
    engine = CohortEngine(db)
    return engine.get_cohort_summary()


# ── 3. Product Margin & Inventory Yield Matrix ────────────────────────────────

@router.get("/inventory-yield")
def get_inventory_yield_matrix(db: Session = Depends(get_db)):
    """Returns catalog yield quadrants (Stars, Cash Cows, Slow Movers, Protected Margin)."""
    engine = InventoryYieldEngine(db)
    return engine.get_matrix_summary()


# ── 4. Autonomous Growth Triggers ─────────────────────────────────────────────

@router.get("/triggers")
def get_growth_triggers(db: Session = Depends(get_db)):
    """Returns proactive commercial triggers (cross-sells, upsells, clearance, margin preservation)."""
    detector = GrowthTriggerDetector(db)
    triggers = detector.scan_all_triggers()
    return {
        "count": len(triggers),
        "triggers": [t.dict() for t in triggers],
    }


@router.post("/triggers/detect")
def detect_growth_triggers(db: Session = Depends(get_db)):
    """Scans and surfaces latest proactive growth triggers."""
    detector = GrowthTriggerDetector(db)
    triggers = detector.scan_all_triggers()
    return {
        "detected": len(triggers),
        "triggers": [t.dict() for t in triggers],
    }


# ── 5. Campaign Simulation ─────────────────────────────────────────────────────

@router.post("/simulate-campaign")
def simulate_campaign(input_params: CampaignSimulationInput, db: Session = Depends(get_db)):
    """Simulates expected revenue, gross margin preservation, and ROI for growth campaigns."""
    simulator = CampaignSimulator(db)
    result = simulator.simulate(input_params)
    return result.dict()
