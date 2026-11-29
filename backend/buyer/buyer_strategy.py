"""
Phase 3: AI Buyer Negotiation Strategy Engine
Calculates opening bids, concession curves, multi-turn counter-offers,
and deal acceptance thresholds across negotiation rounds.
"""

from typing import Dict, Any, List, Tuple
from backend.buyer.a2a_protocol import BuyerStrategy


class NegotiationStrategyEngine:
    """
    Manages concession trajectories and acceptance boundaries for the AI Buyer.
    """

    def __init__(self, strategy: BuyerStrategy = BuyerStrategy.BALANCED):
        self.strategy = strategy

    def get_initial_requested_discount(self, product_margin: float, discount_ceiling: float) -> float:
        """
        Determines the opening bid discount percentage.
        """
        if self.strategy == BuyerStrategy.AGGRESSIVE:
            # Pushes up to ceiling + 2% (testing merchant leeway/bundle flexibility)
            return min(20.0, round(discount_ceiling + 2.0, 1))
        elif self.strategy == BuyerStrategy.BALANCED:
            # Asks for near ceiling
            return min(15.0, round(discount_ceiling, 1))
        else:  # SPEED
            # Modest opening bid for quick auto-approval
            return min(8.0, round(discount_ceiling * 0.7, 1))

    def calculate_counter_offer(
        self,
        turn: int,
        max_turns: int,
        initial_requested_discount: float,
        merchant_offered_discount: float,
        min_acceptable_discount: float,
    ) -> Tuple[float, str]:
        """
        Computes the next concession round discount based on polynomial concession curves:
        discount(t) = target + (initial - target) * (1 - t/T)^beta
        """
        if merchant_offered_discount >= initial_requested_discount:
            return merchant_offered_discount, "Merchant offer matches or exceeds target — ready to accept."

        # Strategy polynomial power beta:
        # beta > 1: Concedes slowly at first, faster near deadline (boulware/aggressive)
        # beta = 1: Linear concessions (balanced)
        # beta < 1: Concedes quickly (conceder/speed)
        if self.strategy == BuyerStrategy.AGGRESSIVE:
            beta = 2.0
            reserve = min_acceptable_discount
        elif self.strategy == BuyerStrategy.BALANCED:
            beta = 1.0
            reserve = max(3.0, min_acceptable_discount)
        else:  # SPEED
            beta = 0.5
            reserve = max(2.0, min_acceptable_discount * 0.7)

        # Progress ratio [0.0 - 1.0]
        t_ratio = min(1.0, turn / max(1, max_turns))
        decay = (1.0 - t_ratio) ** beta

        next_discount = reserve + (initial_requested_discount - reserve) * decay
        # Ensure we don't ask for less than the merchant already offered
        next_discount = max(next_discount, merchant_offered_discount)
        next_discount = round(next_discount, 1)

        rationale = (
            f"Turn {turn}/{max_turns} [{self.strategy.value.upper()}]: "
            f"Adjusting proposal to {next_discount}% (Merchant offered {merchant_offered_discount}%)."
        )
        return next_discount, rationale

    def should_accept_merchant_offer(
        self,
        turn: int,
        max_turns: int,
        merchant_offered_price: float,
        max_budget: float,
        merchant_discount_pct: float,
        min_acceptable_discount: float,
    ) -> Tuple[bool, str]:
        """
        Evaluates whether the AI Buyer should accept the current merchant offer.
        """
        # Hard constraint: Must be within buyer's max budget
        if max_budget and merchant_offered_price > max_budget:
            return False, f"Offer ₹{merchant_offered_price:,.0f} exceeds max budget limit of ₹{max_budget:,.0f}."

        # Condition 1: Merchant met or exceeded minimum acceptable discount
        if merchant_discount_pct >= min_acceptable_discount:
            return True, f"Offer discount {merchant_discount_pct}% meets buyer target ({min_acceptable_discount}%)."

        # Condition 2: Final round deadline reached and within budget
        if turn >= max_turns:
            if max_budget and merchant_offered_price <= max_budget:
                return True, f"Final round reached. Total ₹{merchant_offered_price:,.0f} is within budget — accepting deal."
            else:
                return False, "Final round reached without reaching agreeable terms within budget."

        # Condition 3: Speed strategy accepts any positive discount within budget
        if self.strategy == BuyerStrategy.SPEED and merchant_discount_pct >= 3.0:
            return True, f"Speed strategy: Accepting verified policy discount of {merchant_discount_pct}%."

        return False, f"Counter-offer required: Offered {merchant_discount_pct}% is below reserve of {min_acceptable_discount}%."
