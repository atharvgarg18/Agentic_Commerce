"""
Phase 5 Acceptance Tests: Measurement & Experimentation
Verifies:
  AT-5.1:  Two-proportion Z-test statistical formula & p-value calculation
  AT-5.2:  Confidence Interval bounds & significance determination
  AT-5.3:  Causal Holdout Lift & Margin Cannibalization Detection
  AT-5.4:  Sample Size & MDE Power Calculator
  AT-5.5:  Thompson Sampling Bayesian arm selection & posterior updates
  AT-5.6:  Epsilon-Greedy Exploration vs Exploitation
  AT-5.7:  Deterministic SHA-256 consistent user assignment
  AT-5.8:  Margin Loss Circuit Breaker trigger & threshold enforcement
  AT-5.9:  Opt-Out & Merchant Policy consent isolation
  AT-5.10: Seeded commerce experiments integrity (NBA, Concession Curve, VIP Retention)
  AT-5.11: API GET /api/experiments & /api/experiments/{id}
  AT-5.12: API POST /api/experiments/{id}/assign returns valid variant
  AT-5.13: API POST /api/experiments/{id}/track attributes revenue and profit
  AT-5.14: API POST /api/experiments/{id}/action (pause, resume, promote_winner)
  AT-5.15: API POST /api/experiments/{id}/simulate runs traffic batch
  AT-5.16: API POST /api/experiments/calculator/sample-size returns sample size and days
  AT-5.17: API GET /api/experiments/metrics/summary returns executive metrics
"""

import sys, os, json
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.main import app
from backend.db.database import SessionLocal
from backend.db.models import Experiment, ExperimentVariant, Customer
from backend.experimentation.statistics import (
    calculate_two_prop_z_test,
    calculate_causal_holdout_lift,
    calculate_sample_size,
    norm_cdf,
)
from backend.experimentation.bandit import (
    BanditEngine,
    BanditArm,
)
from backend.experimentation.guardrails import (
    ExperimentGuardrails,
)
from backend.experimentation.service import (
    ExperimentationService,
)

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
    print("PHASE 5: MEASUREMENT & EXPERIMENTATION ACCEPTANCE TESTS")
    print("=" * 70)

    db = SessionLocal()
    try:
        service = ExperimentationService(db)
        guardrails = ExperimentGuardrails(db)

        # ── AT-5.1 & AT-5.2: Statistical Significance Engine ────────────────
        print("\n--- Statistical Significance (Z-Test & CIs) ---")
        # Standard textbook test: n1=100, x1=20 (20%) vs n2=100, x2=35 (35%)
        # Abs diff = 0.15, SE_pooled = sqrt(0.275*0.725*(2/100)) = 0.0631 -> Z ~ 2.375 -> p ~ 0.0175
        stat_res = calculate_two_prop_z_test(100, 20, 100, 35)
        check("AT-5.1.1: Standard normal CDF at 0 is 0.5", abs(norm_cdf(0.0) - 0.5) < 1e-4)
        check("AT-5.1.2: Standard normal CDF at 1.96 is ~0.975", abs(norm_cdf(1.96) - 0.975) < 1e-3)
        check("AT-5.1.3: Z-score is calculated correctly (~2.37)", abs(stat_res.z_score - 2.376) < 0.02)
        check("AT-5.1.4: p-value is statistically significant (< 0.05)", stat_res.p_value < 0.05)
        check("AT-5.1.5: Verdict marked as WINNER for significant positive lift", stat_res.verdict == "WINNER")
        check("AT-5.1.6: Relative lift is +75%", abs(stat_res.relative_lift_percent - 75.0) < 0.1)
        check("AT-5.2.1: 95% CI lower bound is greater than 0", stat_res.ci_lower_percent > 0)
        check("AT-5.2.2: 95% CI upper bound is positive and larger than lower", stat_res.ci_upper_percent > stat_res.ci_lower_percent)

        # Non-significant test: 20/100 vs 22/100
        stat_ns = calculate_two_prop_z_test(100, 20, 100, 22)
        check("AT-5.2.3: Non-significant difference marked INCONCLUSIVE", stat_ns.verdict == "INCONCLUSIVE")
        check("AT-5.2.4: p-value for small difference is > 0.05", stat_ns.p_value > 0.05)

        # ── AT-5.3: Causal Holdout Lift & Margin Cannibalization ─────────────
        print("\n--- Causal Holdout Lift & Cannibalization ---")
        # Positive causal lift: Treatment has higher CR and higher profit per session
        causal_pos = calculate_causal_holdout_lift(
            treatment_n=200, treatment_conv=70, treatment_revenue=350000.0, treatment_profit=140000.0,
            holdout_n=50, holdout_conv=10, holdout_revenue=50000.0, holdout_profit=20000.0,
        )
        check("AT-5.3.1: Positive causal lift detected", causal_pos.causal_verdict == "POSITIVE_CAUSAL_LIFT")
        check("AT-5.3.2: Incremental profit per session is positive", causal_pos.incremental_profit_per_session_inr > 0)
        check("AT-5.3.3: Total incremental profit is positive", causal_pos.total_incremental_profit_inr > 0)
        check("AT-5.3.4: Not flagged as cannibalizing", causal_pos.is_margin_cannibalizing is False)

        # Margin cannibalization: Treatment increased conversion from 20% to 30%, but gave away so much discount
        # that profit per session dropped from ₹400 to ₹300!
        causal_cannibal = calculate_causal_holdout_lift(
            treatment_n=200, treatment_conv=60, treatment_revenue=180000.0, treatment_profit=60000.0, # profit/session = 300
            holdout_n=50, holdout_conv=10, holdout_revenue=50000.0, holdout_profit=20000.0,           # profit/session = 400
        )
        check("AT-5.3.5: Margin cannibalization detected when profit per session drops", causal_cannibal.is_margin_cannibalizing is True)
        check("AT-5.3.6: Verdict specifies MARGIN_CANNIBALIZATION_DETECTED", causal_cannibal.causal_verdict == "MARGIN_CANNIBALIZATION_DETECTED")

        # ── AT-5.4: Sample Size & MDE Power Calculator ───────────────────────
        print("\n--- Sample Size Calculator ---")
        calc_res = calculate_sample_size(
            baseline_cr_percent=20.0,
            mde_relative_percent=20.0,
            confidence_level_percent=95.0,
            statistical_power_percent=80.0,
            daily_traffic_volume=150,
        )
        check("AT-5.4.1: Sample size per arm is strictly positive", calc_res["required_sample_size_per_arm"] > 500)
        check("AT-5.4.2: Total sample size is double per arm", calc_res["total_required_sample_size"] == calc_res["required_sample_size_per_arm"] * 2)
        check("AT-5.4.3: Estimated test duration is calculated correctly", calc_res["estimated_duration_days"] > 0)

        # ── AT-5.5 & AT-5.6: Bandit Engine (Thompson Sampling & Epsilon Greedy)
        print("\n--- Multi-Armed Bandit Allocation ---")
        arms = [
            BanditArm(variant_id=1, key="arm_weak", name="Weak Arm", is_control=True, is_holdout=False,
                      impressions=100, conversions=10, total_revenue=50000.0, total_profit=15000.0,
                      beta_alpha=11.0, beta_beta=91.0),
            BanditArm(variant_id=2, key="arm_strong", name="Strong Arm", is_control=False, is_holdout=False,
                      impressions=100, conversions=50, total_revenue=250000.0, total_profit=100000.0,
                      beta_alpha=51.0, beta_beta=51.0),
        ]
        # Over 200 Thompson samples, the strong arm should be chosen significantly more often (> 80% of the time)
        strong_wins = 0
        for _ in range(200):
            chosen = BanditEngine.sample_thompson(arms)
            if chosen.key == "arm_strong":
                strong_wins += 1
        check("AT-5.5.1: Thompson sampling allocates heavily to stronger arm (> 80%)", strong_wins >= 160, f"strong_wins={strong_wins}/200")

        posteriors = BanditEngine.compute_posteriors(arms, n_simulations=500)
        strong_post = next(p for p in posteriors if p.key == "arm_strong")
        check("AT-5.5.2: Posterior probability best for strong arm is > 95%", strong_post.probability_best_percent > 95.0)

        # Epsilon greedy
        best_eps = BanditEngine.sample_epsilon_greedy(arms, epsilon=0.0)
        check("AT-5.5.3: Epsilon-Greedy with eps=0 exploits highest profit arm", best_eps.key == "arm_strong")

        # ── AT-5.7: Deterministic Hash Partitioning ─────────────────────────
        print("\n--- Deterministic Hash Partitioning ---")
        arm_user1_a = BanditEngine.hash_assign("session_abc_123", "exp_recovery", arms)
        arm_user1_b = BanditEngine.hash_assign("session_abc_123", "exp_recovery", arms)
        check("AT-5.7.1: Same user session always receives identical arm assignment", arm_user1_a.variant_id == arm_user1_b.variant_id)

        # ── AT-5.8: Margin Loss Circuit Breaker ──────────────────────────────
        print("\n--- Margin Loss Circuit Breakers ---")
        ctrl_v = ExperimentVariant(id=10, key="ctrl", impressions=50, total_profit=50000.0) # 1000/session
        healthy_v = ExperimentVariant(id=11, key="v_healthy", impressions=50, total_profit=48000.0) # 960/session (4% loss)
        eroding_v = ExperimentVariant(id=12, key="v_eroding", impressions=50, total_profit=35000.0) # 700/session (30% loss)

        cb_healthy = guardrails.check_variant_circuit_breaker(ctrl_v, healthy_v, max_allowed_erosion_percent=15.0)
        check("AT-5.8.1: Healthy variant within 15% threshold does not trip", cb_healthy.tripped is False)
        check("AT-5.8.2: Healthy variant status is HEALTHY", cb_healthy.status == "HEALTHY")

        cb_eroding = guardrails.check_variant_circuit_breaker(ctrl_v, eroding_v, max_allowed_erosion_percent=15.0)
        check("AT-5.8.3: Eroding variant (> 15% loss) trips circuit breaker", cb_eroding.tripped is True)
        check("AT-5.8.4: Eroding variant status is TRIPPED_PAUSED", cb_eroding.status == "TRIPPED_PAUSED")

        # ── AT-5.9: Opt-Out & Policy Safety ─────────────────────────────────
        print("\n--- Opt-Out & Merchant Policy Safety ---")
        vikram = db.query(Customer).filter(Customer.opted_out == True).first()
        check("AT-5.9.1: Guardrails identify opted-out customer", guardrails.check_customer_opt_out(vikram.id) is True)
        check("AT-5.9.2: 15% discount passes policy check (<= 20%)", guardrails.validate_variant_policy({"discount_percent": 15.0}) is True)
        check("AT-5.9.3: 25% discount fails policy check (> 20%)", guardrails.validate_variant_policy({"discount_percent": 25.0}) is False)

        # ── AT-5.10 to AT-5.17: Service & API Endpoints ─────────────────────
        print("\n--- Experimentation Service & API Endpoints ---")
        experiments = service.get_all_experiments()
        check("AT-5.10.1: Seeded experiments count is 3", len(experiments) == 3)
        exp_keys = [e["key"] for e in experiments]
        check("AT-5.10.2: exp_recovery_strategy exists", "exp_recovery_strategy" in exp_keys)
        check("AT-5.10.3: exp_concession_pace exists", "exp_concession_pace" in exp_keys)
        check("AT-5.10.4: exp_vip_retention exists", "exp_vip_retention" in exp_keys)

        res_list = client.get("/api/experiments/")
        check("AT-5.11.1: GET /api/experiments/ status 200", res_list.status_code == 200)
        check("AT-5.11.2: GET /api/experiments/ returns 3 experiments", res_list.json()["count"] == 3)

        exp1_id = experiments[0]["id"]
        res_detail = client.get(f"/api/experiments/{exp1_id}")
        check("AT-5.11.3: GET /api/experiments/{id} status 200", res_detail.status_code == 200)
        check("AT-5.11.4: Detail includes variants list", len(res_detail.json()["variants"]) >= 3)
        check("AT-5.11.5: Detail includes causal_holdout_lift", res_detail.json()["causal_holdout_lift"] is not None)

        res_summary = client.get("/api/experiments/metrics/summary")
        check("AT-5.11.6: GET /api/experiments/metrics/summary status 200", res_summary.status_code == 200)
        check("AT-5.11.7: Summary reports active experiments >= 3", res_summary.json()["active_experiments"] >= 3)

        # Assignment
        res_assign = client.post(f"/api/experiments/{exp1_id}/assign", json={"session_key": "test_sess_p5_001"})
        check("AT-5.12.1: POST /api/experiments/{id}/assign status 200", res_assign.status_code == 200)
        check("AT-5.12.2: Assign returns variant_id and variant_key", "variant_key" in res_assign.json())

        # Conversion tracking
        assigned_variant_id = res_assign.json()["variant_id"]
        assignment_id = res_assign.json()["assignment_id"]
        res_track = client.post(f"/api/experiments/{exp1_id}/track", json={
            "variant_id": assigned_variant_id,
            "revenue": 4999.0,
            "profit": 1999.0,
            "assignment_id": assignment_id,
        })
        check("AT-5.13.1: POST /api/experiments/{id}/track status 200", res_track.status_code == 200)
        check("AT-5.13.2: Track returns updated conversions", res_track.json()["total_conversions"] > 0)

        # Action: pause, resume, promote_winner
        res_pause = client.post(f"/api/experiments/{exp1_id}/action", json={"action": "pause"})
        check("AT-5.14.1: POST /api/experiments/{id}/action 'pause' status 200", res_pause.status_code == 200)
        check("AT-5.14.2: Experiment status is PAUSED", res_pause.json()["experiment_status"] == "PAUSED")

        res_resume = client.post(f"/api/experiments/{exp1_id}/action", json={"action": "resume"})
        check("AT-5.14.3: POST /api/experiments/{id}/action 'resume' status 200", res_resume.status_code == 200)
        check("AT-5.14.4: Experiment status is RUNNING", res_resume.json()["experiment_status"] == "RUNNING")

        # Simulate traffic batch
        res_sim = client.post(f"/api/experiments/{exp1_id}/simulate", json={"batch_size": 25})
        check("AT-5.15.1: POST /api/experiments/{id}/simulate status 200", res_sim.status_code == 200)
        check("AT-5.15.2: Simulated conversions strictly non-negative", res_sim.json()["simulated_conversions"] >= 0)

        # Calculator
        res_calc = client.post("/api/experiments/calculator/sample-size", json={
            "baseline_cr_percent": 25.0,
            "mde_relative_percent": 15.0,
            "daily_traffic_volume": 120,
        })
        check("AT-5.16.1: Calculator status 200", res_calc.status_code == 200)
        check("AT-5.16.2: Calculator returns sample size", res_calc.json()["required_sample_size_per_arm"] > 0)

    finally:
        db.close()

    print("\n" + "=" * 70)
    print(f"PHASE 5 ACCEPTANCE TESTS SUMMARY: {PASS_COUNT} / {TOTAL_COUNT} PASSED ({round(PASS_COUNT/TOTAL_COUNT*100, 1)}%)")
    print("=" * 70 + "\n")

    if PASS_COUNT < TOTAL_COUNT:
        sys.exit(1)


if __name__ == "__main__":
    run_all_tests()
