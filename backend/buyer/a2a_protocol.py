"""
Phase 3: Agent-to-Agent (A2A) Commerce Protocol
Defines standardized data models, message types, and negotiation schemas
for machine-to-machine e-commerce interactions.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum


class A2AMessageType(str, Enum):
    DISCOVERY_REQUEST   = "discovery_request"
    DISCOVERY_RESPONSE  = "discovery_response"
    PROPOSAL            = "proposal"
    COUNTER_OFFER       = "counter_offer"
    ACCEPT              = "accept"
    REJECT              = "reject"
    SETTLEMENT_REQUEST  = "settlement_request"
    SETTLEMENT_RESPONSE = "settlement_response"


class BuyerStrategy(str, Enum):
    AGGRESSIVE = "aggressive"        # Starts deep, concedes slowly, pushes for bundles
    BALANCED   = "balanced"          # Fair value seeker, moderate concessions
    SPEED      = "speed_procurement" # Fast settlement, accepts standard policy discounts


class ProposedItem(BaseModel):
    product_id: int
    sku: Optional[str] = None
    name: str
    quantity: int = 1
    list_unit_price: float
    requested_discount_percent: float = 0.0
    proposed_unit_price: float


class A2AProposal(BaseModel):
    session_key: str
    turn: int = 1
    items: List[ProposedItem]
    proposed_subtotal: float
    proposed_discount_total: float
    proposed_final_total: float
    rationale: str
    buyer_persona: str = "Enterprise Procurement"
    buyer_strategy: BuyerStrategy = BuyerStrategy.BALANCED
    max_budget: Optional[float] = None
    requested_delivery_days: Optional[int] = None


class MerchantResponseItem(BaseModel):
    product_id: int
    sku: Optional[str] = None
    name: str
    quantity: int = 1
    list_unit_price: float
    offered_discount_percent: float
    offered_unit_price: float
    policy_approved: bool = True
    margin_preserved: bool = True


class A2AMerchantResponse(BaseModel):
    session_key: str
    turn: int
    status: str  # "accepted" | "counter_offered" | "rejected"
    message_type: A2AMessageType
    items: List[MerchantResponseItem]
    list_subtotal: float
    offered_discount_total: float
    offered_final_total: float
    offered_discount_percent: float
    merchant_notes: str
    policy_checks: Dict[str, Any] = Field(default_factory=dict)
    can_execute: bool = False
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")


class A2ASettlementContract(BaseModel):
    session_key: str
    buyer_persona: str
    items: List[MerchantResponseItem]
    original_subtotal: float
    negotiated_discount_total: float
    final_amount_inr: float
    discount_percentage: float
    turns_taken: int
    razorpay_order_id: Optional[str] = None
    order_db_id: Optional[int] = None
    status: str = "agreed"  # "agreed" | "locked" | "executed"
    contract_hash: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
