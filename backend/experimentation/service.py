"""
Experimentation Service & Lifecycle Coordinator — Phase 5.
Coordinates experiment assignment, Bayesian parameter updates, statistical significance,
traffic simulation, and winner promotion.
"""

import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from backend.db.models import (
    Experiment,
    ExperimentVariant,
    ExperimentAssignment,
    Customer,
    MerchantPolicy,
    AuditLog,
)
from backend.experimentation.statistics import (
    calculate_two_prop_z_test,
    calculate_causal_holdout_lift,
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


class ExperimentationService:
    """Manages experiment persistence, arm selection, attribution, and statistical evaluation."""

    def __init__(self, db: Session):
        self.db = db
        self.guardrails = ExperimentGuardrails(db)

    def seed_initial_experiments_if_empty(self):
        """Seeds 3 realistic commerce experiments if none exist."""
        if self.db.query(Experiment).first():
            return

        now = datetime.utcnow()

        # ── Experiment 1: exp_recovery_strategy (Recovery NBA Test) ─────────
        exp1 = Experiment(
            key="exp_recovery_strategy",
            name="Cart Recovery: Next Best Action Strategy Test",
            description=(
                "Compares standard 10% discounting against high-margin accessory bundling "
                "and free priority express shipping vs an untreated 10% holdout group."
            ),
            experiment_type="MULTI_ARMED_BANDIT",
            status="RUNNING",
            target_metric="INCREMENTAL_PROFIT",
            allocation_strategy="THOMPSON_SAMPLING",
            holdout_percent=10.0,
            confidence_level=0.95,
            created_at=now,
        )
        self.db.add(exp1)
        self.db.commit()

        # Variants for Exp 1
        # Realistic initial observations populated
        v1_ctrl = ExperimentVariant(
            experiment_id=exp1.id,
            key="control",
            name="Control: Standard 10% Discount",
            description="Flat 10% recovery promo code sent via recovery email/SMS.",
            is_control=True,
            is_holdout=False,
            config_json=json.dumps({"action": "DISCOUNT_INCENTIVE", "discount_percent": 10.0}),
            allocation_weight=1.0,
            impressions=120,
            conversions=34,        # 28.3% CR
            total_revenue=204000.0,
            total_profit=61200.0,  # ~30% net margin after discount
            beta_alpha=35.0,
            beta_beta=87.0,
        )
        v1_a = ExperimentVariant(
            experiment_id=exp1.id,
            key="variant_a_bundle",
            name="Variant A: High-Margin Bundle Cross-Sell",
            description="Offers complementary high-margin accessory at 15% discount.",
            is_control=False,
            is_holdout=False,
            config_json=json.dumps({"action": "BUNDLE_CROSS_SELL", "discount_percent": 15.0}),
            allocation_weight=1.2,
            impressions=135,
            conversions=51,        # 37.8% CR
            total_revenue=342000.0,
            total_profit=136800.0, # ~40% margin pool
            beta_alpha=52.0,
            beta_beta=85.0,
        )
        v1_b = ExperimentVariant(
            experiment_id=exp1.id,
            key="variant_b_shipping",
            name="Variant B: Free Priority Express Shipping",
            description="Absorbs ₹150 express next-day delivery fee without lowering product price.",
            is_control=False,
            is_holdout=False,
            config_json=json.dumps({"action": "FREE_EXPEDITED_SHIPPING", "shipping_cost": 150.0}),
            allocation_weight=1.0,
            impressions=115,
            conversions=38,        # 33.0% CR
            total_revenue=266000.0,
            total_profit=95760.0,  # ~36% margin
            beta_alpha=39.0,
            beta_beta=78.0,
        )
        v1_holdout = ExperimentVariant(
            experiment_id=exp1.id,
            key="holdout",
            name="Holdout Group (No Intervention)",
            description="Pure baseline control receiving DO_NOTHING. Measures true causal lift.",
            is_control=False,
            is_holdout=True,
            config_json=json.dumps({"action": "DO_NOTHING"}),
            allocation_weight=0.3,
            impressions=40,
            conversions=8,         # 20.0% organic baseline CR
            total_revenue=48000.0,
            total_profit=19200.0,
            beta_alpha=9.0,
            beta_beta=33.0,
        )
        self.db.add_all([v1_ctrl, v1_a, v1_b, v1_holdout])

        # ── Experiment 2: exp_concession_pace (A2A Concession Curve) ───────
        exp2 = Experiment(
            key="exp_concession_pace",
            name="A2A Negotiation: Concession Curve Pacing",
            description="Tests aggressive stubborn concession (e=2.0) vs balanced polynomial curve (e=1.0) in autonomous buyer negotiations.",
            experiment_type="AB_TEST",
            status="RUNNING",
            target_metric="GROSS_MARGIN",
            allocation_strategy="FIXED_SPLIT",
            holdout_percent=0.0,
            confidence_level=0.95,
            created_at=now,
        )
        self.db.add(exp2)
        self.db.commit()

        v2_ctrl = ExperimentVariant(
            experiment_id=exp2.id,
            key="control",
            name="Balanced Curve (e=1.0)",
            description="Standard linear concession pacing over negotiation rounds.",
            is_control=True,
            is_holdout=False,
            config_json=json.dumps({"concession_curve": 1.0}),
            allocation_weight=1.0,
            impressions=85,
            conversions=62,        # 72.9% deal closure rate
            total_revenue=418000.0,
            total_profit=146300.0,
            beta_alpha=63.0,
            beta_beta=24.0,
        )
        v2_a = ExperimentVariant(
            experiment_id=exp2.id,
            key="variant_aggressive",
            name="Stubborn High-Margin Curve (e=2.0)",
            description="Slow concession yielding lower discounts, defending merchant gross margin.",
            is_control=False,
            is_holdout=False,
            config_json=json.dumps({"concession_curve": 2.0}),
            allocation_weight=1.0,
            impressions=88,
            conversions=58,        # 65.9% deal closure rate
            total_revenue=435000.0,
            total_profit=165300.0, # Higher profit despite slightly lower closure
            beta_alpha=59.0,
            beta_beta=31.0,
        )
        self.db.add_all([v2_ctrl, v2_a])

        # ── Experiment 3: exp_vip_retention (VIP Loyalty Playbook) ─────────
        exp3 = Experiment(
            key="exp_vip_retention",
            name="VIP Customer Retention: Loyalty Concierge vs Promo",
            description="Compares complimentary 6-month extended warranty vs 15% discount for at-risk VIPs.",
            experiment_type="AB_TEST",
            status="RUNNING",
            target_metric="CONVERSION_RATE",
            allocation_strategy="FIXED_SPLIT",
            holdout_percent=0.0,
            confidence_level=0.95,
            created_at=now,
        )
        self.db.add(exp3)
        self.db.commit()

        v3_ctrl = ExperimentVariant(
            experiment_id=exp3.id,
            key="control",
            name="Promo: 15% Retention Discount",
            description="15% discount incentive on cart recovery for VIP customers.",
            is_control=True,
            is_holdout=False,
            config_json=json.dumps({"action": "DISCOUNT_INCENTIVE", "discount_percent": 15.0}),
            allocation_weight=1.0,
            impressions=50,
            conversions=24,        # 48.0%
            total_revenue=360000.0,
            total_profit=108000.0,
            beta_alpha=25.0,
            beta_beta=27.0,
        )
        v3_a = ExperimentVariant(
            experiment_id=exp3.id,
            key="variant_perk",
            name="Loyalty Concierge & Extended Warranty",
            description="VIP dedicated concierge and free 6-month warranty without price discount.",
            is_control=False,
            is_holdout=False,
            config_json=json.dumps({"action": "LOYALTY_PERK", "perk_cost": 80.0}),
            allocation_weight=1.0,
            impressions=52,
            conversions=28,        # 53.8%
            total_revenue=448000.0,
            total_profit=175200.0, # Zero margin degradation!
            beta_alpha=29.0,
            beta_beta=25.0,
        )
        self.db.add_all([v3_ctrl, v3_a])
        self.db.commit()

    def get_all_experiments(self) -> List[Dict[str, Any]]:
        self.seed_initial_experiments_if_empty()
        experiments = self.db.query(Experiment).order_by(Experiment.id).all()
        results = []

        for exp in experiments:
            results.append(self.get_experiment_detail(exp.id))
        return results

    def get_experiment_detail(self, experiment_id: int) -> Dict[str, Any]:
        exp = self.db.query(Experiment).filter(Experiment.id == experiment_id).first()
        if not exp:
            raise ValueError(f"Experiment {experiment_id} not found")

        variants = self.db.query(ExperimentVariant).filter(ExperimentVariant.experiment_id == exp.id).all()

        # Find control and holdout
        control_v = next((v for v in variants if v.is_control), variants[0] if variants else None)
        holdout_v = next((v for v in variants if v.is_holdout), None)

        total_impressions = sum(v.impressions or 0 for v in variants)
        total_conversions = sum(v.conversions or 0 for v in variants)
        total_revenue = sum(v.total_revenue or 0.0 for v in variants)
        total_profit = sum(v.total_profit or 0.0 for v in variants)

        # Build Bandit arms
        arms: List[BanditArm] = []
        for v in variants:
            arms.append(BanditArm(
                variant_id=v.id,
                key=v.key,
                name=v.name,
                is_control=bool(v.is_control),
                is_holdout=bool(v.is_holdout),
                impressions=v.impressions or 0,
                conversions=v.conversions or 0,
                total_revenue=v.total_revenue or 0.0,
                total_profit=v.total_profit or 0.0,
                beta_alpha=v.beta_alpha or 1.0,
                beta_beta=v.beta_beta or 1.0,
                allocation_weight=v.allocation_weight or 1.0,
            ))

        # Calculate Bayesian posteriors
        posteriors = BanditEngine.compute_posteriors(arms)
        posterior_map = {p.variant_id: p for p in posteriors}

        # Calculate statistical significance and circuit breakers vs control
        variant_details = []
        for v in variants:
            cr = (v.conversions / max(1, v.impressions)) * 100.0 if v.impressions else 0.0
            rps = (v.total_revenue / max(1, v.impressions)) if v.impressions else 0.0
            pps = (v.total_profit / max(1, v.impressions)) if v.impressions else 0.0

            stats = None
            cb = None
            if control_v and not v.is_control and not v.is_holdout:
                stats = calculate_two_prop_z_test(
                    control_n=control_v.impressions or 0,
                    control_x=control_v.conversions or 0,
                    treatment_n=v.impressions or 0,
                    treatment_x=v.conversions or 0,
                ).dict()

                cb = self.guardrails.check_variant_circuit_breaker(
                    control_variant=control_v,
                    treatment_variant=v,
                ).dict()

            p_info = posterior_map.get(v.id)

            variant_details.append({
                "id": v.id,
                "key": v.key,
                "name": v.name,
                "description": v.description,
                "is_control": v.is_control,
                "is_holdout": v.is_holdout,
                "config": json.loads(v.config_json or "{}"),
                "allocation_weight": v.allocation_weight,
                "impressions": v.impressions or 0,
                "conversions": v.conversions or 0,
                "conversion_rate_percent": round(cr, 2),
                "total_revenue_inr": round(v.total_revenue or 0.0, 2),
                "total_profit_inr": round(v.total_profit or 0.0, 2),
                "revenue_per_session_inr": round(rps, 2),
                "profit_per_session_inr": round(pps, 2),
                "beta_alpha": v.beta_alpha,
                "beta_beta": v.beta_beta,
                "statistical_test": stats,
                "circuit_breaker": cb,
                "bayesian_probability_best": p_info.probability_best_percent if p_info else 0.0,
                "recommended_traffic_share": p_info.recommended_traffic_share_percent if p_info else 0.0,
            })

        # Causal holdout lift calculation
        holdout_lift = None
        if holdout_v:
            # Aggregate all treatments (excluding holdout)
            treat_n = sum(v.impressions or 0 for v in variants if not v.is_holdout)
            treat_x = sum(v.conversions or 0 for v in variants if not v.is_holdout)
            treat_rev = sum(v.total_revenue or 0.0 for v in variants if not v.is_holdout)
            treat_prof = sum(v.total_profit or 0.0 for v in variants if not v.is_holdout)

            holdout_lift = calculate_causal_holdout_lift(
                treatment_n=treat_n,
                treatment_conv=treat_x,
                treatment_revenue=treat_rev,
                treatment_profit=treat_prof,
                holdout_n=holdout_v.impressions or 0,
                holdout_conv=holdout_v.conversions or 0,
                holdout_revenue=holdout_v.total_revenue or 0.0,
                holdout_profit=holdout_v.total_profit or 0.0,
            ).dict()

        return {
            "id": exp.id,
            "key": exp.key,
            "name": exp.name,
            "description": exp.description,
            "experiment_type": exp.experiment_type,
            "status": exp.status,
            "target_metric": exp.target_metric,
            "allocation_strategy": exp.allocation_strategy,
            "holdout_percent": exp.holdout_percent,
            "confidence_level": exp.confidence_level,
            "winner_variant_id": exp.winner_variant_id,
            "created_at": exp.created_at.isoformat() if exp.created_at else None,
            "concluded_at": exp.concluded_at.isoformat() if exp.concluded_at else None,
            "total_impressions": total_impressions,
            "total_conversions": total_conversions,
            "total_revenue_inr": round(total_revenue, 2),
            "total_profit_inr": round(total_profit, 2),
            "blended_conversion_rate_percent": round((total_conversions / max(1, total_impressions)) * 100.0, 2),
            "variants": variant_details,
            "causal_holdout_lift": holdout_lift,
        }

    def assign_variant(
        self,
        experiment_id: int,
        customer_id: Optional[int] = None,
        session_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Assigns a customer or session to an experiment variant using
        Thompson Sampling or Deterministic Hash Bucketing.
        """
        exp = self.db.query(Experiment).filter(Experiment.id == experiment_id).first()
        if not exp or exp.status != "RUNNING":
            raise ValueError("Experiment is not active.")

        # Check opt-out
        if self.guardrails.check_customer_opt_out(customer_id):
            # Force holdout or control
            holdout_v = self.db.query(ExperimentVariant).filter(
                ExperimentVariant.experiment_id == exp.id,
                ExperimentVariant.is_holdout == True
            ).first()
            selected = holdout_v or self.db.query(ExperimentVariant).filter(
                ExperimentVariant.experiment_id == exp.id,
                ExperimentVariant.is_control == True
            ).first()
            return {
                "assignment_id": None,
                "variant_id": selected.id if selected else None,
                "variant_key": selected.key if selected else "holdout",
                "config": json.loads(selected.config_json if selected else "{}"),
                "reason": "Customer opted out; assigned to holdout/exempt.",
            }

        variants = self.db.query(ExperimentVariant).filter(ExperimentVariant.experiment_id == exp.id).all()
        arms = [
            BanditArm(
                variant_id=v.id,
                key=v.key,
                name=v.name,
                is_control=bool(v.is_control),
                is_holdout=bool(v.is_holdout),
                impressions=v.impressions or 0,
                conversions=v.conversions or 0,
                total_revenue=v.total_revenue or 0.0,
                total_profit=v.total_profit or 0.0,
                beta_alpha=v.beta_alpha or 1.0,
                beta_beta=v.beta_beta or 1.0,
                allocation_weight=v.allocation_weight or 1.0,
            )
            for v in variants
        ]

        if exp.allocation_strategy == "THOMPSON_SAMPLING":
            chosen_arm = BanditEngine.sample_thompson(arms, profit_weighted=True)
        else:
            ident = str(customer_id) if customer_id else (session_key or "anon_guest")
            chosen_arm = BanditEngine.hash_assign(ident, exp.key, arms)

        # Update impressions in DB
        chosen_variant = self.db.query(ExperimentVariant).filter(ExperimentVariant.id == chosen_arm.variant_id).first()
        chosen_variant.impressions = (chosen_variant.impressions or 0) + 1
        # Update beta prior
        chosen_variant.beta_beta = (chosen_variant.beta_beta or 1.0) + 0.8  # slight exploration decay

        # Record assignment
        assignment = ExperimentAssignment(
            experiment_id=exp.id,
            variant_id=chosen_variant.id,
            customer_id=customer_id,
            session_key=session_key,
            assigned_at=datetime.utcnow(),
        )
        self.db.add(assignment)
        self.db.commit()

        return {
            "assignment_id": assignment.id,
            "experiment_key": exp.key,
            "variant_id": chosen_variant.id,
            "variant_key": chosen_variant.key,
            "variant_name": chosen_variant.name,
            "config": json.loads(chosen_variant.config_json or "{}"),
        }

    def track_conversion(
        self,
        experiment_id: int,
        variant_id: int,
        revenue: float,
        profit: float,
        assignment_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Tracks conversion and revenue/profit attribution to a variant."""
        variant = self.db.query(ExperimentVariant).filter(ExperimentVariant.id == variant_id).first()
        if not variant:
            raise ValueError(f"Variant {variant_id} not found")

        variant.conversions = (variant.conversions or 0) + 1
        variant.total_revenue = (variant.total_revenue or 0.0) + revenue
        variant.total_profit = (variant.total_profit or 0.0) + profit
        variant.beta_alpha = (variant.beta_alpha or 1.0) + 1.0

        if assignment_id:
            assign = self.db.query(ExperimentAssignment).filter(ExperimentAssignment.id == assignment_id).first()
            if assign:
                assign.converted = True
                assign.revenue = revenue
                assign.profit = profit

        # Audit log
        self.db.add(AuditLog(
            event_type="EXPERIMENT_CONVERSION_ATTRIBUTED",
            payload_json=json.dumps({
                "experiment_id": experiment_id,
                "variant_id": variant_id,
                "revenue": revenue,
                "profit": profit,
            })
        ))
        self.db.commit()

        return {
            "status": "tracked",
            "variant_key": variant.key,
            "total_conversions": variant.conversions,
            "total_profit": variant.total_profit,
        }

    def execute_action(self, experiment_id: int, action: str, winner_variant_id: Optional[int] = None) -> Dict[str, Any]:
        """State transitions: pause, resume, conclude, promote_winner."""
        exp = self.db.query(Experiment).filter(Experiment.id == experiment_id).first()
        if not exp:
            raise ValueError(f"Experiment {experiment_id} not found")

        if action == "pause":
            exp.status = "PAUSED"
        elif action == "resume":
            exp.status = "RUNNING"
        elif action == "conclude":
            exp.status = "CONCLUDED"
            exp.concluded_at = datetime.utcnow()
        elif action == "promote_winner":
            exp.status = "PROMOTED"
            exp.concluded_at = datetime.utcnow()
            if winner_variant_id:
                exp.winner_variant_id = winner_variant_id
            else:
                # Find variant with highest profit
                variants = self.db.query(ExperimentVariant).filter(ExperimentVariant.experiment_id == exp.id).all()
                best = max(variants, key=lambda v: (v.total_profit or 0.0))
                exp.winner_variant_id = best.id

            self.db.add(AuditLog(
                event_type="EXPERIMENT_WINNER_PROMOTED",
                payload_json=json.dumps({
                    "experiment_id": exp.id,
                    "experiment_key": exp.key,
                    "winner_variant_id": exp.winner_variant_id,
                })
            ))

        self.db.commit()
        return {"status": "ok", "action": action, "experiment_status": exp.status, "winner_variant_id": exp.winner_variant_id}

    def simulate_traffic_batch(self, experiment_id: int, batch_size: int = 50) -> Dict[str, Any]:
        """Simulates realistic traffic batch for live demo observation."""
        exp = self.db.query(Experiment).filter(Experiment.id == experiment_id).first()
        if not exp:
            raise ValueError(f"Experiment {experiment_id} not found")

        variants = self.db.query(ExperimentVariant).filter(ExperimentVariant.experiment_id == exp.id).all()
        if not variants:
            return {"simulated": 0}

        arms = [
            BanditArm(
                variant_id=v.id,
                key=v.key,
                name=v.name,
                is_control=bool(v.is_control),
                is_holdout=bool(v.is_holdout),
                impressions=v.impressions or 0,
                conversions=v.conversions or 0,
                total_revenue=v.total_revenue or 0.0,
                total_profit=v.total_profit or 0.0,
                beta_alpha=v.beta_alpha or 1.0,
                beta_beta=v.beta_beta or 1.0,
                allocation_weight=v.allocation_weight or 1.0,
            )
            for v in variants
        ]

        import random
        simulated_conversions = 0
        simulated_revenue = 0.0

        for _ in range(batch_size):
            if exp.allocation_strategy == "THOMPSON_SAMPLING":
                chosen = BanditEngine.sample_thompson(arms, profit_weighted=True)
            else:
                chosen = random.choice(arms)

            target_v = next(v for v in variants if v.id == chosen.variant_id)
            target_v.impressions = (target_v.impressions or 0) + 1

            # Simulated conversion probability based on variant
            if target_v.is_holdout:
                p_conv = 0.20
            elif target_v.is_control:
                p_conv = 0.28
            elif "bundle" in target_v.key or "perk" in target_v.key:
                p_conv = 0.38
            else:
                p_conv = 0.32

            if random.random() < p_conv:
                target_v.conversions = (target_v.conversions or 0) + 1
                target_v.beta_alpha = (target_v.beta_alpha or 1.0) + 1.0
                order_rev = random.choice([3999.0, 4698.0, 6298.0, 17999.0])
                order_prof = order_rev * (0.42 if "bundle" in target_v.key else 0.35)
                target_v.total_revenue = (target_v.total_revenue or 0.0) + order_rev
                target_v.total_profit = (target_v.total_profit or 0.0) + order_prof
                simulated_conversions += 1
                simulated_revenue += order_rev
            else:
                target_v.beta_beta = (target_v.beta_beta or 1.0) + 1.0

        self.db.commit()
        return {
            "batch_size": batch_size,
            "simulated_conversions": simulated_conversions,
            "simulated_revenue_inr": round(simulated_revenue, 2),
            "updated_experiment": self.get_experiment_detail(exp.id),
        }
