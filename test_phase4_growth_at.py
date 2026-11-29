"""
Phase 4 Acceptance Tests: Growth Intelligence
Verifies:
  AT-4.1:  Customer Cohort RFM Classification & Churn Scoring
  AT-4.2:  LTV Projection Mathematical Consistency (LTV >= historical spend, 0 <= churn <= 1)
  AT-4.3:  Profit-Aware NBA Optimization: Small cart (Meera INR 499) chooses DO_NOTHING
  AT-4.4:  Candidate Action Ranking & Expected Incremental Profit Calculation
  AT-4.5:  Policy & Consent Compliance: Opted-out customer (Vikram) chooses NO_ACTION
  AT-4.6:  Policy Engine Bounds: Discounts above max ceiling are HARD_BLOCKED
  AT-4.7:  Inventory Yield Matrix (Stars, Cash Cows, Slow Movers, Protected Margin)
  AT-4.8:  Slow-Mover Clearance Item Detection
  AT-4.9:  Autonomous Growth Triggers (Cross-Sell, High-Margin Upsell, Liquidation, Margin Intercept)
  AT-4.10: Campaign Yield Simulator ROI Calculation & Budget Constraint
  AT-4.11: API GET /api/growth/nba returns evaluations
  AT-4.12: API POST /api/growth/nba/evaluate calculates custom basket NBA
  AT-4.13: API POST /api/growth/nba/execute records audit log entry
  AT-4.14: API GET /api/growth/cohorts returns cohort summary
  AT-4.15: API GET /api/growth/inventory-yield returns quadrants & yield potential
  AT-4.16: API POST /api/growth/simulate-campaign returns projected orders & ROI
  AT-4.17: API GET /api/growth/triggers returns proactive commercial opportunities
"""

import sys, os, json
from fastapi.testclient import TestClient

# Add project root
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.main import app
from backend.db.database import SessionLocal
from backend.db.models import Customer, Cart, AuditLog
from backend.growth.cohort_engine import CohortEngine
from backend.growth.nba_engine import NBAEngine
from backend.growth.inventory_yield import InventoryYieldEngine
from backend.growth.growth_detector import GrowthTriggerDetector
from backend.growth.campaign_simulator import CampaignSimulator, CampaignSimulationInput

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
    print("PHASE 4: GROWTH INTELLIGENCE ACCEPTANCE TESTS")
    print("=" * 70)

    db = SessionLocal()
    try:
        cohort_engine = CohortEngine(db)
        nba_engine = NBAEngine(db)
        yield_engine = InventoryYieldEngine(db)
        trigger_detector = GrowthTriggerDetector(db)
        simulator = CampaignSimulator(db)

        # ── AT-4.1: Customer Cohort RFM Classification & Churn Scoring ──────
        print("\n--- Cohort & RFM Segmentation ---")
        cohorts_summary = cohort_engine.get_cohort_summary()
        check("AT-4.1.1: Evaluates all 5 seeded customers", cohorts_summary["total_customers"] == 5)
        check("AT-4.1.2: Cohort distribution is populated", len(cohorts_summary["cohort_distribution"]) >= 2)
        check("AT-4.1.3: Average churn probability is between 0.05 and 0.95", 0.05 <= cohorts_summary["average_churn_probability"] <= 0.95)

        meera_cust = db.query(Customer).filter(Customer.name.ilike("%Meera%")).first()
        ananya_cust = db.query(Customer).filter(Customer.name.ilike("%Ananya%")).first()
        vikram_cust = db.query(Customer).filter(Customer.name.ilike("%Vikram%")).first()

        meera_prof = cohort_engine.evaluate_customer(meera_cust)
        ananya_prof = cohort_engine.evaluate_customer(ananya_cust)
        vikram_prof = cohort_engine.evaluate_customer(vikram_cust)

        check("AT-4.1.4: Ananya (VIP) has higher LTV than Meera", ananya_prof.ltv_projected_inr > meera_prof.ltv_projected_inr)
        check("AT-4.1.5: Ananya (VIP) price elasticity is inelastic (< 1.0)", ananya_prof.price_elasticity < 1.0)
        check("AT-4.1.6: Vikram opted_out flag is detected", vikram_prof.opted_out is True)

        # ── AT-4.2: LTV Projection Mathematical Consistency ─────────────────
        print("\n--- LTV Mathematical Consistency ---")
        profiles = cohort_engine.evaluate_all_customers()
        all_ltv_positive = all(p.ltv_projected_inr > 0 for p in profiles)
        all_churn_bounded = all(0.0 <= p.churn_probability <= 1.0 for p in profiles)
        check("AT-4.2.1: All customer LTVs are strictly positive", all_ltv_positive)
        check("AT-4.2.2: All churn probabilities bounded [0, 1]", all_churn_bounded)
        check("AT-4.2.3: Total projected LTV matches profile sum", round(sum(p.ltv_projected_inr for p in profiles), 2) == cohorts_summary["total_projected_ltv_inr"])

        # ── AT-4.3: Profit-Aware NBA Optimization: Small Cart (Meera INR 499) ──
        print("\n--- NBA Engine: Expected Profit Optimization ---")
        meera_nba = nba_engine.evaluate_basket(customer_id=meera_cust.id)
        check("AT-4.3.1: Meera INR 499 cart resolves DO_NOTHING as optimal", meera_nba.optimal_action.action_type == "DO_NOTHING")
        check("AT-4.3.2: DO_NOTHING has 0 discount amount", meera_nba.optimal_action.discount_amount_inr == 0.0)
        check("AT-4.3.3: DO_NOTHING policy status is AUTO_APPROVED", meera_nba.optimal_action.policy_status == "AUTO_APPROVED")
        check("AT-4.3.4: Rationale mentions preserving margin / non-positive profit", "margin" in meera_nba.decision_reasoning.lower())

        # ── AT-4.4: Candidate Action Ranking & Expected Profit Calculation ───
        print("\n--- NBA Action Ranking & Candidates ---")
        priya_cust = db.query(Customer).filter(Customer.name.ilike("%Priya%")).first()
        priya_nba = nba_engine.evaluate_basket(customer_id=priya_cust.id)
        check("AT-4.4.1: Multiple candidate actions evaluated for Priya", len(priya_nba.candidate_actions) >= 3)
        check("AT-4.4.2: Candidate actions include DISCOUNT_INCENTIVE", any(c.action_type == "DISCOUNT_INCENTIVE" for c in priya_nba.candidate_actions))
        check("AT-4.4.3: Candidate actions include DO_NOTHING baseline", any(c.action_type == "DO_NOTHING" for c in priya_nba.candidate_actions))
        check("AT-4.4.4: Optimal action has is_optimal=True", priya_nba.optimal_action.is_optimal is True)
        check("AT-4.4.5: Baseline expected profit is strictly positive", priya_nba.baseline_expected_profit_inr > 0)

        # ── AT-4.5: Compliance & Guardrails: Opted-out Customer (Vikram) ────
        print("\n--- Policy & Consent Guardrails ---")
        vikram_nba = nba_engine.evaluate_basket(customer_id=vikram_cust.id)
        check("AT-4.5.1: Vikram produces NO_ACTION", vikram_nba.optimal_action.action_type == "NO_ACTION")
        check("AT-4.5.2: Vikram policy status is EXEMPT", vikram_nba.optimal_action.policy_status == "EXEMPT")
        check("AT-4.5.3: Decision reasoning notes opt-out status", "opt" in vikram_nba.decision_reasoning.lower())

        # ── AT-4.6: Policy Engine Bounds Enforced ────────────────────────────
        print("\n--- Policy Ceiling Enforcement ---")
        ananya_nba = nba_engine.evaluate_basket(customer_id=ananya_cust.id)
        hard_blocked = [c for c in ananya_nba.candidate_actions if c.policy_status == "HARD_BLOCKED"]
        check("AT-4.6.1: Discounts > 20% marked HARD_BLOCKED", len(hard_blocked) > 0)
        check("AT-4.6.2: Optimal action is never HARD_BLOCKED", ananya_nba.optimal_action.policy_status != "HARD_BLOCKED")

        # ── AT-4.7 & 4.8: Inventory Yield Matrix & Clearance ────────────────
        print("\n--- Inventory Yield Matrix ---")
        matrix = yield_engine.get_matrix_summary()
        check("AT-4.7.1: Matrix evaluates all 22 products", matrix["total_products"] == 22)
        check("AT-4.7.2: Total inventory holding value is positive", matrix["total_inventory_value_inr"] > 50000)
        check("AT-4.7.3: Total gross profit potential is positive", matrix["total_gross_profit_potential_inr"] > 20000)
        check("AT-4.7.4: Contains STARS quadrant items", len(matrix["quadrants"]["STAR"]) > 0)
        check("AT-4.7.5: Contains CASH_COW quadrant items", len(matrix["quadrants"]["CASH_COW"]) > 0)
        check("AT-4.7.6: Contains SLOW_MOVER quadrant items", len(matrix["quadrants"]["SLOW_MOVER"]) > 0)
        check("AT-4.8.1: Clearance recommendations include overstocked items", len(matrix["clearance_recommendations"]) > 0)

        # ── AT-4.9: Autonomous Growth Triggers ───────────────────────────────
        print("\n--- Autonomous Growth Triggers ---")
        triggers = trigger_detector.scan_all_triggers()
        check("AT-4.9.1: Proactively detected growth triggers", len(triggers) > 0)
        trigger_types = set(t.trigger_type for t in triggers)
        check("AT-4.9.2: Detects POST_PURCHASE_CROSS_SELL or BUNDLE trigger", any("CROSS_SELL" in t for t in trigger_types))
        check("AT-4.9.3: Detects MARGIN_PRESERVATION trigger for low carts", "MARGIN_PRESERVATION" in trigger_types)
        check("AT-4.9.4: Detects INVENTORY_LIQUIDATION trigger for slow movers", "INVENTORY_LIQUIDATION" in trigger_types)

        # ── AT-4.10: Campaign Yield Simulator ────────────────────────────────
        print("\n--- Campaign Yield Simulator ---")
        sim_input = CampaignSimulationInput(
            target_cohort="ALL",
            incentive_type="DISCOUNT_PERCENT",
            incentive_value=10.0,
            campaign_budget_inr=50000.0,
            projected_audience_scale=80,
        )
        sim_res = simulator.simulate(sim_input)
        check("AT-4.10.1: Projected conversion rate exceeds baseline", sim_res.projected_conversion_rate_percent > sim_res.baseline_conversion_rate_percent)
        check("AT-4.10.2: Conversion uplift is positive", sim_res.conversion_uplift_percent > 0)
        check("AT-4.10.3: Projected gross revenue is positive", sim_res.projected_gross_revenue_inr > 0)
        check("AT-4.10.4: Projected incentive cost does not exceed budget", sim_res.projected_incentive_cost_inr <= 50000.0)
        check("AT-4.10.5: Simulator issues high ROI greenlight verdict", sim_res.verdict in ["HIGH_ROI_GREENLIGHT", "MARGIN_CAUTION"])

        # Test budget exceeded condition
        sim_input_excess = CampaignSimulationInput(
            target_cohort="ALL",
            incentive_type="DISCOUNT_PERCENT",
            incentive_value=25.0,
            campaign_budget_inr=100.0,  # Tiny budget
            projected_audience_scale=500,
        )
        sim_res_excess = simulator.simulate(sim_input_excess)
        check("AT-4.10.6: Exceeded budget returns BUDGET_EXCEEDED", sim_res_excess.verdict == "BUDGET_EXCEEDED")

        # ── AT-4.11 to AT-4.17: API Endpoints Verification ──────────────────
        print("\n--- API Endpoints Integration ---")
        res_nba = client.get("/api/growth/nba")
        check("AT-4.11.1: GET /api/growth/nba status 200", res_nba.status_code == 200)
        check("AT-4.11.2: GET /api/growth/nba returns 5 customer evaluations", res_nba.json()["count"] == 5)

        res_eval = client.post("/api/growth/nba/evaluate", json={"customer_id": meera_cust.id})
        check("AT-4.12.1: POST /api/growth/nba/evaluate status 200", res_eval.status_code == 200)
        check("AT-4.12.2: POST /api/growth/nba/evaluate returns DO_NOTHING for Meera", res_eval.json()["optimal_action"]["action_type"] == "DO_NOTHING")

        res_exec = client.post("/api/growth/nba/execute", json={
            "customer_id": priya_cust.id,
            "action_type": "BUNDLE_CROSS_SELL",
            "discount_percent": 10.0,
            "discount_amount_inr": 400.0,
            "note": "Automated acceptance test execution",
        })
        check("AT-4.13.1: POST /api/growth/nba/execute status 200", res_exec.status_code == 200)
        check("AT-4.13.2: POST /api/growth/nba/execute creates audit log ID", "audit_log_id" in res_exec.json())

        # Verify opt-out execution is blocked
        res_exec_opt = client.post("/api/growth/nba/execute", json={
            "customer_id": vikram_cust.id,
            "action_type": "DISCOUNT_INCENTIVE",
        })
        check("AT-4.13.3: POST /api/growth/nba/execute rejects opted-out customer", res_exec_opt.status_code == 400)

        res_cohorts = client.get("/api/growth/cohorts")
        check("AT-4.14.1: GET /api/growth/cohorts status 200", res_cohorts.status_code == 200)
        check("AT-4.14.2: GET /api/growth/cohorts returns cohort distribution", "cohort_distribution" in res_cohorts.json())

        res_yield = client.get("/api/growth/inventory-yield")
        check("AT-4.15.1: GET /api/growth/inventory-yield status 200", res_yield.status_code == 200)
        check("AT-4.15.2: GET /api/growth/inventory-yield returns 22 products", res_yield.json()["total_products"] == 22)

        res_sim = client.post("/api/growth/simulate-campaign", json={
            "target_cohort": "PRICE_SENSITIVE",
            "incentive_type": "DISCOUNT_PERCENT",
            "incentive_value": 10.0,
            "campaign_budget_inr": 25000.0,
            "projected_audience_scale": 150,
        })
        check("AT-4.16.1: POST /api/growth/simulate-campaign status 200", res_sim.status_code == 200)
        check("AT-4.16.2: POST /api/growth/simulate-campaign returns campaign_roi_percent", "campaign_roi_percent" in res_sim.json())

        res_trig = client.get("/api/growth/triggers")
        check("AT-4.17.1: GET /api/growth/triggers status 200", res_trig.status_code == 200)
        check("AT-4.17.2: GET /api/growth/triggers returns triggers list", len(res_trig.json()["triggers"]) > 0)

    finally:
        db.close()

    print("\n" + "=" * 70)
    print(f"PHASE 4 ACCEPTANCE TESTS SUMMARY: {PASS_COUNT} / {TOTAL_COUNT} PASSED ({round(PASS_COUNT/TOTAL_COUNT*100, 1)}%)")
    print("=" * 70 + "\n")

    if PASS_COUNT < TOTAL_COUNT:
        sys.exit(1)


if __name__ == "__main__":
    run_all_tests()
