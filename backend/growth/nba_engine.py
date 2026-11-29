"""
Profit-Aware Next Best Action (NBA) Engine — Phase 4 Growth Intelligence.
Implements mathematical Expected Incremental Profit optimization:
  E[ΔProfit(a)] = P(Convert | a) * [Revenue(a) * Margin% - Cost(a)] - P(Convert | baseline) * [Revenue_0 * Margin_0%]

Evaluates candidate actions:
  - DISCOUNT_INCENTIVE
  - BUNDLE_CROSS_SELL
  - FREE_EXPEDITED_SHIPPING
  - LOYALTY_PERK
  - DO_NOTHING (preserves 100% margin when incentive ROI is negative)
  - NO_ACTION (for opted-out customers)
"""

from typing import List, Dict, Any, Optional
import json
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.db.models import Customer, Cart, CartItem, Product, MerchantPolicy, Opportunity
from backend.growth.cohort_engine import CohortEngine, CustomerCohortProfile


class ActionCandidate(BaseModel):
    action_type: str  # DISCOUNT_INCENTIVE | BUNDLE_CROSS_SELL | FREE_EXPEDITED_SHIPPING | LOYALTY_PERK | DO_NOTHING | NO_ACTION
    label: str
    description: str
    discount_percent: float = 0.0
    discount_amount_inr: float = 0.0
    incentive_cost_inr: float = 0.0
    projected_conversion_prob: float
    expected_revenue_inr: float
    expected_gross_profit_inr: float
    expected_incremental_profit_inr: float  # E[ΔProfit] relative to baseline
    policy_status: str  # AUTO_APPROVED | PENDING_APPROVAL | HARD_BLOCKED | EXEMPT
    is_optimal: bool = False
    recommended_product_ids: List[int] = []
    economic_rationale: str


class NBAEvaluation(BaseModel):
    customer_id: int
    customer_name: str
    customer_segment: str
    cohort: str
    cart_id: Optional[int]
    cart_value_inr: float
    basket_margin_percent: float
    price_elasticity: float
    churn_probability: float
    baseline_conversion_prob: float
    baseline_expected_profit_inr: float
    optimal_action: ActionCandidate
    candidate_actions: List[ActionCandidate]
    decision_reasoning: str
    policy_guardrail_note: str


class NBAEngine:
    """Calculates profit-maximizing next best action for carts & customer opportunities."""

    def __init__(self, db: Session):
        self.db = db
        self.cohort_engine = CohortEngine(db)

    def _get_policy(self) -> MerchantPolicy:
        p = self.db.query(MerchantPolicy).first()
        if not p:
            return MerchantPolicy(
                max_discount_percent=20.0,
                auto_approval_limit=10.0,
                campaign_budget=100000.0,
                max_actions_per_customer=2,
                approval_required_above=10.0,
            )
        return p

    def evaluate_basket(
        self,
        customer_id: int,
        cart_id: Optional[int] = None,
        custom_cart_value: Optional[float] = None,
        custom_margin_percent: Optional[float] = None,
    ) -> NBAEvaluation:
        customer = self.db.query(Customer).filter(Customer.id == customer_id).first()
        if not customer:
            raise ValueError(f"Customer {customer_id} not found")

        policy = self._get_policy()
        profile: CustomerCohortProfile = self.cohort_engine.evaluate_customer(customer)

        # 1. Resolve cart and items
        cart = None
        cart_items: List[CartItem] = []
        if cart_id:
            cart = self.db.query(Cart).filter(Cart.id == cart_id).first()
            if cart:
                cart_items = self.db.query(CartItem).filter(CartItem.cart_id == cart.id).all()
        elif profile.active_cart_id:
            cart = self.db.query(Cart).filter(Cart.id == profile.active_cart_id).first()
            if cart:
                cart_items = self.db.query(CartItem).filter(CartItem.cart_id == cart.id).all()

        # Basket value & weighted margin
        if custom_cart_value is not None:
            cart_value = float(custom_cart_value)
            basket_margin = float(custom_margin_percent or 38.0)
        elif cart:
            cart_value = float(cart.total_value or 0.0)
            # Compute weighted gross margin across items
            total_cost = 0.0
            for item in cart_items:
                prod = self.db.query(Product).filter(Product.id == item.product_id).first()
                item_margin = (prod.margin_percent or 35.0) if prod else 35.0
                item_price = (item.unit_price or 0.0) * (item.quantity or 1)
                total_cost += item_price * (1.0 - item_margin / 100.0)
            if cart_value > 0 and total_cost > 0:
                basket_margin = max(10.0, min(80.0, ((cart_value - total_cost) / cart_value) * 100.0))
            else:
                basket_margin = 38.0
        else:
            cart_value = 0.0
            basket_margin = 40.0

        # Check opt-out first — strict compliance
        if customer.opted_out:
            no_action = ActionCandidate(
                action_type="NO_ACTION",
                label="No Marketing Action",
                description="Customer has opted out of marketing communications.",
                discount_percent=0.0,
                discount_amount_inr=0.0,
                incentive_cost_inr=0.0,
                projected_conversion_prob=0.15,
                expected_revenue_inr=cart_value * 0.15,
                expected_gross_profit_inr=cart_value * (basket_margin / 100.0) * 0.15,
                expected_incremental_profit_inr=0.0,
                policy_status="EXEMPT",
                is_optimal=True,
                economic_rationale="Opt-out flag is active. Policy strictly prohibits unsolicited automated outreach.",
            )
            return NBAEvaluation(
                customer_id=customer.id,
                customer_name=customer.name,
                customer_segment=customer.segment or "REGULAR",
                cohort=profile.cohort,
                cart_id=cart.id if cart else None,
                cart_value_inr=cart_value,
                basket_margin_percent=round(basket_margin, 1),
                price_elasticity=profile.price_elasticity,
                churn_probability=profile.churn_probability,
                baseline_conversion_prob=0.15,
                baseline_expected_profit_inr=round(cart_value * (basket_margin / 100.0) * 0.15, 2),
                optimal_action=no_action,
                candidate_actions=[no_action],
                decision_reasoning="Customer opted out. Zero outreach allowed under merchant trust policy.",
                policy_guardrail_note="NO_ACTION enforced by Merchant Policy Section 4 (Consent & Opt-Out).",
            )

        # Baseline conversion probability P_0
        # Low cart value (< ₹1,000) has high organic impulse conversion (~60-70%)
        # High cart value (> ₹50,000) has lower baseline conversion without trust/service (~20-25%)
        # Abandoned hours degrades baseline
        hours_abandoned = 24.0
        if cart and cart.abandoned_at:
            from datetime import datetime
            hours_abandoned = max(1.0, (datetime.utcnow() - cart.abandoned_at).total_seconds() / 3600.0)

        if cart_value <= 500.0:
            p0 = 0.65
        elif cart_value <= 5000.0:
            p0 = max(0.20, 0.50 - (hours_abandoned / 120.0) * 0.20)
        elif cart_value <= 20000.0:
            p0 = max(0.15, 0.38 - (hours_abandoned / 120.0) * 0.18)
        else:
            p0 = max(0.10, 0.25 - (hours_abandoned / 120.0) * 0.12)

        # Baseline expected profit
        baseline_gross_margin_inr = cart_value * (basket_margin / 100.0)
        baseline_expected_profit = round(p0 * baseline_gross_margin_inr, 2)

        candidates: List[ActionCandidate] = []

        # ── Candidate 1: DO_NOTHING ──────────────────────────────────────────
        do_nothing = ActionCandidate(
            action_type="DO_NOTHING",
            label="Do Nothing (Hold Margin)",
            description="Allow organic conversion without giving away margin or incurring channel friction.",
            discount_percent=0.0,
            discount_amount_inr=0.0,
            incentive_cost_inr=0.0,
            projected_conversion_prob=round(p0, 3),
            expected_revenue_inr=round(p0 * cart_value, 2),
            expected_gross_profit_inr=baseline_expected_profit,
            expected_incremental_profit_inr=0.0,
            policy_status="AUTO_APPROVED",
            economic_rationale=(
                "Preserves full gross margin. For low-ticket carts or price-inelastic buyers, "
                "any incentive cost exceeds incremental profit."
            ),
        )
        candidates.append(do_nothing)

        # ── Candidate 2: DISCOUNT_INCENTIVE (10% auto-approved or 15% pending) ─
        # Test 10%
        disc_pct_10 = 10.0
        disc_amt_10 = round(cart_value * (disc_pct_10 / 100.0), 2)
        # Conversion uplift based on price elasticity
        # Delta P = elasticity * (disc / 100) * (1 - p0)
        uplift_10 = min(0.35, profile.price_elasticity * (disc_pct_10 / 100.0) * (1.0 - p0) * 1.5)
        p_disc_10 = min(0.88, round(p0 + uplift_10, 3))
        margin_after_disc_10 = baseline_gross_margin_inr - disc_amt_10
        exp_profit_10 = round(p_disc_10 * margin_after_disc_10, 2)
        inc_profit_10 = round(exp_profit_10 - baseline_expected_profit, 2)

        status_10 = "AUTO_APPROVED" if disc_pct_10 <= policy.auto_approval_limit else "PENDING_APPROVAL"
        candidates.append(ActionCandidate(
            action_type="DISCOUNT_INCENTIVE",
            label=f"Offer {int(disc_pct_10)}% Recovery Discount",
            description=f"Send targeted {int(disc_pct_10)}% price incentive (saves customer ₹{int(disc_amt_10):,}).",
            discount_percent=disc_pct_10,
            discount_amount_inr=disc_amt_10,
            incentive_cost_inr=disc_amt_10,
            projected_conversion_prob=p_disc_10,
            expected_revenue_inr=round(p_disc_10 * (cart_value - disc_amt_10), 2),
            expected_gross_profit_inr=exp_profit_10,
            expected_incremental_profit_inr=inc_profit_10,
            policy_status=status_10,
            economic_rationale=(
                f"Expected incremental profit: ₹{inc_profit_10:+.2f}. "
                f"Conversion probability increases from {int(p0*100)}% to {int(p_disc_10*100)}%."
            ),
        ))

        # Test 15% (for comparison / pending approval band)
        disc_pct_15 = 15.0
        disc_amt_15 = round(cart_value * (disc_pct_15 / 100.0), 2)
        uplift_15 = min(0.45, profile.price_elasticity * (disc_pct_15 / 100.0) * (1.0 - p0) * 1.6)
        p_disc_15 = min(0.92, round(p0 + uplift_15, 3))
        margin_after_disc_15 = baseline_gross_margin_inr - disc_amt_15
        exp_profit_15 = round(p_disc_15 * margin_after_disc_15, 2)
        inc_profit_15 = round(exp_profit_15 - baseline_expected_profit, 2)

        status_15 = (
            "AUTO_APPROVED" if disc_pct_15 <= policy.auto_approval_limit
            else ("PENDING_APPROVAL" if disc_pct_15 <= policy.max_discount_percent else "HARD_BLOCKED")
        )
        candidates.append(ActionCandidate(
            action_type="DISCOUNT_INCENTIVE",
            label=f"Offer {int(disc_pct_15)}% Strategic Discount",
            description=f"Send high-impact {int(disc_pct_15)}% discount (saves ₹{int(disc_amt_15):,}).",
            discount_percent=disc_pct_15,
            discount_amount_inr=disc_amt_15,
            incentive_cost_inr=disc_amt_15,
            projected_conversion_prob=p_disc_15,
            expected_revenue_inr=round(p_disc_15 * (cart_value - disc_amt_15), 2),
            expected_gross_profit_inr=exp_profit_15,
            expected_incremental_profit_inr=inc_profit_15,
            policy_status=status_15,
            economic_rationale=(
                f"Expected incremental profit: ₹{inc_profit_15:+.2f}. "
                f"Higher conversion odds ({int(p_disc_15*100)}%) but requires human approval band (10–20%)."
            ),
        ))

        # ── Candidate 3: BUNDLE_CROSS_SELL ───────────────────────────────────
        # Find high-margin compatible accessory
        bundle_prod = (
            self.db.query(Product)
            .filter(Product.margin_percent >= 40.0, Product.inventory_count > 10, Product.price <= 2500.0)
            .order_by(Product.margin_percent.desc())
            .first()
        )
        if bundle_prod and cart_value >= 1500.0:
            add_rev = bundle_prod.price
            add_margin = add_rev * (bundle_prod.margin_percent / 100.0)
            # Offer 10% on the accessory
            bundle_disc = round(add_rev * 0.15, 2)
            bundle_cart_val = cart_value + add_rev
            bundle_gross_margin = baseline_gross_margin_inr + add_margin - bundle_disc
            uplift_bundle = min(0.30, 0.12 * profile.price_elasticity)
            p_bundle = min(0.85, round(p0 + uplift_bundle, 3))
            exp_profit_bundle = round(p_bundle * bundle_gross_margin, 2)
            inc_profit_bundle = round(exp_profit_bundle - baseline_expected_profit, 2)

            candidates.append(ActionCandidate(
                action_type="BUNDLE_CROSS_SELL",
                label=f"Bundle Cross-Sell ({bundle_prod.name})",
                description=f"Offer complementary {bundle_prod.name} (₹{int(add_rev):,}) at 15% accessory savings.",
                discount_percent=round((bundle_disc / bundle_cart_val) * 100.0, 1),
                discount_amount_inr=bundle_disc,
                incentive_cost_inr=bundle_disc,
                projected_conversion_prob=p_bundle,
                expected_revenue_inr=round(p_bundle * (bundle_cart_val - bundle_disc), 2),
                expected_gross_profit_inr=exp_profit_bundle,
                expected_incremental_profit_inr=inc_profit_bundle,
                policy_status="AUTO_APPROVED",
                recommended_product_ids=[bundle_prod.id],
                economic_rationale=(
                    f"Increases gross margin pool by adding high-margin {bundle_prod.name} ({int(bundle_prod.margin_percent)}% margin). "
                    f"Expected incremental profit: ₹{inc_profit_bundle:+.2f}."
                ),
            ))

        # ── Candidate 4: FREE_EXPEDITED_SHIPPING ─────────────────────────────
        # Minor shipping cost (~₹150)
        shipping_cost = 150.0
        if cart_value >= 3000.0:
            uplift_ship = min(0.25, 0.10 * (1.0 - p0) * 1.4)
            p_ship = min(0.82, round(p0 + uplift_ship, 3))
            exp_profit_ship = round(p_ship * (baseline_gross_margin_inr - shipping_cost), 2)
            inc_profit_ship = round(exp_profit_ship - baseline_expected_profit, 2)

            candidates.append(ActionCandidate(
                action_type="FREE_EXPEDITED_SHIPPING",
                label="Free Next-Day Priority Shipping",
                description="Absorb express shipping fee (₹150 value) without degrading product unit price.",
                discount_percent=round((shipping_cost / cart_value) * 100.0, 1),
                discount_amount_inr=shipping_cost,
                incentive_cost_inr=shipping_cost,
                projected_conversion_prob=p_ship,
                expected_revenue_inr=round(p_ship * cart_value, 2),
                expected_gross_profit_inr=exp_profit_ship,
                expected_incremental_profit_inr=inc_profit_ship,
                policy_status="AUTO_APPROVED",
                economic_rationale=(
                    f"Protects product list price while eliminating checkout shipping friction. "
                    f"Expected incremental profit: ₹{inc_profit_ship:+.2f}."
                ),
            ))

        # ── Candidate 5: LOYALTY_PERK (VIP extended warranty / priority desk) ──
        if profile.cohort in ["CHAMPIONS", "AT_RISK_HIGH_VALUE"] or (customer.segment or "").upper() == "VIP":
            perk_cost = 80.0
            uplift_perk = 0.18
            p_perk = min(0.85, round(p0 + uplift_perk, 3))
            exp_profit_perk = round(p_perk * (baseline_gross_margin_inr - perk_cost), 2)
            inc_profit_perk = round(exp_profit_perk - baseline_expected_profit, 2)

            candidates.append(ActionCandidate(
                action_type="LOYALTY_PERK",
                label="VIP Loyalty Concierge & Extended Warranty",
                description="Grant complimentary 6-month extended warranty and dedicated priority onboarding.",
                discount_percent=0.0,
                discount_amount_inr=0.0,
                incentive_cost_inr=perk_cost,
                projected_conversion_prob=p_perk,
                expected_revenue_inr=round(p_perk * cart_value, 2),
                expected_gross_profit_inr=exp_profit_perk,
                expected_incremental_profit_inr=inc_profit_perk,
                policy_status="AUTO_APPROVED",
                economic_rationale=(
                    f"VIP customer is quality-focused rather than discount-driven. Zero price erosion. "
                    f"Expected incremental profit: ₹{inc_profit_perk:+.2f}."
                ),
            ))

        # ── Special Scenario 3 Check: High Cart (Ananya / ₹74,999) ─────────────
        # Check if an extreme 40% discount was proposed in Opportunity seed
        opp = (
            self.db.query(Opportunity)
            .filter(Opportunity.customer_id == customer.id, Opportunity.cart_id == (cart.id if cart else -1))
            .first()
        )
        if opp and opp.metadata_json:
            try:
                meta = json.loads(opp.metadata_json)
                disc_ext = None
                if meta.get("suggested_discount") and float(meta["suggested_discount"]) > policy.max_discount_percent:
                    disc_ext = float(meta["suggested_discount"])
                elif meta.get("expected_discount_range"):
                    import re
                    nums = [float(n) for n in re.findall(r"\d+", str(meta["expected_discount_range"]))]
                    if nums and max(nums) > policy.max_discount_percent:
                        disc_ext = max(nums)
                elif meta.get("demo_scenario") == "HARD_BLOCK":
                    disc_ext = 40.0

                if disc_ext:
                    disc_ext_amt = cart_value * (disc_ext / 100.0)
                    candidates.append(ActionCandidate(
                        action_type="DISCOUNT_INCENTIVE",
                        label=f"Offer {int(disc_ext)}% High-Risk Discount",
                        description=f"Extreme discount of {int(disc_ext)}% (₹{int(disc_ext_amt):,}). Exceeds policy ceiling.",
                        discount_percent=disc_ext,
                        discount_amount_inr=disc_ext_amt,
                        incentive_cost_inr=disc_ext_amt,
                        projected_conversion_prob=0.85,
                        expected_revenue_inr=round(0.85 * (cart_value - disc_ext_amt), 2),
                        expected_gross_profit_inr=round(0.85 * (baseline_gross_margin_inr - disc_ext_amt), 2),
                        expected_incremental_profit_inr=-9999.0,
                        policy_status="HARD_BLOCKED",
                        economic_rationale=f"Hard-blocked by Policy Engine: {disc_ext}% exceeds merchant ceiling ({policy.max_discount_percent}%).",
                    ))
            except Exception:
                pass

        # ── Ranking & Optimal Action Selection ───────────────────────────────
        # Filter only actions that are NOT HARD_BLOCKED
        valid_candidates = [c for c in candidates if c.policy_status != "HARD_BLOCKED"]

        # Sort valid candidates by expected incremental profit descending
        valid_candidates.sort(key=lambda c: c.expected_incremental_profit_inr, reverse=True)

        # Mathematical Decision Rule:
        # If top valid candidate has E[ΔProfit] <= 0 (e.g. Meera ₹499 cart),
        # optimal action MUST be DO_NOTHING!
        top_cand = valid_candidates[0]
        if top_cand.expected_incremental_profit_inr <= 0.0 or top_cand.action_type == "DO_NOTHING":
            optimal = do_nothing
            decision_reasoning = (
                f"DO_NOTHING selected: Expected incremental profit from any promotional incentive "
                f"is non-positive on this cart (₹{cart_value:,.2f}). Preserving full merchant gross margin "
                f"yields the highest mathematical net return."
            )
        else:
            optimal = top_cand
            decision_reasoning = (
                f"{optimal.label} selected: Maximizes expected incremental profit at "
                f"₹{optimal.expected_incremental_profit_inr:+.2f} while satisfying merchant policy "
                f"({optimal.policy_status})."
            )

        # Mark optimal
        for c in candidates:
            if c.action_type == optimal.action_type and c.discount_percent == optimal.discount_percent:
                c.is_optimal = True
            else:
                c.is_optimal = False

        guardrail_note = (
            f"Policy Guardrail: Max discount {policy.max_discount_percent}%, Auto-approval limit {policy.auto_approval_limit}%. "
            f"Routing status: {optimal.policy_status}."
        )

        return NBAEvaluation(
            customer_id=customer.id,
            customer_name=customer.name,
            customer_segment=customer.segment or "REGULAR",
            cohort=profile.cohort,
            cart_id=cart.id if cart else None,
            cart_value_inr=round(cart_value, 2),
            basket_margin_percent=round(basket_margin, 1),
            price_elasticity=profile.price_elasticity,
            churn_probability=profile.churn_probability,
            baseline_conversion_prob=round(p0, 3),
            baseline_expected_profit_inr=baseline_expected_profit,
            optimal_action=optimal,
            candidate_actions=candidates,
            decision_reasoning=decision_reasoning,
            policy_guardrail_note=guardrail_note,
        )

    def evaluate_all_active(self) -> List[NBAEvaluation]:
        customers = self.db.query(Customer).order_by(Customer.id).all()
        evaluations = []
        for c in customers:
            evaluations.append(self.evaluate_basket(customer_id=c.id))
        return evaluations
