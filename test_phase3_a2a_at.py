"""
Phase 3 Acceptance Tests: AI Buyer & Agent-to-Agent (A2A) Commerce
Verifies:
  AT-3.1:  A2A Protocol schema validation and message types
  AT-3.2:  BuyerEvaluator multi-attribute utility ranking
  AT-3.3:  NegotiationStrategyEngine concession curves and boundary acceptance
  AT-3.4:  AIBuyerAgent procurement selection and bundle optimization
  AT-3.5:  POST /api/a2a/session initializes agent_mode=True session
  AT-3.6:  POST /api/a2a/propose enforces discount ceilings and margin floors
  AT-3.7:  POST /api/a2a/propose rejects out-of-stock items cleanly
  AT-3.8:  POST /api/a2a/execute creates verified order with HMAC signature
  AT-3.9:  POST /api/a2a/simulate runs autonomous multi-turn negotiation
  AT-3.10: GET /api/conversation/orders/{id} returns dynamic ETA and 4-step stepper
  AT-3.11: AuditLog records complete machine-to-machine audit trail
"""

import sys, os, json
from fastapi.testclient import TestClient

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.main import app
from backend.db.database import SessionLocal
from backend.db.models import ConversationSession, ConversationOrder, AuditLog, Product
from backend.buyer.a2a_protocol import (
    A2AMessageType, BuyerStrategy, ProposedItem, A2AProposal,
    A2AMerchantResponse, A2ASettlementContract
)
from backend.buyer.buyer_evaluator import BuyerEvaluator
from backend.buyer.buyer_strategy import NegotiationStrategyEngine
from backend.buyer.buyer_agent import AIBuyerAgent

client = TestClient(app)

PASS_COUNT = 0
TOTAL_COUNT = 0

def check(name: str, condition: bool, extra: str = ""):
    global PASS_COUNT, TOTAL_COUNT
    TOTAL_COUNT += 1
    if condition:
        PASS_COUNT += 1
        print(f"  [+] {name}: PASS" + (f" -- {extra}" if extra else ""))
    else:
        print(f"  [X] {name}: FAIL" + (f" -- {extra}" if extra else ""))
        sys.exit(1)


def run_tests():
    print("=== AT-3.1: A2A Protocol schemas ===")
    proposal = A2AProposal(
        session_key="test_sess",
        turn=1,
        items=[
            ProposedItem(
                product_id=1,
                name="SonicPods Pro",
                list_unit_price=3999.0,
                requested_discount_percent=10.0,
                proposed_unit_price=3599.1,
            )
        ],
        proposed_subtotal=3999.0,
        proposed_discount_total=399.9,
        proposed_final_total=3599.1,
        rationale="Opening bid",
        buyer_strategy=BuyerStrategy.BALANCED,
    )
    check("AT-3.1a", proposal.turn == 1)
    check("AT-3.1b", proposal.buyer_strategy == BuyerStrategy.BALANCED)
    check("AT-3.1c", len(proposal.items) == 1)

    print("\n=== AT-3.2: BuyerEvaluator multi-attribute ranking ===")
    evaluator = BuyerEvaluator()
    mock_products = [
        {
            "id": 1,
            "sku": "SPP-001",
            "name": "SonicPods Pro",
            "category": "Audio",
            "price": 3999.0,
            "in_stock": True,
            "inventory_count": 15,
            "discount_ceiling": 10.0,
            "margin_percent": 25.0,
            "delivery_days": 2,
            "tags": ["audio", "wireless", "earbuds"],
            "specifications": {"battery": "30h"},
        },
        {
            "id": 2,
            "sku": "PBM-001",
            "name": "ProBook Max",
            "category": "Laptops",
            "price": 52999.0,
            "in_stock": True,
            "inventory_count": 8,
            "discount_ceiling": 10.0,
            "margin_percent": 20.0,
            "delivery_days": 3,
            "tags": ["laptop", "programming"],
            "specifications": {"ram": "16GB"},
        },
        {
            "id": 22,
            "sku": "OOS-001",
            "name": "Out of Stock Lamp",
            "category": "Lighting",
            "price": 2499.0,
            "in_stock": False,
            "inventory_count": 0,
        },
    ]

    res_audio = evaluator.evaluate_product(
        mock_products[0], target_category="Audio", max_budget=5000.0
    )
    check("AT-3.2a", res_audio["eligible"] is True, f"utility={res_audio['utility_score']}")
    check("AT-3.2b", res_audio["utility_score"] > 0.6)

    res_oos = evaluator.evaluate_product(mock_products[2], max_budget=5000.0)
    check("AT-3.2c", res_oos["eligible"] is False, f"reason={res_oos.get('reason')}")

    ranked = evaluator.rank_catalog(mock_products, target_category="Laptops", max_budget=60000.0)
    check("AT-3.2d", len(ranked) >= 1)
    check("AT-3.2e", ranked[0]["name"] == "ProBook Max")

    print("\n=== AT-3.3: NegotiationStrategyEngine concession curves ===")
    engine_agg = NegotiationStrategyEngine(strategy=BuyerStrategy.AGGRESSIVE)
    engine_bal = NegotiationStrategyEngine(strategy=BuyerStrategy.BALANCED)

    init_agg = engine_agg.get_initial_requested_discount(product_margin=25.0, discount_ceiling=10.0)
    init_bal = engine_bal.get_initial_requested_discount(product_margin=25.0, discount_ceiling=10.0)
    check("AT-3.3a", init_agg >= init_bal, f"agg={init_agg}, bal={init_bal}")

    counter_disc, _ = engine_bal.calculate_counter_offer(
        turn=2, max_turns=4, initial_requested_discount=10.0,
        merchant_offered_discount=5.0, min_acceptable_discount=6.0
    )
    check("AT-3.3b", counter_disc >= 5.0 and counter_disc <= 10.0, f"counter={counter_disc}")

    # Acceptance test
    should_accept, _ = engine_bal.should_accept_merchant_offer(
        turn=2, max_turns=4, merchant_offered_price=45000.0,
        max_budget=50000.0, merchant_discount_pct=8.0, min_acceptable_discount=6.0
    )
    check("AT-3.3c", should_accept is True)

    # Budget violation rejection
    reject_over_budget, _ = engine_bal.should_accept_merchant_offer(
        turn=2, max_turns=4, merchant_offered_price=55000.0,
        max_budget=50000.0, merchant_discount_pct=10.0, min_acceptable_discount=6.0
    )
    check("AT-3.3d", reject_over_budget is False)

    print("\n=== AT-3.4: AIBuyerAgent procurement selection ===")
    buyer = AIBuyerAgent(persona_key="startup_tech_lead", custom_budget=80000.0)
    target = buyer.select_procurement_target(mock_products)
    check("AT-3.4a", len(target.get("selected_items", [])) >= 1)
    check("AT-3.4b", target["total_list_price"] <= 80000.0)

    print("\n=== AT-3.5: POST /api/a2a/session initializes agent_mode=True ===")
    r = client.post("/api/a2a/session", json={
        "persona_key": "startup_tech_lead",
        "custom_budget": 85000.0,
    })
    check("AT-3.5a", r.status_code == 200)
    sess_data = r.json()
    check("AT-3.5b", sess_data["agent_mode"] is True)
    check("AT-3.5c", "session_key" in sess_data)

    sess_key = sess_data["session_key"]

    print("\n=== AT-3.6: POST /api/a2a/propose enforces discount ceilings ===")
    # Proposal requesting 18% (exceeds 10% catalog ceiling)
    r_prop = client.post("/api/a2a/propose", json={
        "session_key": sess_key,
        "turn": 1,
        "items": [
            {
                "product_id": 1,
                "name": "SonicPods Pro",
                "list_unit_price": 3999.0,
                "requested_discount_percent": 18.0,
                "proposed_unit_price": 3279.18,
            }
        ],
        "proposed_subtotal": 3999.0,
        "proposed_discount_total": 719.82,
        "proposed_final_total": 3279.18,
        "rationale": "Over-aggressive request",
        "buyer_strategy": "aggressive",
    })
    check("AT-3.6a", r_prop.status_code == 200)
    prop_data = r_prop.json()
    check("AT-3.6b", prop_data["status"] == "counter_offered")
    check("AT-3.6c", prop_data["offered_discount_percent"] <= 15.0 and prop_data["offered_discount_percent"] < 18.0, f"offered={prop_data['offered_discount_percent']}%")
    check("AT-3.6d", prop_data["policy_checks"]["margin_floor_preserved"] is True)

    print("\n=== AT-3.7: POST /api/a2a/propose rejects out-of-stock product ===")
    r_oos = client.post("/api/a2a/propose", json={
        "session_key": sess_key,
        "turn": 1,
        "items": [
            {
                "product_id": 22,
                "name": "ArcLight LED Desk Lamp",
                "list_unit_price": 2499.0,
                "requested_discount_percent": 5.0,
                "proposed_unit_price": 2374.05,
            }
        ],
        "proposed_subtotal": 2499.0,
        "proposed_discount_total": 124.95,
        "proposed_final_total": 2374.05,
        "rationale": "Buying OOS product",
        "buyer_strategy": "balanced",
    })
    check("AT-3.7a", r_oos.status_code == 200)
    oos_data = r_oos.json()
    check("AT-3.7b", oos_data["status"] == "rejected")
    check("AT-3.7c", oos_data["policy_checks"]["in_stock"] is False)

    print("\n=== AT-3.8: POST /api/a2a/execute creates verified order ===")
    r_exec = client.post("/api/a2a/execute", json={
        "session_key": sess_key,
        "items": [
            {
                "product_id": 1,
                "quantity": 1,
                "offered_discount_percent": 10.0,
                "offered_unit_price": 3599.0,
            }
        ],
        "buyer_persona": "Startup Tech Lead",
        "final_amount_inr": 3599.0,
    })
    check("AT-3.8a", r_exec.status_code == 200)
    exec_data = r_exec.json()
    check("AT-3.8b", exec_data["status"] == "paid")
    check("AT-3.8c", exec_data["amount_inr"] == 3599.0)
    check("AT-3.8d", "razorpay_order_id" in exec_data)
    check("AT-3.8e", "order_id" in exec_data)

    order_id = exec_data["order_id"]
    rzp_order_id = exec_data["razorpay_order_id"]

    print("\n=== AT-3.9: POST /api/a2a/simulate runs autonomous multi-turn ===")
    r_sim = client.post("/api/a2a/simulate", json={
        "persona_key": "startup_tech_lead",
        "custom_budget": 85000.0,
        "max_turns": 4,
    })
    check("AT-3.9a", r_sim.status_code == 200)
    sim_data = r_sim.json()
    check("AT-3.9b", sim_data["deal_settled"] is True)
    check("AT-3.9c", len(sim_data["transcript"]) >= 1)
    check("AT-3.9d", sim_data["settlement_contract"] is not None)
    check("AT-3.9e", sim_data["executed_order"] is not None)

    print("\n=== AT-3.10: GET /api/conversation/orders/{id} Order Confirmation ===")
    # Query by DB integer ID
    r_ord = client.get(f"/api/conversation/orders/{order_id}")
    check("AT-3.10a", r_ord.status_code == 200)
    ord_data = r_ord.json()
    check("AT-3.10b", ord_data["order_id"] == order_id)
    check("AT-3.10c", ord_data["signature_verified"] is True)
    check("AT-3.10d", len(ord_data["delivery"]["steps"]) == 4)
    check("AT-3.10e", ord_data["delivery"]["steps"][0]["name"] == "Order Placed")
    check("AT-3.10f", ord_data["delivery"]["steps"][1]["name"] == "Payment Verified")
    check("AT-3.10g", "estimated_delivery_date" in ord_data["delivery"])
    check("AT-3.10h", len(ord_data["items"]) >= 1)

    # Query by Razorpay Order ID string
    r_rzp = client.get(f"/api/conversation/orders/{rzp_order_id}")
    check("AT-3.10i", r_rzp.status_code == 200)
    check("AT-3.10j", r_rzp.json()["razorpay_order_id"] == rzp_order_id)

    print("\n=== AT-3.11: AuditLog completeness ===")
    db = SessionLocal()
    audit_events = db.query(AuditLog).filter(
        AuditLog.event_type.like("A2A_%")
    ).all()
    event_types = {e.event_type for e in audit_events}
    check("AT-3.11a", "A2A_SESSION_INITIALIZED" in event_types)
    check("AT-3.11b", "A2A_SETTLEMENT_EXECUTED" in event_types)
    db.close()

    print(f"\n=== Summary: Passed {PASS_COUNT}/{TOTAL_COUNT} ===")


if __name__ == "__main__":
    run_tests()
