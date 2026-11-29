"""
Autonomous Growth Trigger Detector — Phase 4 Growth Intelligence.
Identifies high-value proactive commercial triggers beyond simple cart abandonment:
  1. POST_PURCHASE_CROSS_SELL: Recommends compatible high-margin accessories post-purchase.
  2. HIGH_MARGIN_UPSELL: Suggests higher-margin premium alternatives.
  3. INVENTORY_LIQUIDATION_BOOST: Pairs overstocked slow-movers into dynamic bundle deals.
  4. MARGIN_PRESERVATION_INTERCEPT: Flags low-ticket carts to prevent negative-ROI discount waste.
"""

from typing import List, Dict, Any, Optional
import json
from datetime import datetime, timedelta
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.db.models import Customer, Cart, CartItem, Product, PurchaseHistory, Opportunity, AuditLog
from backend.growth.cohort_engine import CohortEngine
from backend.growth.inventory_yield import InventoryYieldEngine


class GrowthOpportunity(BaseModel):
    trigger_type: str  # POST_PURCHASE_CROSS_SELL | HIGH_MARGIN_UPSELL | INVENTORY_LIQUIDATION | MARGIN_PRESERVATION
    customer_id: int
    customer_name: str
    target_product_id: Optional[int]
    target_product_name: Optional[str]
    recommended_product_id: Optional[int]
    recommended_product_name: Optional[str]
    title: str
    description: str
    projected_revenue_inr: float
    projected_margin_inr: float
    recommended_action: str
    metadata: Dict[str, Any] = {}


class GrowthTriggerDetector:
    """Scans catalog and customer data to surface high-ROI commercial growth triggers."""

    def __init__(self, db: Session):
        self.db = db
        self.cohort_engine = CohortEngine(db)
        self.yield_engine = InventoryYieldEngine(db)

    def scan_all_triggers(self) -> List[GrowthOpportunity]:
        opportunities: List[GrowthOpportunity] = []

        # 1. Post-Purchase Cross-Sell Triggers
        # Customers who have purchase history or recent active cart
        customers = self.db.query(Customer).filter(Customer.opted_out == False).all()
        for cust in customers:
            # Check cart or purchase history
            cart = self.db.query(Cart).filter(Cart.customer_id == cust.id).order_by(Cart.created_at.desc()).first()
            if cart:
                items = self.db.query(CartItem).filter(CartItem.cart_id == cart.id).all()
                for it in items:
                    prod = self.db.query(Product).filter(Product.id == it.product_id).first()
                    if prod and prod.compatible_with_json:
                        try:
                            comp_ids = json.loads(prod.compatible_with_json)
                            for cid in comp_ids:
                                comp_prod = self.db.query(Product).filter(Product.id == cid, Product.inventory_count > 5).first()
                                if comp_prod:
                                    opportunities.append(GrowthOpportunity(
                                        trigger_type="POST_PURCHASE_CROSS_SELL",
                                        customer_id=cust.id,
                                        customer_name=cust.name,
                                        target_product_id=prod.id,
                                        target_product_name=prod.name,
                                        recommended_product_id=comp_prod.id,
                                        recommended_product_name=comp_prod.name,
                                        title=f"Cross-Sell: {comp_prod.name} for {cust.name}",
                                        description=(
                                            f"Customer showed interest in {prod.name}. Recommend compatible "
                                            f"{comp_prod.name} (₹{int(comp_prod.price):,}) with {int(comp_prod.margin_percent)}% margin."
                                        ),
                                        projected_revenue_inr=comp_prod.price,
                                        projected_margin_inr=round(comp_prod.price * (comp_prod.margin_percent / 100.0), 2),
                                        recommended_action="BUNDLE_CROSS_SELL",
                                        metadata={"compatibility": True, "anchor_product": prod.name},
                                    ))
                                    break
                        except Exception:
                            pass

        # 2. Margin Preservation Intercepts
        # Low-ticket carts (< ₹1,000) where discounts yield negative ROI
        low_carts = self.db.query(Cart).filter(Cart.total_value < 1000.0, Cart.abandoned_at.isnot(None)).all()
        for lc in low_carts:
            c_user = self.db.query(Customer).filter(Customer.id == lc.customer_id).first()
            if c_user:
                opportunities.append(GrowthOpportunity(
                    trigger_type="MARGIN_PRESERVATION",
                    customer_id=c_user.id,
                    customer_name=c_user.name,
                    target_product_id=None,
                    target_product_name=None,
                    recommended_product_id=None,
                    recommended_product_name=None,
                    title=f"Margin Intercept: {c_user.name} (₹{int(lc.total_value):,})",
                    description=(
                        f"Cart value ₹{int(lc.total_value):,} is too low for promotional discounting. "
                        f"Any discount + notification friction produces negative incremental profit. "
                        f"DO_NOTHING is mathematically optimal."
                    ),
                    projected_revenue_inr=lc.total_value,
                    projected_margin_inr=round(lc.total_value * 0.40, 2),
                    recommended_action="DO_NOTHING",
                    metadata={"cart_id": lc.id, "cart_value": lc.total_value},
                ))

        # 3. Inventory Liquidation Boosts
        # Overstocked items paired with active customer carts
        slow_movers = (
            self.db.query(Product)
            .filter(Product.inventory_count > 35, Product.price < 3000.0)
            .all()
        )
        for sm in slow_movers:
            # Pair with active regular customer
            target_cust = self.db.query(Customer).filter(Customer.opted_out == False, Customer.segment == "REGULAR").first()
            if target_cust:
                opportunities.append(GrowthOpportunity(
                    trigger_type="INVENTORY_LIQUIDATION",
                    customer_id=target_cust.id,
                    customer_name=target_cust.name,
                    target_product_id=sm.id,
                    target_product_name=sm.name,
                    recommended_product_id=sm.id,
                    recommended_product_name=sm.name,
                    title=f"Clearance Boost: {sm.name} ({sm.inventory_count} units in stock)",
                    description=(
                        f"Excess inventory ({sm.inventory_count} units) tied up in {sm.name}. "
                        f"Liquidate via 15% bundle add-on perk to free merchant working capital."
                    ),
                    projected_revenue_inr=round(sm.price * 0.85, 2),
                    projected_margin_inr=round(sm.price * 0.85 * (sm.margin_percent / 100.0), 2),
                    recommended_action="BUNDLE_CROSS_SELL",
                    metadata={"inventory_count": sm.inventory_count, "unit_price": sm.price},
                ))

        # 4. High-Margin Upsell Triggers
        # Customers with moderate carts who could upgrade to a high-margin peer
        high_margin_stars = (
            self.db.query(Product)
            .filter(Product.margin_percent >= 45.0, Product.inventory_count > 15)
            .all()
        )
        for star in high_margin_stars[:2]:
            vip = self.db.query(Customer).filter(Customer.segment == "VIP").first()
            if vip:
                opportunities.append(GrowthOpportunity(
                    trigger_type="HIGH_MARGIN_UPSELL",
                    customer_id=vip.id,
                    customer_name=vip.name,
                    target_product_id=star.id,
                    target_product_name=star.name,
                    recommended_product_id=star.id,
                    recommended_product_name=star.name,
                    title=f"High-Margin Star Upsell: {star.name} ({int(star.margin_percent)}% Margin)",
                    description=(
                        f"Pitch high-margin star {star.name} (Gross Margin: {int(star.margin_percent)}%). "
                        f"Expected gross profit: ₹{int(star.price * star.margin_percent / 100):,} per unit."
                    ),
                    projected_revenue_inr=star.price,
                    projected_margin_inr=round(star.price * (star.margin_percent / 100.0), 2),
                    recommended_action="VIP_UPSELL",
                    metadata={"margin_percent": star.margin_percent},
                ))

        return opportunities
