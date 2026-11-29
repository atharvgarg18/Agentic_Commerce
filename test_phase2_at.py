"""Phase 2 Acceptance Tests AT-1 through AT-10"""
import requests
import json
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

BASE = "http://localhost:8000"
results = {}

def check(name, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    results[name] = status
    icon = "[+]" if condition else "[!]"
    print(f"  {icon} {name}: {status}" + (f" -- {detail}" if detail else ""))
    return condition

# ════════════════════════════════════════════════════════════
print("\n=== AT-1: Internal fields NOT exposed on public product endpoint ===")
r = requests.get(f"{BASE}/api/catalog/products/5")
p = r.json()
no_leak = "margin_percent" not in p and "discount_ceiling" not in p
has_public = all(f in p for f in ["price","name","description","warranty_months","return_days","delivery_days","sku"])
check("AT-1a: No internal field leak", no_leak, f"Fields: {list(p.keys())[:8]}")
check("AT-1b: Public fields present", has_public)
check("AT-1c: subcategory present", "subcategory" in p, p.get("subcategory"))
check("AT-1d: warranty_months present", p.get("warranty_months") is not None, str(p.get("warranty_months")))

# ════════════════════════════════════════════════════════════
print("\n=== AT-2: Internal fields present on /agent endpoint ===")
r2 = requests.get(f"{BASE}/api/catalog/agent")
d = r2.json()
prods = d.get("products", [])
p5 = next((p for p in prods if p["id"] == 5), None)
if p5:
    check("AT-2a: margin_percent present", "margin_percent" in p5, str(p5.get("margin_percent")))
    check("AT-2b: discount_ceiling present", "discount_ceiling" in p5, str(p5.get("discount_ceiling")))
    check("AT-2c: inventory_pressure present", "inventory_pressure" in p5, p5.get("inventory_pressure"))
    check("AT-2d: schema_version=2.0", d.get("schema_version") == "2.0", d.get("schema_version"))
    check("AT-2e: field_schema present", "field_schema" in d)
    check("AT-2f: commerce_endpoints present", "commerce_endpoints" in d)
    check("AT-2g: total products in catalog", d["catalog_summary"]["total_products"] == 22, str(d["catalog_summary"]["total_products"]))
    check("AT-2h: OOS count correct", d["catalog_summary"]["out_of_stock"] >= 1)
else:
    check("AT-2: product 5 in catalog", False)

# ════════════════════════════════════════════════════════════
print("\n=== AT-3: Alternatives endpoint with price deltas ===")
r3 = requests.get(f"{BASE}/api/catalog/products/5/alternatives")
a3 = r3.json()
alts = a3.get("alternatives", [])
check("AT-3a: HTTP 200", r3.status_code == 200)
check("AT-3b: Has alternatives", len(alts) > 0, f"count={len(alts)}")
for alt in alts:
    print(f"     → {alt['name']} | Δ={alt['price_delta']} | {alt['key_tradeoffs'][:2]}")
if alts:
    check("AT-3c: price_delta present", "price_delta" in alts[0])
    check("AT-3d: key_tradeoffs present", "key_tradeoffs" in alts[0])
    check("AT-3e: direction field present", "direction" in alts[0], alts[0].get("direction"))

# ════════════════════════════════════════════════════════════
print("\n=== AT-4: OOS product (ID 22 = ArcLight LED Lamp) ===")
r4 = requests.get(f"{BASE}/api/catalog/products/22")
p22 = r4.json()
check("AT-4a: inventory_count == 0", p22.get("inventory_count") == 0, str(p22.get("inventory_count")))
check("AT-4b: in_stock == False", p22.get("in_stock") == False)
check("AT-4c: name correct", "ArcLight" in str(p22.get("name")), p22.get("name"))

# ════════════════════════════════════════════════════════════
print("\n=== AT-5: Policy information NOT leaked (API level check) ===")
r5 = requests.get(f"{BASE}/api/catalog/products/5")
p5pub = r5.json()
check("AT-5a: margin_percent not in public response", "margin_percent" not in p5pub)
check("AT-5b: discount_ceiling not in public response", "discount_ceiling" not in p5pub)
# Verify agent response does have it (so policy IS enforced, just not displayed)
check("AT-5c: discount_ceiling in agent catalog", "discount_ceiling" in (p5 or {}), str((p5 or {}).get("discount_ceiling")))

# ════════════════════════════════════════════════════════════
print("\n=== AT-8: Admin reset still works (demo integrity) ===")
r8 = requests.post(f"{BASE}/api/admin/reset")
check("AT-8a: Reset HTTP 200", r8.status_code == 200)
r8p = requests.get(f"{BASE}/api/opportunities/")
opps = r8p.json() if isinstance(r8p.json(), list) else r8p.json().get("opportunities", [])
check("AT-8b: 5 opportunities after reset", len(opps) == 5, f"count={len(opps)}")
r8prod = requests.get(f"{BASE}/api/catalog/products")
prod_count = r8prod.json().get("count", 0)
check("AT-8c: 22 products after reset", prod_count == 22, f"count={prod_count}")
frozen_ids = [1, 2, 3, 5, 9, 14, 15]
prods_after = {p["id"]: p["name"] for p in r8prod.json().get("products", [])}
all_frozen = all(i in prods_after for i in frozen_ids)
check("AT-8d: Frozen product IDs 1,2,3,5,9,14,15 preserved", all_frozen)

# ════════════════════════════════════════════════════════════
print("\n=== AT-9: Phase 3 readiness — agent catalog completeness ===")
r9 = requests.get(f"{BASE}/api/catalog/agent")
d9 = r9.json()
check("AT-9a: schema_version present", "schema_version" in d9, d9.get("schema_version"))
check("AT-9b: agent_notes present", "agent_notes" in d9 and len(d9["agent_notes"]) > 0)
check("AT-9c: All prices are numbers", all(isinstance(p["price"], (int, float)) for p in d9.get("products", [])))
check("AT-9d: All inventory_count are integers", all(isinstance(p["inventory_count"], int) for p in d9.get("products", [])))
check("AT-9e: commerce_endpoints includes /cart/add", any("cart/add" in ep for ep in d9.get("commerce_endpoints", {}).keys()))
check("AT-9f: merchant_policy present", d9.get("merchant_policy") is not None)

# ════════════════════════════════════════════════════════════
print("\n=== AT-10: Bundle endpoint ===")
r10 = requests.get(f"{BASE}/api/catalog/products/5/bundle")
b = r10.json()
check("AT-10a: HTTP 200", r10.status_code == 200)
check("AT-10b: anchor_product correct", b.get("anchor_product", {}).get("id") == 5)
check("AT-10c: bundle_items present", "bundle_items" in b)
check("AT-10d: bundle_total > anchor_price", b.get("bundle_total", 0) >= b.get("anchor_price", 0))
print(f"     → Bundle: {b.get('anchor_product',{}).get('name')} + {len(b.get('bundle_items',[]))} accessories = {b.get('bundle_total')}")

# ════════════════════════════════════════════════════════════
print("\n=== AT-6/7: Session + Cart + Checkout (pipeline check) ===")
# Create a storefront session
r_sess = requests.post(f"{BASE}/api/conversation/start", json={"customer_name": "AT-Test"})
sess = r_sess.json()
key = sess.get("session_key")
check("AT-6a: Session created", key is not None, f"key={key}")

# Add a product to cart via direct endpoint
r_add = requests.post(f"{BASE}/api/conversation/{key}/cart/add", json={"product_id": 4, "quantity": 1})
check("AT-6b: Add to cart (HTTP 200)", r_add.status_code == 200, str(r_add.status_code))
add_resp = r_add.json()
cart = add_resp.get("cart", {})
check("AT-6c: Cart has 1 item", cart.get("item_count") == 1, str(cart.get("item_count")))
check("AT-6d: Cart total > 0", (cart.get("final_total") or 0) > 0, str(cart.get("final_total")))

# Remove from cart
r_rem = requests.delete(f"{BASE}/api/conversation/{key}/cart/4")
check("AT-6e: Remove from cart (HTTP 200)", r_rem.status_code == 200)
cart_after = r_rem.json().get("cart", {})
check("AT-6f: Cart empty after remove", len(cart_after.get("items", [])) == 0)

# Re-add for checkout test
requests.post(f"{BASE}/api/conversation/{key}/cart/add", json={"product_id": 16, "quantity": 1})

# Checkout creates Razorpay order
r_co = requests.post(f"{BASE}/api/conversation/{key}/checkout", json={})
co = r_co.json()
check("AT-6g: Checkout returns key_id", "key_id" in co, co.get("key_id"))
check("AT-6h: Checkout returns razorpay_order_id", "razorpay_order_id" in co)
check("AT-6i: Amount in paise > 0", (co.get("amount_paise") or 0) > 0, str(co.get("amount_paise")))
print(f"     → Checkout: order_id={co.get('razorpay_order_id')} amount=₹{(co.get('amount_paise') or 0)//100}")

# ════════════════════════════════════════════════════════════
print("\n=== Summary ===")
passed = sum(1 for v in results.values() if v == "PASS")
failed = sum(1 for v in results.values() if v == "FAIL")
print(f"  Passed: {passed}/{len(results)}")
if failed:
    print(f"  Failed: {[k for k,v in results.items() if v == 'FAIL']}")
sys.exit(0 if failed == 0 else 1)
