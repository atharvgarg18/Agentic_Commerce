from pydantic import BaseModel
from typing import Optional, List, Dict, Any

class ToolCallRecord(BaseModel):
    tool_name: str
    arguments: Dict[str, Any]
    result: Dict[str, Any]

class AgentProposal(BaseModel):
    status: str
    action: Optional[str] = None
    discount_percent: Optional[float] = None
    confidence: Optional[float] = None
    reasoning: List[str] = []
    tools_called: List[ToolCallRecord] = []
    error: Optional[str] = None

class RuleResult(BaseModel):
    rule_name: str
    passed: bool
    proposed_value: Optional[str] = None
    allowed_value: Optional[str] = None
    message: str
    is_hard_block: bool = False

class PolicyResult(BaseModel):
    final_status: str
    rule_results: List[RuleResult]
    blocking_rule: Optional[str] = None

class ExecutionResult(BaseModel):
    status: str
    razorpay_order_id: Optional[str] = None
    razorpay_payment_link_id: Optional[str] = None
    razorpay_payment_link_url: Optional[str] = None
    amount_paise: Optional[int] = None
    error: Optional[str] = None
