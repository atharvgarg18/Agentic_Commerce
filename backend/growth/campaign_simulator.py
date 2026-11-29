"""
Campaign Profit & Policy Simulator — Phase 4 Growth Intelligence.
Allows merchants to test commercial scenarios (cohort targeting, incentive types, budget)
and project expected conversion uplift, gross margin preservation, net incremental profit, and ROI.
"""

from typing import Dict, Any, Optional
from pydantic import BaseModel
from sqlalchemy.orm import Session
from backend.growth.cohort_engine import CohortEngine, CustomerCohortProfile


class CampaignSimulationInput(BaseModel):
    target_cohort: str = "ALL"  # ALL | CHAMPIONS | LOYALISTS | AT_RISK_HIGH_VALUE | PRICE_SENSITIVE | DORMANT
    incentive_type: str = "DISCOUNT_PERCENT"  # DISCOUNT_PERCENT | FREE_SHIPPING | BUNDLE_CROSS_SELL | LOYALTY_PERK
    incentive_value: float = 10.0  # 10% discount, or ₹150 shipping, etc.
    campaign_budget_inr: float = 50000.0
    projected_audience_scale: int = 100  # simulated audience reach


class CampaignSimulationResult(BaseModel):
    target_cohort: str
    incentive_type: str
    incentive_value: float
    campaign_budget_inr: float
    audience_reach: int
    baseline_conversion_rate_percent: float
    projected_conversion_rate_percent: float
    conversion_uplift_percent: float
    projected_orders: int
    projected_gross_revenue_inr: float
    projected_incentive_cost_inr: float
    budget_utilized_percent: float
    gross_margin_earned_inr: float
    incremental_profit_inr: float
    campaign_roi_percent: float
    breakeven_orders_required: int
    verdict: str  # HIGH_ROI_GREENLIGHT | MARGIN_CAUTION | BUDGET_EXCEEDED | NEGATIVE_ROI_ABORT
    strategic_summary: str


class CampaignSimulator:
    """Simulates expected revenue and profit for commercial merchant campaigns."""

    def __init__(self, db: Session):
        self.db = db
        self.cohort_engine = CohortEngine(db)

    def simulate(self, params: CampaignSimulationInput) -> CampaignSimulationResult:
        profiles = self.cohort_engine.evaluate_all_customers()

        # Filter cohort
        if params.target_cohort != "ALL":
            matching = [p for p in profiles if p.cohort == params.target_cohort and not p.opted_out]
        else:
            matching = [p for p in profiles if not p.opted_out]

        if not matching:
            matching = profiles[:3]  # fallback sample

        # Average metrics from matching cohort
        avg_aov = sum(p.aov_inr for p in matching) / max(1, len(matching))
        avg_elasticity = sum(p.price_elasticity for p in matching) / max(1, len(matching))
        avg_churn = sum(p.churn_probability for p in matching) / max(1, len(matching))

        # Baseline conversion rate (e.g. 15% - 35%)
        baseline_rate = max(10.0, min(45.0, (1.0 - avg_churn) * 35.0))

        # Gross margin assumption for the merchant
        gross_margin_pct = 38.0  # blended 38%

        audience = max(10, params.projected_audience_scale)

        # Compute incentive cost per order and conversion uplift
        if params.incentive_type == "DISCOUNT_PERCENT":
            disc_pct = min(25.0, max(0.0, params.incentive_value))
            cost_per_order = avg_aov * (disc_pct / 100.0)
            # Uplift proportional to elasticity
            uplift_pct = avg_elasticity * disc_pct * 1.2
        elif params.incentive_type == "FREE_SHIPPING":
            cost_per_order = min(250.0, max(50.0, params.incentive_value or 150.0))
            uplift_pct = min(18.0, (cost_per_order / avg_aov) * 100.0 * 2.5 + 8.0)
        elif params.incentive_type == "BUNDLE_CROSS_SELL":
            # 15% discount on an added accessory (~₹1,500)
            acc_val = 1500.0
            avg_aov += acc_val * 0.85
            cost_per_order = acc_val * 0.15
            uplift_pct = min(22.0, 12.0 * avg_elasticity)
        else:  # LOYALTY_PERK
            cost_per_order = 80.0  # minimal operational cost
            uplift_pct = 10.0 if avg_elasticity < 1.0 else 4.0  # higher for VIPs

        projected_rate = min(90.0, baseline_rate + uplift_pct)
        actual_uplift = projected_rate - baseline_rate

        projected_orders = max(1, int(round(audience * (projected_rate / 100.0))))
        baseline_orders = max(1, int(round(audience * (baseline_rate / 100.0))))

        projected_rev = round(projected_orders * avg_aov, 2)
        projected_incentive = round(projected_orders * cost_per_order, 2)

        budget = max(1000.0, params.campaign_budget_inr)
        budget_used = round(min(100.0, (projected_incentive / budget) * 100.0), 1)

        gross_margin_dollars = round(projected_rev * (gross_margin_pct / 100.0) - projected_incentive, 2)
        baseline_margin_dollars = round((baseline_orders * avg_aov) * (gross_margin_pct / 100.0), 2)

        incremental_profit = round(gross_margin_dollars - baseline_margin_dollars, 2)
        roi_pct = round((incremental_profit / max(1.0, projected_incentive)) * 100.0, 1)

        margin_per_unit = avg_aov * (gross_margin_pct / 100.0)
        breakeven = max(1, int(round(projected_incentive / max(1.0, margin_per_unit))))

        # Verdict
        if projected_incentive > budget:
            verdict = "BUDGET_EXCEEDED"
            summary = f"Projected incentive costs (₹{int(projected_incentive):,}) exceed campaign budget (₹{int(budget):,}). Reduce discount or audience scale."
        elif incremental_profit <= 0:
            verdict = "NEGATIVE_ROI_ABORT"
            summary = f"Negative expected return (₹{int(incremental_profit):,}). The incentive costs more than the incremental revenue it stimulates. Abort or switch to DO_NOTHING / loyalty perks."
        elif roi_pct >= 80.0:
            verdict = "HIGH_ROI_GREENLIGHT"
            summary = f"Strong economic opportunity: Projected ROI of {roi_pct}% with ₹{int(incremental_profit):,} in net incremental profit. Recommended for immediate launch."
        else:
            verdict = "MARGIN_CAUTION"
            summary = f"Moderate return: Projected ROI of {roi_pct}%. Keep discounts tight to protect merchant gross margins."

        return CampaignSimulationResult(
            target_cohort=params.target_cohort,
            incentive_type=params.incentive_type,
            incentive_value=params.incentive_value,
            campaign_budget_inr=budget,
            audience_reach=audience,
            baseline_conversion_rate_percent=round(baseline_rate, 1),
            projected_conversion_rate_percent=round(projected_rate, 1),
            conversion_uplift_percent=round(actual_uplift, 1),
            projected_orders=projected_orders,
            projected_gross_revenue_inr=projected_rev,
            projected_incentive_cost_inr=projected_incentive,
            budget_utilized_percent=budget_used,
            gross_margin_earned_inr=gross_margin_dollars,
            incremental_profit_inr=incremental_profit,
            campaign_roi_percent=roi_pct,
            breakeven_orders_required=breakeven,
            verdict=verdict,
            strategic_summary=summary,
        )
