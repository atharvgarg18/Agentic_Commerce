"""
Measurement & Experimentation package — Phase 5.
Provides Multi-Armed Bandit adaptive allocation, Bayesian Thompson Sampling,
Frequentist Z-tests & p-values, causal holdout lift measurement, and margin circuit breakers.
"""

from backend.experimentation.statistics import (
    calculate_two_prop_z_test,
    calculate_causal_holdout_lift,
    calculate_sample_size,
    ABTestResult,
    CausalHoldoutResult,
)
from backend.experimentation.bandit import (
    BanditEngine,
    BanditArm,
    ArmPosterior,
)
from backend.experimentation.guardrails import (
    ExperimentGuardrails,
    CircuitBreakerStatus,
)
from backend.experimentation.service import (
    ExperimentationService,
)

__all__ = [
    "calculate_two_prop_z_test",
    "calculate_causal_holdout_lift",
    "calculate_sample_size",
    "ABTestResult",
    "CausalHoldoutResult",
    "BanditEngine",
    "BanditArm",
    "ArmPosterior",
    "ExperimentGuardrails",
    "CircuitBreakerStatus",
    "ExperimentationService",
]
