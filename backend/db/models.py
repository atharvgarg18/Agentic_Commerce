from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import DeclarativeBase, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# ── Existing tables (unchanged) ────────────────────────────────────────────────

class Customer(Base):
    __tablename__ = "customer"
    id             = mapped_column(Integer, primary_key=True)
    name           = mapped_column(String)
    email          = mapped_column(String)
    phone          = mapped_column(String)
    opted_out      = mapped_column(Boolean, default=False)
    segment        = mapped_column(String)
    last_active_at = mapped_column(DateTime, default=datetime.utcnow)
    created_at     = mapped_column(DateTime, default=datetime.utcnow)


class Product(Base):
    """
    Structured product model.
    Phase 1: adds rich fields for conversational reasoning.
    Phase 2: these same fields are exposed through the agent-readable catalog API.
    Phase 3: the AI Buyer queries this exact schema.
    """
    __tablename__ = "product"
    id              = mapped_column(Integer, primary_key=True)
    name            = mapped_column(String)
    brand           = mapped_column(String, nullable=True)
    category        = mapped_column(String)
    price           = mapped_column(Float)
    inventory_count = mapped_column(Integer)

    # Rich fields added in Phase 1 (safe ALTER TABLE additions)
    description          = mapped_column(Text, nullable=True)          # Human+agent readable summary
    attributes_json      = mapped_column(Text, nullable=True)          # {"ram":"16GB","battery":"12h",...}
    compatible_with_json = mapped_column(Text, nullable=True)          # [product_id, ...] for cross-sell
    tags_json            = mapped_column(Text, nullable=True)          # ["programming","student","portable"]
    margin_percent       = mapped_column(Float, nullable=True)         # Gross margin — INTERNAL: never expose to customers
    discount_ceiling     = mapped_column(Float, nullable=True)         # Max discount % — INTERNAL: never expose to customers
    image_url            = mapped_column(String, nullable=True)        # Optional product image

    # Phase 2 — Agent-readable catalog fields (all nullable, safe additions)
    subcategory          = mapped_column(String, nullable=True)        # e.g. "True Wireless", "Ultrabook", "Flagship"
    use_cases_json       = mapped_column(Text, nullable=True)          # ["programming","travel","content-creation"]
    substitute_ids_json  = mapped_column(Text, nullable=True)          # [product_id, ...] direct substitutes/alternatives
    warranty_months      = mapped_column(Integer, nullable=True)       # 12, 24, 36
    return_days          = mapped_column(Integer, nullable=True)       # 0, 7, 30 — return window
    delivery_days        = mapped_column(Integer, nullable=True)       # estimated delivery in business days
    sku                  = mapped_column(String, nullable=True)        # e.g. "SPP-001" — for Phase 3 AI Buyer


class Cart(Base):
    __tablename__ = "cart"
    id          = mapped_column(Integer, primary_key=True)
    customer_id = mapped_column(Integer, ForeignKey("customer.id"))
    status      = mapped_column(String)
    total_value = mapped_column(Float)
    created_at  = mapped_column(DateTime, default=datetime.utcnow)
    abandoned_at = mapped_column(DateTime, nullable=True)


class CartItem(Base):
    __tablename__ = "cart_item"
    id         = mapped_column(Integer, primary_key=True)
    cart_id    = mapped_column(Integer, ForeignKey("cart.id"))
    product_id = mapped_column(Integer, ForeignKey("product.id"))
    quantity   = mapped_column(Integer)
    unit_price = mapped_column(Float)


class PurchaseHistory(Base):
    __tablename__ = "purchase_history"
    id           = mapped_column(Integer, primary_key=True)
    customer_id  = mapped_column(Integer, ForeignKey("customer.id"))
    product_id   = mapped_column(Integer, ForeignKey("product.id"))
    purchased_at = mapped_column(DateTime, default=datetime.utcnow)
    amount       = mapped_column(Float)


class PreviousAction(Base):
    __tablename__ = "previous_action"
    id          = mapped_column(Integer, primary_key=True)
    customer_id = mapped_column(Integer, ForeignKey("customer.id"))
    action_type = mapped_column(String)
    executed_at = mapped_column(DateTime, default=datetime.utcnow)
    outcome     = mapped_column(String)
    cart_id     = mapped_column(Integer, nullable=True)


class MerchantPolicy(Base):
    __tablename__ = "merchant_policy"
    id                      = mapped_column(Integer, primary_key=True)
    max_discount_percent    = mapped_column(Float)
    auto_approval_limit     = mapped_column(Float)
    campaign_budget         = mapped_column(Float)
    max_actions_per_customer = mapped_column(Integer)
    approval_required_above = mapped_column(Float)


class Opportunity(Base):
    __tablename__ = "opportunity"
    id          = mapped_column(Integer, primary_key=True)
    type        = mapped_column(String)
    customer_id = mapped_column(Integer, ForeignKey("customer.id"))
    cart_id     = mapped_column(Integer, ForeignKey("cart.id"), nullable=True)
    status      = mapped_column(String)
    detected_at = mapped_column(DateTime, default=datetime.utcnow)
    metadata_json = mapped_column(String, nullable=True)


class AgentDecision(Base):
    __tablename__ = "agent_decision"
    id              = mapped_column(Integer, primary_key=True)
    opportunity_id  = mapped_column(Integer, ForeignKey("opportunity.id"))
    proposed_action = mapped_column(String)
    discount_percent = mapped_column(Float, nullable=True)
    confidence      = mapped_column(Float)
    reasoning_json  = mapped_column(String)
    tools_called_json = mapped_column(String)
    created_at      = mapped_column(DateTime, default=datetime.utcnow)
    policy_status   = mapped_column(String)


class PolicyCheck(Base):
    __tablename__ = "policy_check"
    id             = mapped_column(Integer, primary_key=True)
    decision_id    = mapped_column(Integer, ForeignKey("agent_decision.id"))
    rule_name      = mapped_column(String)
    passed         = mapped_column(Boolean)
    proposed_value = mapped_column(String, nullable=True)
    allowed_value  = mapped_column(String, nullable=True)
    message        = mapped_column(String)
    is_hard_block  = mapped_column(Boolean, default=False)
    checked_at     = mapped_column(DateTime, default=datetime.utcnow)


class ActionExecution(Base):
    __tablename__ = "action_execution"
    id               = mapped_column(Integer, primary_key=True)
    decision_id      = mapped_column(Integer, ForeignKey("agent_decision.id"), unique=True)
    status           = mapped_column(String)   # pending_approval/approved/executed/completed/failed/rejected
    razorpay_order_id        = mapped_column(String, nullable=True)
    razorpay_payment_link_id  = mapped_column(String, nullable=True)
    razorpay_payment_link_url = mapped_column(String, nullable=True)
    amount_paise     = mapped_column(Integer, nullable=True)
    razorpay_payment_id  = mapped_column(String, nullable=True)   # pay_xxx
    payment_status       = mapped_column(String, nullable=True)   # pending/paid/failed/cancelled
    payment_verified_at  = mapped_column(DateTime, nullable=True)
    executed_at          = mapped_column(DateTime, nullable=True)
    merchant_approved_at = mapped_column(DateTime, nullable=True)
    merchant_rejected_at = mapped_column(DateTime, nullable=True)
    error_message        = mapped_column(String, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id             = mapped_column(Integer, primary_key=True)
    opportunity_id = mapped_column(Integer, nullable=True)
    session_id     = mapped_column(Integer, nullable=True)    # links to ConversationSession for shop events
    event_type     = mapped_column(String)
    payload_json   = mapped_column(String)
    timestamp      = mapped_column(DateTime, default=datetime.utcnow)


# ── Phase 1 — Conversational Commerce tables ───────────────────────────────────

class ConversationSession(Base):
    """
    One session = one shopping conversation.
    Distinct from the recovery Cart/Opportunity — this is a live shopping session.
    Phase 3: AI Buyer sessions will use this same table with agent_mode=True.
    """
    __tablename__ = "conversation_session"
    id             = mapped_column(Integer, primary_key=True)
    session_key    = mapped_column(String, unique=True, index=True)   # UUID, used in API paths
    customer_name  = mapped_column(String, nullable=True)
    customer_email = mapped_column(String, nullable=True)
    customer_phone = mapped_column(String, nullable=True)
    status         = mapped_column(String, default="active")   # active/checkout/paid/abandoned
    agent_mode     = mapped_column(Boolean, default=False)     # True for AI Buyer (Phase 3)
    created_at     = mapped_column(DateTime, default=datetime.utcnow)
    updated_at     = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ConversationMessage(Base):
    """
    Full message history per session. Passed to Gemini on every turn.
    Stores tool call/response pairs alongside text messages.
    """
    __tablename__ = "conversation_message"
    id            = mapped_column(Integer, primary_key=True)
    session_id    = mapped_column(Integer, ForeignKey("conversation_session.id"))
    role          = mapped_column(String)    # user / agent / tool_call / tool_response
    content       = mapped_column(Text)
    tool_name     = mapped_column(String, nullable=True)    # for tool_call/tool_response rows
    tool_args_json   = mapped_column(Text, nullable=True)
    tool_result_json = mapped_column(Text, nullable=True)
    created_at    = mapped_column(DateTime, default=datetime.utcnow)


class SessionCart(Base):
    """
    Active shopping cart for a conversational session.
    Each item is a product with a negotiated unit price (after discount).
    Phase 3: AI Buyer uses this same cart structure.
    """
    __tablename__ = "session_cart"
    id                = mapped_column(Integer, primary_key=True)
    session_id        = mapped_column(Integer, ForeignKey("conversation_session.id"))
    product_id        = mapped_column(Integer, ForeignKey("product.id"))
    quantity          = mapped_column(Integer, default=1)
    unit_price        = mapped_column(Float)          # original price
    discount_amount   = mapped_column(Float, default=0.0)   # per-item discount in INR
    discount_percent  = mapped_column(Float, default=0.0)   # for display
    final_unit_price  = mapped_column(Float)          # unit_price - discount_amount
    policy_approved   = mapped_column(Boolean, default=False)  # was discount policy-validated?
    source            = mapped_column(String, default="chat")  # "chat" | "storefront" | "ai_buyer"
    added_at          = mapped_column(DateTime, default=datetime.utcnow)


class ConversationOrder(Base):
    """
    Razorpay Standard Checkout order — created server-side, presented to frontend for checkout.js.
    One order per checkout attempt in a session.
    Distinct from ActionExecution (which is for recovery agent payment links).
    Both flow through the same Razorpay executor and AuditLog.
    """
    __tablename__ = "conversation_order"
    id                  = mapped_column(Integer, primary_key=True)
    session_id          = mapped_column(Integer, ForeignKey("conversation_session.id"))
    razorpay_order_id   = mapped_column(String, unique=True)   # order_xxx from Razorpay
    amount_paise        = mapped_column(Integer)               # total charged
    discount_paise      = mapped_column(Integer, default=0)    # total discount applied
    original_paise      = mapped_column(Integer)               # pre-discount total
    items_json          = mapped_column(Text)                  # snapshot of cart at checkout
    status              = mapped_column(String, default="created")  # created/paid/failed/expired
    razorpay_payment_id = mapped_column(String, nullable=True)   # pay_xxx after payment
    signature_verified  = mapped_column(Boolean, default=False)
    payment_verified_at = mapped_column(DateTime, nullable=True)
    created_at          = mapped_column(DateTime, default=datetime.utcnow)


# ── Phase 5 — Measurement & Experimentation tables ─────────────────────────────

class Experiment(Base):
    __tablename__ = "experiment"
    id                  = mapped_column(Integer, primary_key=True)
    key                 = mapped_column(String, unique=True, index=True)
    name                = mapped_column(String)
    description         = mapped_column(Text, nullable=True)
    experiment_type     = mapped_column(String, default="AB_TEST")  # AB_TEST | MULTI_ARMED_BANDIT | HOLDOUT_MEASUREMENT
    status              = mapped_column(String, default="RUNNING")  # DRAFT | RUNNING | PAUSED | CONCLUDED | PROMOTED
    target_metric       = mapped_column(String, default="CONVERSION_RATE")  # CONVERSION_RATE | INCREMENTAL_PROFIT | GROSS_MARGIN
    allocation_strategy = mapped_column(String, default="FIXED_SPLIT")  # FIXED_SPLIT | THOMPSON_SAMPLING | EPSILON_GREEDY
    holdout_percent     = mapped_column(Float, default=10.0)
    confidence_level    = mapped_column(Float, default=0.95)
    winner_variant_id   = mapped_column(Integer, nullable=True)
    created_at          = mapped_column(DateTime, default=datetime.utcnow)
    concluded_at        = mapped_column(DateTime, nullable=True)


class ExperimentVariant(Base):
    __tablename__ = "experiment_variant"
    id                = mapped_column(Integer, primary_key=True)
    experiment_id     = mapped_column(Integer, ForeignKey("experiment.id"))
    key               = mapped_column(String)   # control | variant_a | variant_b | holdout
    name              = mapped_column(String)
    description       = mapped_column(String, nullable=True)
    is_control        = mapped_column(Boolean, default=False)
    is_holdout        = mapped_column(Boolean, default=False)
    config_json       = mapped_column(Text, default="{}")
    allocation_weight = mapped_column(Float, default=1.0)
    impressions       = mapped_column(Integer, default=0)
    conversions       = mapped_column(Integer, default=0)
    total_revenue     = mapped_column(Float, default=0.0)
    total_profit      = mapped_column(Float, default=0.0)
    beta_alpha        = mapped_column(Float, default=1.0)  # Bayesian prior alpha (conversions + 1)
    beta_beta         = mapped_column(Float, default=1.0)  # Bayesian prior beta (non-conversions + 1)


class ExperimentAssignment(Base):
    __tablename__ = "experiment_assignment"
    id            = mapped_column(Integer, primary_key=True)
    experiment_id = mapped_column(Integer, ForeignKey("experiment.id"))
    variant_id    = mapped_column(Integer, ForeignKey("experiment_variant.id"))
    customer_id   = mapped_column(Integer, nullable=True)
    session_key   = mapped_column(String, nullable=True)
    assigned_at   = mapped_column(DateTime, default=datetime.utcnow)
    converted     = mapped_column(Boolean, default=False)
    revenue       = mapped_column(Float, default=0.0)
    profit        = mapped_column(Float, default=0.0)


# ── Phase 6 — Autonomy tables ──────────────────────────────────────────────────

class AutonomyConfig(Base):
    __tablename__ = "autonomy_config"
    id                         = mapped_column(Integer, primary_key=True)
    autonomy_level             = mapped_column(Integer, default=3)   # 1: Assisted, 2: Semi-Auto, 3: Guarded Auto, 4: Closed-Loop
    is_active                  = mapped_column(Boolean, default=True)  # Master Kill Switch
    loop_interval_seconds      = mapped_column(Integer, default=30)
    max_auto_actions_per_hour  = mapped_column(Integer, default=50)
    auto_pacing_enabled        = mapped_column(Boolean, default=True)
    self_healing_enabled       = mapped_column(Boolean, default=True)
    last_heartbeat_at          = mapped_column(DateTime, default=datetime.utcnow)
    created_at                 = mapped_column(DateTime, default=datetime.utcnow)


class AutonomousExecution(Base):
    __tablename__ = "autonomous_execution"
    id                     = mapped_column(Integer, primary_key=True)
    cycle_id               = mapped_column(String, index=True)
    agent_name             = mapped_column(String)   # CartRecoveryAgent | InventoryLiquidationAgent | VIPConciergeAgent | A2AMarketMaker
    trigger_type           = mapped_column(String)   # ABANDONED_CART | SLOW_MOVER_SURPLUS | VIP_CHURN_RISK | A2A_PROPOSAL
    customer_id            = mapped_column(Integer, nullable=True)
    cart_id                = mapped_column(Integer, nullable=True)
    action_type            = mapped_column(String)   # AUTO_RECOVERY_LINK | BUNDLE_CLEARANCE | VIP_CONCIERGE | A2A_ACCEPT
    policy_status          = mapped_column(String)   # AUTO_APPROVED | PENDING_APPROVAL | BLOCKED
    confidence             = mapped_column(Float, default=0.9)
    economic_impact_inr    = mapped_column(Float, default=0.0)
    execution_payload_json = mapped_column(Text, default="{}")
    status                 = mapped_column(String, default="EXECUTED")  # EXECUTED | RECONCILED | HALTED_BY_SENTINEL
    executed_at            = mapped_column(DateTime, default=datetime.utcnow)


class SentinelIncident(Base):
    __tablename__ = "sentinel_incident"
    id                     = mapped_column(Integer, primary_key=True)
    incident_type          = mapped_column(String)   # INVENTORY_DRIFT | PAYMENT_STALL | MARGIN_ANOMALY | BUDGET_PACE_EXCEEDED
    severity               = mapped_column(String, default="MEDIUM")   # LOW | MEDIUM | HIGH | CRITICAL
    description            = mapped_column(Text)
    resolution_action      = mapped_column(String)   # AUTO_SUBSTITUTED_CATALOG_ITEM | RECONCILED_WITH_RAZORPAY | THROTTLED_PACING | PAUSED_DISCOUNT
    resolved_automatically = mapped_column(Boolean, default=True)
    created_at             = mapped_column(DateTime, default=datetime.utcnow)


