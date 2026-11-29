"""
Phase 3: AI Buyer Multi-Attribute Evaluator
Ranks products and bundle candidates based on buyer utility, spec alignment,
budget headroom, and merchant negotiation elasticity.
"""

from typing import List, Dict, Any, Optional
import math


class BuyerEvaluator:
    """
    Evaluates catalog products and candidate baskets using a multi-attribute utility function:
    Utility = w_budget * BudgetFit + w_spec * SpecFit + w_margin * Headroom + w_delivery * DeliveryScore
    """

    def __init__(
        self,
        w_budget: float = 0.35,
        w_spec: float = 0.35,
        w_margin: float = 0.15,
        w_delivery: float = 0.15,
    ):
        self.w_budget = w_budget
        self.w_spec = w_spec
        self.w_margin = w_margin
        self.w_delivery = w_delivery

    def evaluate_product(
        self,
        product: Dict[str, Any],
        target_category: Optional[str] = None,
        keywords: Optional[List[str]] = None,
        max_budget: Optional[float] = None,
        required_specs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Calculates a utility score [0.0 - 1.0] for a single product given buyer preferences.
        """
        # Out of stock products cannot be procured
        in_stock = product.get("in_stock", True) and (product.get("inventory_count", 1) > 0)
        if not in_stock:
            return {"product_id": product.get("id"), "utility_score": 0.0, "eligible": False, "reason": "out_of_stock"}

        price = float(product.get("price", 0.0))
        if max_budget and price > max_budget * 1.25:  # Cannot afford even with max discount
            return {"product_id": product.get("id"), "utility_score": 0.0, "eligible": False, "reason": "over_budget"}

        # 1. Budget Fit Score [0.0 - 1.0]
        if max_budget and max_budget > 0:
            if price <= max_budget:
                # Closer to target budget without exceeding is good value
                budget_fit = 1.0 - (0.4 * ((max_budget - price) / max_budget))
            else:
                # Over budget by up to 25% — requires negotiation
                over_ratio = (price - max_budget) / (max_budget * 0.25)
                budget_fit = max(0.1, 1.0 - (0.9 * over_ratio))
        else:
            budget_fit = 0.8  # No budget constraint

        # 2. Spec & Relevance Fit Score [0.0 - 1.0]
        spec_score = 0.5
        matches = 0
        total_criteria = 0

        p_name = (product.get("name") or "").lower()
        p_desc = (product.get("description") or "").lower()
        p_cat = (product.get("category") or "").lower()
        p_tags = [t.lower() for t in (product.get("tags") or [])]
        specs = product.get("specifications") or {}

        if target_category:
            total_criteria += 2
            if target_category.lower() in p_cat:
                matches += 2

        if keywords:
            for kw in keywords:
                total_criteria += 1
                kw_low = kw.lower()
                if kw_low in p_name or kw_low in p_desc or any(kw_low in t for t in p_tags):
                    matches += 1

        if required_specs:
            for req_key, req_val in required_specs.items():
                total_criteria += 1
                for s_key, s_val in specs.items():
                    if req_key.lower() in s_key.lower():
                        if str(req_val).lower() in str(s_val).lower():
                            matches += 1
                            break

        if total_criteria > 0:
            spec_score = matches / total_criteria
        else:
            spec_score = 0.7

        # 3. Negotiation Margin Headroom Score [0.0 - 1.0]
        # Higher margin / discount ceiling provides more leverage to negotiate savings
        discount_ceiling = float(product.get("discount_ceiling", 10.0))
        margin_percent = float(product.get("margin_percent", 20.0))
        headroom_score = min(1.0, (discount_ceiling / 20.0) * 0.5 + (margin_percent / 40.0) * 0.5)

        # 4. Delivery Speed Score [0.0 - 1.0]
        delivery_days = int(product.get("delivery_days", 3) or 3)
        delivery_score = max(0.2, 1.0 - (delivery_days / 10.0))

        # Composite Utility
        utility = (
            self.w_budget * budget_fit +
            self.w_spec * spec_score +
            self.w_margin * headroom_score +
            self.w_delivery * delivery_score
        )
        utility = round(max(0.0, min(1.0, utility)), 4)

        return {
            "product_id": product.get("id"),
            "sku": product.get("sku"),
            "name": product.get("name"),
            "price": price,
            "utility_score": utility,
            "eligible": True,
            "breakdown": {
                "budget_fit": round(budget_fit, 3),
                "spec_fit": round(spec_score, 3),
                "negotiation_headroom": round(headroom_score, 3),
                "delivery_speed": round(delivery_score, 3),
            },
            "discount_ceiling": discount_ceiling,
            "margin_percent": margin_percent,
        }

    def rank_catalog(
        self,
        products: List[Dict[str, Any]],
        target_category: Optional[str] = None,
        keywords: Optional[List[str]] = None,
        max_budget: Optional[float] = None,
        required_specs: Optional[Dict[str, Any]] = None,
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Evaluates and ranks all in-stock products in the catalog.
        """
        results = []
        for p in products:
            ev = self.evaluate_product(
                product=p,
                target_category=target_category,
                keywords=keywords,
                max_budget=max_budget,
                required_specs=required_specs,
            )
            if ev.get("eligible"):
                results.append(ev)

        results.sort(key=lambda x: x["utility_score"], reverse=True)
        return results[:top_k]

    def find_best_bundle(
        self,
        products: List[Dict[str, Any]],
        anchor_product_id: int,
        max_budget: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Finds compatible accessories/cross-sells to create a high-utility bundle under max_budget.
        """
        anchor = next((p for p in products if p.get("id") == anchor_product_id), None)
        if not anchor:
            return {"bundle_items": [], "total_price": 0.0}

        compatible_ids = anchor.get("compatible_with", [])
        if not compatible_ids:
            return {"bundle_items": [anchor], "total_price": float(anchor.get("price", 0.0))}

        bundle = [anchor]
        current_total = float(anchor.get("price", 0.0))

        # Rank compatible products by margin and utility
        comp_prods = [p for p in products if p.get("id") in compatible_ids and p.get("in_stock", True)]
        comp_prods.sort(key=lambda p: (float(p.get("discount_ceiling", 0.0)), -float(p.get("price", 0.0))), reverse=True)

        for cp in comp_prods:
            p_price = float(cp.get("price", 0.0))
            if max_budget is None or (current_total + p_price) <= max_budget:
                bundle.append(cp)
                current_total += p_price

        return {
            "bundle_items": bundle,
            "anchor_product": anchor,
            "total_list_price": current_total,
            "item_count": len(bundle),
        }
