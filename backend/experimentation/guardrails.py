"""
Experimentation Guardrails & Automated Circuit Breakers — Phase 5.
Protects merchant margins and policy constraints:
  - Margin Loss Circuit Breaker (halts variants suffering > 15% profit erosion)
  - Policy Ceiling Checks (blocks variants with discounts exceeding merchant limits)
  - Consent & Opt-Out Enforcement (isolates opted-out customers into holdout/exempt)
"""

from typing import Dict, Any, Optional
from pydantic import BaseModel
from sqlalchemy.orm import Session
from backend.db.models import MerchantPolicy, Customer, ExperimentVariant


class CircuitBreakerStatus(BaseModel):
    variant_id: int
    variant_key: str
    tripped: bool
    status: str  # HEALTHY | WARNING | TRIPPED_PAUSED
    margin_erosion_percent: float
    message: str


class ExperimentGuardrails:
    """Evaluates safety constraints, consent isolation, and margin circuit breakers."""

    def __init__(self, db: Session):
        self.db = db

    def check_variant_circuit_breaker(
        self,
        control_variant: ExperimentVariant,
        treatment_variant: ExperimentVariant,
        max_allowed_erosion_percent: float = 15.0,
        min_impressions_to_trip: int = 15,
    ) -> CircuitBreakerStatus:
        """
        Calculates profit deterioration. Trips circuit breaker if variant loses
        more than max_allowed_erosion_percent of profit per session vs control.
        """
        t_imp = treatment_variant.impressions or 0
        c_imp = control_variant.impressions or 0

        if t_imp < min_impressions_to_trip or c_imp < min_impressions_to_trip:
            return CircuitBreakerStatus(
                variant_id=treatment_variant.id,
                variant_key=treatment_variant.key,
                tripped=False,
                status="HEALTHY",
                margin_erosion_percent=0.0,
                message="Gathering sample size (below threshold for circuit breaker).",
            )

        c_pps = (control_variant.total_profit or 0.0) / float(c_imp)
        t_pps = (treatment_variant.total_profit or 0.0) / float(t_imp)

        if c_pps <= 0:
            erosion = 0.0
        else:
            erosion = ((c_pps - t_pps) / c_pps) * 100.0

        if erosion >= max_allowed_erosion_percent:
            return CircuitBreakerStatus(
                variant_id=treatment_variant.id,
                variant_key=treatment_variant.key,
                tripped=True,
                status="TRIPPED_PAUSED",
                margin_erosion_percent=round(erosion, 1),
                message=(
                    f"Circuit breaker tripped! Gross profit per session is {round(erosion, 1)}% "
                    f"below control (₹{round(t_pps, 2)} vs ₹{round(c_pps, 2)}). "
                    f"Traffic automatically paused to prevent margin erosion."
                ),
            )
        elif erosion >= max_allowed_erosion_percent * 0.6:
            return CircuitBreakerStatus(
                variant_id=treatment_variant.id,
                variant_key=treatment_variant.key,
                tripped=False,
                status="WARNING",
                margin_erosion_percent=round(erosion, 1),
                message=f"Caution: Approaching circuit breaker limit ({round(erosion, 1)}% profit erosion).",
            )

        return CircuitBreakerStatus(
            variant_id=treatment_variant.id,
            variant_key=treatment_variant.key,
            tripped=False,
            status="HEALTHY",
            margin_erosion_percent=round(erosion, 1),
            message="Variant performing within healthy margin boundaries.",
        )

    def validate_variant_policy(self, config: Dict[str, Any]) -> bool:
        """Ensures variant config does not violate MerchantPolicy max discount."""
        policy = self.db.query(MerchantPolicy).first()
        max_allowed = policy.max_discount_percent if policy else 20.0
        disc = config.get("discount_percent") or config.get("discount", 0.0)
        return float(disc) <= max_allowed

    def check_customer_opt_out(self, customer_id: Optional[int]) -> bool:
        """Returns True if customer has opted out of marketing experiments."""
        if not customer_id:
            return False
        c = self.db.query(Customer).filter(Customer.id == customer_id).first()
        return bool(c and c.opted_out)
