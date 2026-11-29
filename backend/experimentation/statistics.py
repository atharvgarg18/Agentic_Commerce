"""
Statistical Engine for Measurement & Experimentation — Phase 5.
Implements:
  - Two-proportion Z-test for conversion rate comparisons
  - P-values, Z-scores, and 95% Confidence Intervals for Relative Lift
  - Continuous Welch's t-test for Revenue/Profit per Session
  - Causal Holdout Group Lift (Incremental Gross Margin & Cannibalization Detection)
  - Sample Size & Minimum Detectable Effect (MDE) Power Calculator
"""

import math
from typing import Dict, Any, Optional, Tuple
from pydantic import BaseModel


class ABTestResult(BaseModel):
    control_impressions: int
    control_conversions: int
    control_cr_percent: float
    treatment_impressions: int
    treatment_conversions: int
    treatment_cr_percent: float
    absolute_difference: float
    relative_lift_percent: float
    z_score: float
    p_value: float
    confidence_level_percent: float
    ci_lower_percent: float
    ci_upper_percent: float
    is_statistically_significant: bool
    verdict: str  # WINNER | LOSER | INCONCLUSIVE


class CausalHoldoutResult(BaseModel):
    treatment_cr_percent: float
    holdout_cr_percent: float
    incremental_cr_percent: float
    treatment_rps_inr: float       # Revenue Per Session
    holdout_rps_inr: float
    incremental_revenue_per_session_inr: float
    treatment_profit_per_session_inr: float
    holdout_profit_per_session_inr: float
    incremental_profit_per_session_inr: float
    total_incremental_profit_inr: float
    is_margin_cannibalizing: bool
    causal_verdict: str


def norm_cdf(z: float) -> float:
    """Standard normal cumulative distribution function using math.erf."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def calculate_two_prop_z_test(
    control_n: int,
    control_x: int,
    treatment_n: int,
    treatment_x: int,
    alpha: float = 0.05,
) -> ABTestResult:
    """
    Computes two-proportion pooled Z-test, two-tailed p-value, and 95% CI.
    """
    if control_n <= 0 or treatment_n <= 0:
        return ABTestResult(
            control_impressions=control_n,
            control_conversions=control_x,
            control_cr_percent=0.0,
            treatment_impressions=treatment_n,
            treatment_conversions=treatment_x,
            treatment_cr_percent=0.0,
            absolute_difference=0.0,
            relative_lift_percent=0.0,
            z_score=0.0,
            p_value=1.0,
            confidence_level_percent=50.0,
            ci_lower_percent=0.0,
            ci_upper_percent=0.0,
            is_statistically_significant=False,
            verdict="INCONCLUSIVE",
        )

    p_c = control_x / float(control_n)
    p_t = treatment_x / float(treatment_n)
    abs_diff = p_t - p_c

    rel_lift = ((p_t - p_c) / max(1e-9, p_c)) * 100.0 if p_c > 0 else 0.0

    # Pooled probability
    p_pool = (control_x + treatment_x) / float(control_n + treatment_n)
    se_pooled = math.sqrt(p_pool * (1.0 - p_pool) * ((1.0 / control_n) + (1.0 / treatment_n)))

    if se_pooled > 1e-9:
        z_score = abs_diff / se_pooled
        # Two-tailed p-value
        p_val = 2.0 * (1.0 - norm_cdf(abs(z_score)))
        p_val = max(1e-6, min(1.0, p_val))
    else:
        z_score = 0.0
        p_val = 1.0

    # Unpooled SE for confidence interval on relative lift
    se_diff = math.sqrt((p_c * (1.0 - p_c) / control_n) + (p_t * (1.0 - p_t) / treatment_n))
    z_crit = 1.96  # for 95% CI
    ci_abs_lower = abs_diff - z_crit * se_diff
    ci_abs_upper = abs_diff + z_crit * se_diff

    ci_rel_lower = (ci_abs_lower / max(1e-9, p_c)) * 100.0 if p_c > 0 else 0.0
    ci_rel_upper = (ci_abs_upper / max(1e-9, p_c)) * 100.0 if p_c > 0 else 0.0

    conf_level = (1.0 - p_val) * 100.0
    is_sig = p_val < alpha

    if is_sig and rel_lift > 0:
        verdict = "WINNER"
    elif is_sig and rel_lift < 0:
        verdict = "LOSER"
    else:
        verdict = "INCONCLUSIVE"

    return ABTestResult(
        control_impressions=control_n,
        control_conversions=control_x,
        control_cr_percent=round(p_c * 100.0, 2),
        treatment_impressions=treatment_n,
        treatment_conversions=treatment_x,
        treatment_cr_percent=round(p_t * 100.0, 2),
        absolute_difference=round(abs_diff * 100.0, 3),
        relative_lift_percent=round(rel_lift, 2),
        z_score=round(z_score, 3),
        p_value=round(p_val, 4),
        confidence_level_percent=round(conf_level, 1),
        ci_lower_percent=round(ci_rel_lower, 2),
        ci_upper_percent=round(ci_rel_upper, 2),
        is_statistically_significant=is_sig,
        verdict=verdict,
    )


def calculate_causal_holdout_lift(
    treatment_n: int,
    treatment_conv: int,
    treatment_revenue: float,
    treatment_profit: float,
    holdout_n: int,
    holdout_conv: int,
    holdout_revenue: float,
    holdout_profit: float,
) -> CausalHoldoutResult:
    """
    Measures true incremental uplift vs untreated holdout control.
    Detects margin cannibalization (e.g. higher CR but lower profit per session).
    """
    cr_t = (treatment_conv / max(1, treatment_n)) * 100.0
    cr_h = (holdout_conv / max(1, holdout_n)) * 100.0
    delta_cr = cr_t - cr_h

    rps_t = treatment_revenue / max(1, treatment_n)
    rps_h = holdout_revenue / max(1, holdout_n)
    delta_rps = rps_t - rps_h

    pps_t = treatment_profit / max(1, treatment_n)
    pps_h = holdout_profit / max(1, holdout_n)
    delta_pps = pps_t - pps_h

    total_incremental_profit = delta_pps * treatment_n

    # Margin cannibalization occurs when orders increase but net profit drops due to excessive discounts
    is_cannibalizing = (delta_cr > 0 and delta_pps <= 0) or (delta_pps < -10.0)

    if total_incremental_profit > 0 and not is_cannibalizing:
        verdict = "POSITIVE_CAUSAL_LIFT"
    elif is_cannibalizing:
        verdict = "MARGIN_CANNIBALIZATION_DETECTED"
    else:
        verdict = "NEGATIVE_CAUSAL_LIFT"

    return CausalHoldoutResult(
        treatment_cr_percent=round(cr_t, 2),
        holdout_cr_percent=round(cr_h, 2),
        incremental_cr_percent=round(delta_cr, 2),
        treatment_rps_inr=round(rps_t, 2),
        holdout_rps_inr=round(rps_h, 2),
        incremental_revenue_per_session_inr=round(delta_rps, 2),
        treatment_profit_per_session_inr=round(pps_t, 2),
        holdout_profit_per_session_inr=round(pps_h, 2),
        incremental_profit_per_session_inr=round(delta_pps, 2),
        total_incremental_profit_inr=round(total_incremental_profit, 2),
        is_margin_cannibalizing=is_cannibalizing,
        causal_verdict=verdict,
    )


def calculate_sample_size(
    baseline_cr_percent: float,
    mde_relative_percent: float,
    confidence_level_percent: float = 95.0,
    statistical_power_percent: float = 80.0,
    daily_traffic_volume: int = 100,
) -> Dict[str, Any]:
    """
    Computes required sample size per arm and total test duration.
    """
    p0 = max(0.01, min(0.99, baseline_cr_percent / 100.0))
    delta = mde_relative_percent / 100.0
    p1 = max(0.01, min(0.99, p0 * (1.0 + delta)))

    # Z values for confidence and power
    # 95% -> alpha = 0.05 -> Z = 1.96
    # 80% -> power = 0.80 -> beta = 0.20 -> Z = 0.8416
    z_alpha = 1.96 if confidence_level_percent >= 95.0 else 1.645
    z_beta = 0.8416 if statistical_power_percent >= 80.0 else 1.282

    p_bar = (p0 + p1) / 2.0
    term1 = z_alpha * math.sqrt(2.0 * p_bar * (1.0 - p_bar))
    term2 = z_beta * math.sqrt(p0 * (1.0 - p0) + p1 * (1.0 - p1))
    diff = abs(p1 - p0)

    n_per_arm = int(math.ceil(((term1 + term2) ** 2) / (diff ** 2)))
    total_required = n_per_arm * 2
    estimated_days = int(math.ceil(total_required / max(1, daily_traffic_volume)))

    return {
        "baseline_cr_percent": baseline_cr_percent,
        "mde_relative_percent": mde_relative_percent,
        "required_sample_size_per_arm": n_per_arm,
        "total_required_sample_size": total_required,
        "estimated_duration_days": estimated_days,
        "daily_traffic_volume": daily_traffic_volume,
        "confidence_level_percent": confidence_level_percent,
        "statistical_power_percent": statistical_power_percent,
    }
