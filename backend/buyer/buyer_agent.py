"""
Phase 3: Autonomous AI Buyer Agent
Coordinates discovery, utility evaluation, multi-turn negotiation,
and programmatic settlement with the Merchant Commerce Engine.
"""

from typing import Dict, Any, List, Optional
import uuid, json, hashlib
from datetime import datetime

from backend.buyer.a2a_protocol import (
    A2AMessageType, BuyerStrategy, ProposedItem, A2AProposal,
    A2AMerchantResponse, A2ASettlementContract, MerchantResponseItem
)
from backend.buyer.buyer_evaluator import BuyerEvaluator
from backend.buyer.buyer_strategy import NegotiationStrategyEngine


PRESET_PERSONAS = {
    "startup_tech_lead": {
        "name": "Startup Tech Lead",
        "role": "Engineering Procurement",
        "default_budget": 85000,
        "strategy": BuyerStrategy.BALANCED,
        "target_category": "Laptops",
        "keywords": ["laptop", "programming", "ram", "probook"],
        "min_discount_target": 7.0,
        "description": "Seeks reliable high-performance developer hardware with good warranty and fair discount.",
    },
    "budget_student": {
        "name": "Budget Student",
        "role": "Individual Consumer",
        "default_budget": 5000,
        "strategy": BuyerStrategy.AGGRESSIVE,
        "target_category": "Audio",
        "keywords": ["earbuds", "audio", "wireless", "bass"],
        "min_discount_target": 10.0,
        "description": "Price-sensitive student seeking maximum possible savings and bundle discounts.",
    },
    "enterprise_procurement": {
        "name": "Enterprise IT Procurement",
        "role": "Corporate Buyer",
        "default_budget": 120000,
        "strategy": BuyerStrategy.BALANCED,
        "target_category": "Laptops",
        "keywords": ["workstation", "monitor", "developer", "peripherals"],
        "min_discount_target": 8.0,
        "description": "Bulk-ready corporate buyer seeking workstation gear with fast delivery and high reliability.",
    },
    "speed_shopper": {
        "name": "Expedited Buyer",
        "role": "Urgent Equipment Purchase",
        "default_budget": 45000,
        "strategy": BuyerStrategy.SPEED,
        "target_category": "Audio",
        "keywords": ["headphones", "anc", "fast delivery"],
        "min_discount_target": 4.0,
        "description": "Urgent timeline buyer who prioritizes rapid settlement and fast shipping over deep negotiation.",
    },
}

import re

def parse_user_procurement_prompt(user_text: str) -> Dict[str, Any]:
    """
    Extracts procurement constraints (budget, target category, keywords, strategy)
    from a user's natural language request.
    """
    text = user_text.lower().strip()

    # 1. Budget extraction
    budget = None
    k_match = re.search(r'(?:under|budget|below|max|within|less than|around)?\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(?:k|thousand)\b', text)
    if k_match:
        val_str = k_match.group(1).replace(',', '')
        budget = float(val_str) * 1000
    else:
        lakh_match = re.search(r'(?:under|budget|below|max|within|less than|around)?\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(?:lakh|lac)\b', text)
        if lakh_match:
            val_str = lakh_match.group(1).replace(',', '')
            budget = float(val_str) * 100000
        else:
            num_match = re.search(r'(?:under|budget|below|max|within|less than|for|around)?\s*(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)', text)
            if not num_match:
                num_match = re.search(r'(?:under|budget|below|max|within|less than|for|around)\s*([\d,]+(?:\.\d+)?)', text)
            if not num_match:
                num_match = re.search(r'\b(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{4,7})\b', text)
            if num_match:
                val_str = num_match.group(1).replace(',', '')
                try:
                    budget = float(val_str)
                except ValueError:
                    pass

    # 2. Category & keyword extraction
    category = None
    if any(w in text for w in ["laptop", "computer", "probook", "notebook", "thinkstation", "workstation", "pc"]):
        category = "Laptops"
    elif any(w in text for w in ["earbud", "earbuds", "headphone", "headphones", "audio", "earphone", "sonicpods", "sound", "bass"]):
        category = "Audio"
    elif any(w in text for w in ["mouse", "keyboard", "dock", "charger", "cable"]):
        category = "Accessories"
    elif any(w in text for w in ["watch", "smartwatch", "fitness", "band"]):
        category = "Wearables"

    keywords = []
    candidates = [
        "laptop", "earbuds", "headphones", "mouse", "keyboard", "smartwatch",
        "probook", "sonicpods", "thinkstation", "programming", "coding", "gaming",
        "student", "developer", "battery", "anc", "wireless", "bluetooth", "noise",
        "bass", "16gb", "32gb", "8gb", "ssd", "display", "fast"
    ]
    for c in candidates:
        if c in text:
            keywords.append(c)

    # 3. Strategy extraction
    if any(w in text for w in ["best deal", "best discount", "maximum discount", "max discount", "bargain", "cheapest", "lowest", "negotiate hard", "deep discount", "discount", "negotiate"]):
        strategy = BuyerStrategy.AGGRESSIVE
        min_disc = 8.0
    elif any(w in text for w in ["urgent", "fast delivery", "quick", "asap", "immediate", "speed"]):
        strategy = BuyerStrategy.SPEED
        min_disc = 4.0
    else:
        strategy = BuyerStrategy.BALANCED
        min_disc = 6.0

    return {
        "budget": budget or 75000.0,
        "target_category": category,
        "keywords": keywords,
        "strategy": strategy,
        "min_discount_target": min_disc,
        "raw_prompt": user_text,
    }


class AIBuyerAgent:
    """
    Autonomous AI Buyer Agent that interacts with the Merchant Commerce Engine
    via the standardized A2A protocol.
    """

    def __init__(
        self,
        persona_key: Optional[str] = "startup_tech_lead",
        custom_budget: Optional[float] = None,
        custom_strategy: Optional[BuyerStrategy] = None,
        max_turns: int = 4,
        parsed_mission: Optional[Dict[str, Any]] = None,
    ):
        if parsed_mission:
            self.persona_name = "Personal AI Buyer"
            self.persona_role = "Autonomous Consumer Agent"
            self.target_category = parsed_mission.get("target_category")
            self.keywords = parsed_mission.get("keywords", [])
            self.min_discount_target = parsed_mission.get("min_discount_target", 6.0)
            self.budget = float(custom_budget or parsed_mission.get("budget", 75000.0))
            self.strategy = custom_strategy or parsed_mission.get("strategy", BuyerStrategy.BALANCED)
        else:
            preset = PRESET_PERSONAS.get(persona_key or "startup_tech_lead", PRESET_PERSONAS["startup_tech_lead"])
            self.persona_name = preset["name"]
            self.persona_role = preset["role"]
            self.target_category = preset.get("target_category")
            self.keywords = preset.get("keywords", [])
            self.min_discount_target = preset.get("min_discount_target", 6.0)
            self.budget = float(custom_budget or preset["default_budget"])
            self.strategy = custom_strategy or preset["strategy"]

        self.max_turns = max_turns
        self.evaluator = BuyerEvaluator()
        self.strategy_engine = NegotiationStrategyEngine(strategy=self.strategy)

    def select_procurement_target(self, catalog_products: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Evaluates catalog and selects the optimal single item or bundle.
        """
        ranked = self.evaluator.rank_catalog(
            products=catalog_products,
            target_category=self.target_category,
            keywords=self.keywords,
            max_budget=self.budget,
            top_k=3,
        )

        if not ranked:
            # Fallback to any eligible in-stock item
            in_stock = [p for p in catalog_products if p.get("in_stock", True)]
            if in_stock:
                top_p = in_stock[0]
                return {
                    "selected_items": [top_p],
                    "total_list_price": float(top_p.get("price", 0.0)),
                    "rationale": "Fallback selection due to tight constraints.",
                }
            return {"selected_items": [], "total_list_price": 0.0, "rationale": "No products available."}

        top_match = ranked[0]
        p_id = top_match["product_id"]
        chosen_product = next((p for p in catalog_products if p.get("id") == p_id), None)

        # Check if bundle with accessories fits budget
        bundle_res = self.evaluator.find_best_bundle(
            products=catalog_products,
            anchor_product_id=p_id,
            max_budget=self.budget,
        )

        if len(bundle_res.get("bundle_items", [])) > 1 and bundle_res["total_list_price"] <= self.budget:
            return {
                "selected_items": bundle_res["bundle_items"],
                "total_list_price": bundle_res["total_list_price"],
                "rationale": f"Selected {chosen_product.get('name')} bundled with {len(bundle_res['bundle_items'])-1} compatible accessory items within ₹{self.budget:,.0f} budget.",
                "top_match": top_match,
                "is_bundle": True,
            }

        return {
            "selected_items": [chosen_product],
            "total_list_price": float(chosen_product.get("price", 0.0)),
            "rationale": f"Selected highest utility product: {chosen_product.get('name')} (Score: {top_match['utility_score']:.2f}).",
            "top_match": top_match,
            "is_bundle": False,
        }

    def generate_proposal(
        self,
        session_key: str,
        turn: int,
        selected_items: List[Dict[str, Any]],
        prior_merchant_response: Optional[A2AMerchantResponse] = None,
    ) -> A2AProposal:
        """
        Creates an A2A proposal for turn `turn`.
        """
        list_subtotal = sum(float(p.get("price", 0.0)) for p in selected_items)
        avg_margin = sum(float(p.get("margin_percent", 20.0)) for p in selected_items) / max(1, len(selected_items))
        avg_ceiling = sum(float(p.get("discount_ceiling", 10.0)) for p in selected_items) / max(1, len(selected_items))

        if turn == 1 or prior_merchant_response is None:
            # Opening bid
            discount_pct = self.strategy_engine.get_initial_requested_discount(
                product_margin=avg_margin,
                discount_ceiling=avg_ceiling,
            )
            rationale = (
                f"Opening procurement proposal from {self.persona_name}: "
                f"Requesting {discount_pct}% volume discount on {len(selected_items)} item(s) "
                f"under {self.strategy.value.upper()} strategy."
            )
        else:
            # Concession calculation
            prev_offered = prior_merchant_response.offered_discount_percent
            initial_req = self.strategy_engine.get_initial_requested_discount(avg_margin, avg_ceiling)
            discount_pct, rationale = self.strategy_engine.calculate_counter_offer(
                turn=turn,
                max_turns=self.max_turns,
                initial_requested_discount=initial_req,
                merchant_offered_discount=prev_offered,
                min_acceptable_discount=self.min_discount_target,
            )

        proposed_items: List[ProposedItem] = []
        for p in selected_items:
            unit_p = float(p.get("price", 0.0))
            item_disc = round(unit_p * (discount_pct / 100.0), 2)
            final_p = round(unit_p - item_disc, 2)
            proposed_items.append(ProposedItem(
                product_id=p.get("id"),
                sku=p.get("sku"),
                name=p.get("name"),
                quantity=1,
                list_unit_price=unit_p,
                requested_discount_percent=discount_pct,
                proposed_unit_price=final_p,
            ))

        total_discount = sum(round(pi.list_unit_price * (discount_pct / 100.0), 2) for pi in proposed_items)
        final_total = round(list_subtotal - total_discount, 2)

        return A2AProposal(
            session_key=session_key,
            turn=turn,
            items=proposed_items,
            proposed_subtotal=list_subtotal,
            proposed_discount_total=total_discount,
            proposed_final_total=final_total,
            rationale=rationale,
            buyer_persona=self.persona_name,
            buyer_strategy=self.strategy,
            max_budget=self.budget,
        )

    def evaluate_merchant_response(
        self,
        turn: int,
        merchant_response: A2AMerchantResponse,
    ) -> Dict[str, Any]:
        """
        Determines whether the Buyer accepts the merchant's counter-offer or needs another turn.
        """
        if merchant_response.status == "accepted":
            return {
                "decision": "accept",
                "reason": "Merchant accepted buyer proposal in full.",
            }

        if merchant_response.status == "rejected":
            return {
                "decision": "walk_away",
                "reason": "Merchant rejected proposal with hard block: " + merchant_response.merchant_notes,
            }

        # Status is counter_offered
        accepted, reason = self.strategy_engine.should_accept_merchant_offer(
            turn=turn,
            max_turns=self.max_turns,
            merchant_offered_price=merchant_response.offered_final_total,
            max_budget=self.budget,
            merchant_discount_pct=merchant_response.offered_discount_percent,
            min_acceptable_discount=self.min_discount_target,
        )

        return {
            "decision": "accept" if accepted else ("counter" if turn < self.max_turns else "walk_away"),
            "reason": reason,
        }
