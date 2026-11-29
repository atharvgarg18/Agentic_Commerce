"""
Multi-Armed Bandit (MAB) Adaptive Allocation Engine — Phase 5.
Implements:
  - Thompson Sampling (Bayesian Beta-Bernoulli)
  - Profit-Weighted Thompson Sampling
  - Epsilon-Greedy Exploration/Exploitation
  - Deterministic SHA-256 Hash Bucketing for Consistent User Assignment
  - Posterior Distribution Sampling for P(Arm = Best)
"""

import hashlib
import random
from typing import List, Dict, Any, Optional
from pydantic import BaseModel


class BanditArm(BaseModel):
    variant_id: int
    key: str
    name: str
    is_control: bool
    is_holdout: bool
    impressions: int
    conversions: int
    total_revenue: float
    total_profit: float
    beta_alpha: float = 1.0
    beta_beta: float = 1.0
    allocation_weight: float = 1.0


class ArmPosterior(BaseModel):
    variant_id: int
    key: str
    name: str
    empirical_cr_percent: float
    expected_profit_per_session_inr: float
    probability_best_percent: float  # P(Arm = Optimal)
    recommended_traffic_share_percent: float


class BanditEngine:
    """Manages adaptive exploration/exploitation for experiment variants."""

    @staticmethod
    def sample_thompson(arms: List[BanditArm], profit_weighted: bool = False) -> BanditArm:
        """
        Samples each arm from Beta(alpha, beta) and selects arm with highest draw.
        If profit_weighted=True, weights sampled conversion probability by avg gross profit.
        """
        if not arms:
            raise ValueError("No arms provided for Thompson Sampling.")

        best_score = -float("inf")
        selected_arm = arms[0]

        for arm in arms:
            alpha = max(0.5, arm.beta_alpha)
            beta = max(0.5, arm.beta_beta)
            sample_theta = random.betavariate(alpha, beta)

            if profit_weighted:
                avg_profit = (arm.total_profit / max(1, arm.conversions)) if arm.conversions > 0 else 500.0
                score = sample_theta * avg_profit
            else:
                score = sample_theta

            if score > best_score:
                best_score = score
                selected_arm = arm

        return selected_arm

    @staticmethod
    def sample_epsilon_greedy(arms: List[BanditArm], epsilon: float = 0.15) -> BanditArm:
        """
        Epsilon-greedy selection: explore uniformly with prob epsilon,
        exploit highest empirical profit arm with prob 1 - epsilon.
        """
        if not arms:
            raise ValueError("No arms provided for Epsilon-Greedy.")

        if random.random() < epsilon:
            # Explore
            return random.choice(arms)

        # Exploit: best empirical profit per impression
        best_arm = max(
            arms,
            key=lambda a: (a.total_profit / max(1, a.impressions)) if a.impressions > 0 else 0.0
        )
        return best_arm

    @staticmethod
    def hash_assign(identifier: str, experiment_key: str, arms: List[BanditArm]) -> BanditArm:
        """
        Deterministic SHA-256 hash partitioning (0-9999) based on allocation weights.
        Guarantees the exact same assignment on every visit without stateful cookies.
        """
        if not arms:
            raise ValueError("No arms available for assignment.")

        token = f"{experiment_key}:{identifier}"
        hash_val = int(hashlib.sha256(token.encode("utf-8")).hexdigest(), 16) % 10000

        total_weight = sum(a.allocation_weight for a in arms)
        if total_weight <= 0:
            total_weight = float(len(arms))

        cumulative = 0.0
        for arm in arms:
            normalized_share = (arm.allocation_weight / total_weight) * 10000.0
            cumulative += normalized_share
            if hash_val < cumulative:
                return arm

        return arms[-1]

    @staticmethod
    def compute_posteriors(arms: List[BanditArm], n_simulations: int = 1500) -> List[ArmPosterior]:
        """
        Monte Carlo simulation to estimate P(Arm = Best) from Beta posteriors.
        """
        if not arms:
            return []

        wins = {arm.variant_id: 0 for arm in arms}

        for _ in range(n_simulations):
            best_id = None
            best_draw = -1.0
            for arm in arms:
                draw = random.betavariate(max(0.5, arm.beta_alpha), max(0.5, arm.beta_beta))
                if draw > best_draw:
                    best_draw = draw
                    best_id = arm.variant_id
            if best_id is not None:
                wins[best_id] += 1

        posteriors: List[ArmPosterior] = []
        for arm in arms:
            prob_best = (wins[arm.variant_id] / float(n_simulations)) * 100.0
            cr = (arm.conversions / max(1, arm.impressions)) * 100.0
            pps = arm.total_profit / max(1, arm.impressions)

            # Recommended traffic share based on Thompson sampling posterior
            # Keep minimum exploration floor (e.g. 5%)
            rec_share = max(5.0, prob_best)

            posteriors.append(ArmPosterior(
                variant_id=arm.variant_id,
                key=arm.key,
                name=arm.name,
                empirical_cr_percent=round(cr, 2),
                expected_profit_per_session_inr=round(pps, 2),
                probability_best_percent=round(prob_best, 1),
                recommended_traffic_share_percent=round(rec_share, 1),
            ))

        return posteriors
