"""
Product Margin & Inventory Yield Matrix — Phase 4 Growth Intelligence.
Analyzes catalog products along Gross Margin % vs Inventory Velocity/Holding Pressure.
Categorizes products into:
  - STARS: High Margin (>= 40%), High Stock/Demand. Primary growth drivers.
  - CASH_COWS: Moderate Margin (25-39%), High Volume/Holding. Reliable baseline.
  - SLOW_MOVERS: High Stock (> 30 units), Low Velocity / Accessory. Clearance/bundle targets.
  - PROTECTED_MARGIN: High Value, Low Stock (<= 15 units). Margin defense, strictly no heavy discounts.
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel
from sqlalchemy.orm import Session
from backend.db.models import Product


class ProductYieldProfile(BaseModel):
    product_id: int
    sku: Optional[str]
    name: str
    category: str
    price: float
    margin_percent: float
    inventory_count: int
    quadrant: str  # STAR | CASH_COW | SLOW_MOVER | PROTECTED_MARGIN
    unit_profit_inr: float
    total_inventory_value_inr: float
    total_profit_potential_inr: float
    inventory_health: str  # out_of_stock | critical | low | healthy | overstocked
    clearance_candidate: bool
    recommended_growth_action: str


class InventoryYieldEngine:
    """Evaluates catalog yield, margin health, and inventory turnover opportunities."""

    def __init__(self, db: Session):
        self.db = db

    def evaluate_product(self, p: Product) -> ProductYieldProfile:
        price = p.price or 0.0
        margin = p.margin_percent or 35.0
        inv = p.inventory_count or 0
        unit_profit = round(price * (margin / 100.0), 2)
        total_val = round(price * inv, 2)
        total_pot = round(unit_profit * inv, 2)

        # Inventory health
        if inv == 0:
            health = "out_of_stock"
        elif inv <= 5:
            health = "critical"
        elif inv <= 15:
            health = "low"
        elif inv <= 35:
            health = "healthy"
        else:
            health = "overstocked"

        # Quadrant classification
        if inv == 0:
            quadrant = "OUT_OF_STOCK"
            action = "Restock priority; suggest substitutes in shopping conversations."
            clearance = False
        elif margin >= 40.0 and inv >= 20:
            quadrant = "STAR"
            action = "Primary growth driver. Actively feature in A2A deals, chat cross-sells, and basket upsells."
            clearance = False
        elif inv > 35 and price < 3000.0:
            quadrant = "SLOW_MOVER"
            action = "High inventory pressure. Formulate dynamic bundle discounts to accelerate inventory turnover."
            clearance = True
        elif inv <= 15 and price >= 10000.0:
            quadrant = "PROTECTED_MARGIN"
            action = "High unit value, low inventory reserve. Strictly defend full list price; reject heavy discounting."
            clearance = False
        else:
            quadrant = "CASH_COW"
            action = "Stable volume generator. Pair with high-margin accessories to boost blended cart margin."
            clearance = False

        return ProductYieldProfile(
            product_id=p.id,
            sku=p.sku,
            name=p.name,
            category=p.category,
            price=price,
            margin_percent=margin,
            inventory_count=inv,
            quadrant=quadrant,
            unit_profit_inr=unit_profit,
            total_inventory_value_inr=total_val,
            total_profit_potential_inr=total_pot,
            inventory_health=health,
            clearance_candidate=clearance,
            recommended_growth_action=action,
        )

    def evaluate_all(self) -> List[ProductYieldProfile]:
        products = self.db.query(Product).order_by(Product.category, Product.id).all()
        return [self.evaluate_product(p) for p in products]

    def get_matrix_summary(self) -> Dict[str, Any]:
        profiles = self.evaluate_all()
        quadrants: Dict[str, List[Dict[str, Any]]] = {
            "STAR": [],
            "CASH_COW": [],
            "SLOW_MOVER": [],
            "PROTECTED_MARGIN": [],
            "OUT_OF_STOCK": [],
        }
        total_inv_val = sum(p.total_inventory_value_inr for p in profiles)
        total_pot = sum(p.total_profit_potential_inr for p in profiles)
        clearance_items = [p.dict() for p in profiles if p.clearance_candidate]

        for p in profiles:
            quadrants.get(p.quadrant, quadrants["CASH_COW"]).append(p.dict())

        return {
            "total_products": len(profiles),
            "total_inventory_value_inr": round(total_inv_val, 2),
            "total_gross_profit_potential_inr": round(total_pot, 2),
            "quadrant_counts": {k: len(v) for k, v in quadrants.items()},
            "quadrants": quadrants,
            "clearance_recommendations": clearance_items,
        }
