"""
Automated Test for Conversational AI Personal Buyer with Live Razorpay Checkout
Verifies:
  1. Natural language procurement parsing (budget, category, keywords, strategy)
  2. POST /api/a2a/chat returns conversational reply, items, and Razorpay order payload
  3. Razorpay order signature generation & verification via POST /verify-payment
  4. Order Confirmation page data retrieval via GET /api/conversation/orders/{id}
"""

import sys, os, hmac, hashlib
from fastapi.testclient import TestClient

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.main import app
from backend.config import settings
from backend.buyer.buyer_agent import parse_user_procurement_prompt, BuyerStrategy

client = TestClient(app)

def run():
    print("=== 1. Test Prompt Parser ===")
    p1 = parse_user_procurement_prompt("I need a laptop for programming with 16GB RAM under 75k, negotiate the best discount")
    assert p1["budget"] == 75000.0, f"Expected 75000, got {p1['budget']}"
    assert p1["target_category"] == "Laptops", f"Expected Laptops, got {p1['target_category']}"
    assert "laptop" in p1["keywords"]
    assert "programming" in p1["keywords"]
    assert p1["strategy"] == BuyerStrategy.AGGRESSIVE
    print("  [+] p1 (laptop under 75k aggressive): PASS")

    p2 = parse_user_procurement_prompt("Find me wireless earbuds with bass under rs 4000")
    assert p2["budget"] == 4000.0, f"Expected 4000, got {p2['budget']}"
    assert p2["target_category"] == "Audio"
    assert "earbuds" in p2["keywords"]
    print("  [+] p2 (earbuds under 4000): PASS")

    p3 = parse_user_procurement_prompt("Urgent purchase: noise cancelling headphones under 1.2 lakh fast delivery")
    assert p3["budget"] == 120000.0, f"Expected 120000, got {p3['budget']}"
    assert p3["strategy"] == BuyerStrategy.SPEED
    print("  [+] p3 (headphones under 1.2 lakh speed): PASS")

    print("\n=== 2. Test POST /api/a2a/chat Conversational Flow ===")
    r_chat = client.post("/api/a2a/chat", json={
        "message": "I need a laptop for coding with 16GB RAM under ₹75,000, negotiate the best deal",
        "customer_name": "Dev User",
        "customer_email": "dev@test.io",
    })
    assert r_chat.status_code == 200, f"Status: {r_chat.status_code}, Body: {r_chat.text}"
    chat_data = r_chat.json()
    assert chat_data["deal_found"] is True
    assert "reply" in chat_data
    assert "items" in chat_data and len(chat_data["items"]) >= 1
    assert "razorpay" in chat_data
    assert "session_key" in chat_data

    session_key = chat_data["session_key"]
    rzp = chat_data["razorpay"]
    order_id = rzp["order_db_id"]
    rzp_order_id = rzp["razorpay_order_id"]
    amount_inr = rzp["amount_inr"]

    print(f"  [+] Chat response: Deal found={chat_data['deal_found']}, Items={len(chat_data['items'])}, Order={rzp_order_id}")
    print(f"  [+] Negotiated Savings: {chat_data['negotiation_summary']['discount_percentage']}% (Total: INR {amount_inr})")

    print("\n=== 3. Test Razorpay Payment Verification ===")
    # Generate valid test payment ID & HMAC signature
    test_payment_id = "pay_test_a2a_001"
    msg_str = f"{rzp_order_id}|{test_payment_id}"
    sig = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode(),
        msg_str.encode(),
        hashlib.sha256,
    ).hexdigest()

    r_verify = client.post(f"/api/conversation/{session_key}/verify-payment", json={
        "razorpay_order_id": rzp_order_id,
        "razorpay_payment_id": test_payment_id,
        "razorpay_signature": sig,
    })
    assert r_verify.status_code == 200, f"Verify status: {r_verify.status_code}, Body: {r_verify.text}"
    verify_data = r_verify.json()
    assert verify_data["success"] is True
    assert verify_data["payment_id"] == test_payment_id
    print(f"  [+] Payment verified server-side with HMAC: PASS -- payment_id={test_payment_id}")

    print("\n=== 4. Test GET /api/conversation/orders/{id} for Order Confirmation Page ===")
    r_order = client.get(f"/api/conversation/orders/{order_id}")
    assert r_order.status_code == 200, f"Order status: {r_order.status_code}"
    ord_data = r_order.json()
    assert ord_data["status"] == "paid"
    assert ord_data["signature_verified"] is True
    assert ord_data["razorpay_payment_id"] == test_payment_id
    assert "delivery" in ord_data
    assert "estimated_delivery_date" in ord_data["delivery"]
    assert len(ord_data["delivery"]["steps"]) == 4
    assert ord_data["delivery"]["steps"][1]["status"] == "completed"
    print(f"  [+] Order Confirmation retrieved: ETA={ord_data['delivery']['estimated_delivery_date']}, Status={ord_data['status']}")

    print("\n=== ALL A2A CHAT + RAZORPAY VERIFICATION TESTS PASSED (4/4) ===")

if __name__ == "__main__":
    run()
