"""
FastAPI router for Measurement & Experimentation — Phase 5.
Exposes A/B tests, Multi-Armed Bandit telemetry, Bayesian posteriors,
causal holdout lift, and sample size calculations.
"""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
import json

from backend.db.database import get_db
from backend.db.models import Experiment, ExperimentVariant
from backend.experimentation.service import ExperimentationService
from backend.experimentation.statistics import calculate_sample_size

router = APIRouter(prefix="/api/experiments", tags=["experiments"])


class CreateVariantInput(BaseModel):
    key: str
    name: str
    description: Optional[str] = None
    is_control: bool = False
    is_holdout: bool = False
    config: Dict[str, Any] = {}
    allocation_weight: float = 1.0


class CreateExperimentInput(BaseModel):
    key: str
    name: str
    description: Optional[str] = None
    experiment_type: str = "AB_TEST"  # AB_TEST | MULTI_ARMED_BANDIT | HOLDOUT_MEASUREMENT
    target_metric: str = "CONVERSION_RATE"
    allocation_strategy: str = "FIXED_SPLIT"
    holdout_percent: float = 10.0
    confidence_level: float = 0.95
    variants: List[CreateVariantInput] = []


class AssignInput(BaseModel):
    customer_id: Optional[int] = None
    session_key: Optional[str] = None


class TrackConversionInput(BaseModel):
    variant_id: int
    revenue: float
    profit: float
    assignment_id: Optional[int] = None


class ExperimentActionInput(BaseModel):
    action: str  # pause | resume | conclude | promote_winner
    winner_variant_id: Optional[int] = None


class SampleSizeInput(BaseModel):
    baseline_cr_percent: float = 25.0
    mde_relative_percent: float = 15.0
    confidence_level_percent: float = 95.0
    statistical_power_percent: float = 80.0
    daily_traffic_volume: int = 100


class SimulateTrafficInput(BaseModel):
    batch_size: int = 50


# ── 1. Experiments List & Details ─────────────────────────────────────────────

@router.get("/")
def list_experiments(db: Session = Depends(get_db)):
    """Returns all experiments with live variant stats, Bayesian posteriors, and causal lift."""
    service = ExperimentationService(db)
    experiments = service.get_all_experiments()

    total_experiments = len(experiments)
    running_count = sum(1 for e in experiments if e["status"] == "RUNNING")
    total_revenue_tested = sum(e["total_revenue_inr"] for e in experiments)
    total_profit_tested = sum(e["total_profit_inr"] for e in experiments)

    return {
        "count": total_experiments,
        "running_count": running_count,
        "total_revenue_tested_inr": round(total_revenue_tested, 2),
        "total_profit_tested_inr": round(total_profit_tested, 2),
        "experiments": experiments,
    }


@router.get("/metrics/summary")
def get_experimentation_summary(db: Session = Depends(get_db)):
    """Executive KPI summary across all active experiments."""
    service = ExperimentationService(db)
    experiments = service.get_all_experiments()

    active_variants = sum(len(e["variants"]) for e in experiments)
    total_conversions = sum(e["total_conversions"] for e in experiments)
    total_impressions = sum(e["total_impressions"] for e in experiments)

    # Cumulative causal profit lift across experiments that have a holdout
    cumulative_incremental_profit = 0.0
    for e in experiments:
        hl = e.get("causal_holdout_lift")
        if hl and hl.get("total_incremental_profit_inr"):
            cumulative_incremental_profit += hl["total_incremental_profit_inr"]

    return {
        "active_experiments": sum(1 for e in experiments if e["status"] == "RUNNING"),
        "total_experiments": len(experiments),
        "total_variants": active_variants,
        "total_impressions": total_impressions,
        "total_conversions": total_conversions,
        "blended_conversion_rate": round((total_conversions / max(1, total_impressions)) * 100.0, 2),
        "cumulative_incremental_profit_inr": round(cumulative_incremental_profit, 2),
    }


@router.get("/{id}")
def get_experiment(id: int, db: Session = Depends(get_db)):
    """In-depth statistical diagnostics, Z-test results, and posteriors for a single experiment."""
    service = ExperimentationService(db)
    try:
        return service.get_experiment_detail(id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/")
def create_experiment(input_data: CreateExperimentInput, db: Session = Depends(get_db)):
    """Creates a new A/B or Multi-Armed Bandit experiment."""
    existing = db.query(Experiment).filter(Experiment.key == input_data.key).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Experiment with key '{input_data.key}' already exists.")

    exp = Experiment(
        key=input_data.key,
        name=input_data.name,
        description=input_data.description,
        experiment_type=input_data.experiment_type,
        status="RUNNING",
        target_metric=input_data.target_metric,
        allocation_strategy=input_data.allocation_strategy,
        holdout_percent=input_data.holdout_percent,
        confidence_level=input_data.confidence_level,
    )
    db.add(exp)
    db.commit()

    # Create variants
    for v_in in input_data.variants:
        v = ExperimentVariant(
            experiment_id=exp.id,
            key=v_in.key,
            name=v_in.name,
            description=v_in.description,
            is_control=v_in.is_control,
            is_holdout=v_in.is_holdout,
            config_json=json.dumps(v_in.config),
            allocation_weight=v_in.allocation_weight,
        )
        db.add(v)
    db.commit()

    service = ExperimentationService(db)
    return service.get_experiment_detail(exp.id)


# ── 2. Assignment & Attribution ───────────────────────────────────────────────

@router.post("/{id}/assign")
def assign_user_to_experiment(id: int, body: AssignInput, db: Session = Depends(get_db)):
    """Assigns user/session to a variant using Thompson Sampling or deterministic hash bucketing."""
    service = ExperimentationService(db)
    try:
        return service.assign_variant(
            experiment_id=id,
            customer_id=body.customer_id,
            session_key=body.session_key,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{id}/track")
def track_experiment_conversion(id: int, body: TrackConversionInput, db: Session = Depends(get_db)):
    """Tracks conversion and attributes revenue/profit to a variant."""
    service = ExperimentationService(db)
    try:
        return service.track_conversion(
            experiment_id=id,
            variant_id=body.variant_id,
            revenue=body.revenue,
            profit=body.profit,
            assignment_id=body.assignment_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ── 3. Lifecycle Action & Traffic Simulation ──────────────────────────────────

@router.post("/{id}/action")
def update_experiment_state(id: int, body: ExperimentActionInput, db: Session = Depends(get_db)):
    """Executes state change: pause, resume, conclude, or promote_winner."""
    service = ExperimentationService(db)
    try:
        return service.execute_action(
            experiment_id=id,
            action=body.action,
            winner_variant_id=body.winner_variant_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{id}/simulate")
def simulate_traffic(id: int, body: SimulateTrafficInput, db: Session = Depends(get_db)):
    """Simulates a batch of user traffic for immediate live demonstration."""
    service = ExperimentationService(db)
    try:
        return service.simulate_traffic_batch(experiment_id=id, batch_size=body.batch_size)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ── 4. Statistical Calculators ────────────────────────────────────────────────

@router.post("/calculator/sample-size")
def calculate_experiment_sample_size(params: SampleSizeInput):
    """Calculates required sample size per arm and test duration."""
    return calculate_sample_size(
        baseline_cr_percent=params.baseline_cr_percent,
        mde_relative_percent=params.mde_relative_percent,
        confidence_level_percent=params.confidence_level_percent,
        statistical_power_percent=params.statistical_power_percent,
        daily_traffic_volume=params.daily_traffic_volume,
    )
