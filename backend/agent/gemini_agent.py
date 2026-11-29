import google.generativeai as genai
import json
import re
from datetime import datetime
from sqlalchemy.orm import Session
from backend.agent.tools import TOOL_DECLARATIONS, dispatch_tool
from backend.agent.schemas import AgentProposal, ToolCallRecord
from backend.agent.prompts import build_system_prompt
from backend.db.models import Opportunity
from backend.config import settings

MAX_TOOL_ROUNDS = 10

# Models tried in order — rate limits are PER MODEL (free tier: 20 req/day/model)
# On quota/429, we skip to next model rather than failing immediately.
MODEL_CANDIDATES = [
    "gemini-3.6-flash",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-3.5-flash",
    "gemini-flash-latest",
    "gemini-3.1-flash-lite",
    "gemini-pro-latest",
]

# Keywords that mean "skip to next model" rather than hard-fail
_SKIP_KEYWORDS = [
    "404", "not found", "not supported", "deprecated", "invalid model",
    "429", "quota", "resource_exhausted", "resourceexhausted",
    "rate limit", "exceeded your current quota",
    # Empty model output — model accepted the request but returned nothing usable
    "output text or tool calls", "both be empty", "model output must contain",
    "candidate was blocked", "finish_reason", "safety",
    # Server-side errors on specific models
    "500", "503", "internal", "service unavailable",
    # Timeout — skip to next model instead of hanging
    "timeout", "timed out", "deadline exceeded", "deadlineexceeded",
    "read timeout", "connect timeout",
]

def extract_json_from_response(text: str) -> dict | None:
    match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except:
            pass
    try:
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
    except:
        pass
    return None

def _try_run_with_model(model_name: str, db: Session, opportunity: Opportunity) -> tuple[AgentProposal, list]:
    """Attempt agent run with a specific model. Returns (proposal, tools_called)."""
    tools_called: list[ToolCallRecord] = []
    genai.configure(api_key=settings.GEMINI_API_KEY)
    model = genai.GenerativeModel(
        model_name=model_name,
        system_instruction=build_system_prompt(),
        tools=TOOL_DECLARATIONS
    )

    meta = json.loads(opportunity.metadata_json or "{}")
    user_message = f"""
    Opportunity Type: {opportunity.type}
    Customer ID: {opportunity.customer_id}
    Cart ID: {opportunity.cart_id or 'N/A'}
    Detected At: {opportunity.detected_at.isoformat()}
    Additional Context: {meta}

    Please investigate this opportunity and propose an action.
    """

    chat = model.start_chat(enable_automatic_function_calling=False)
    response = chat.send_message(user_message)

    for _ in range(MAX_TOOL_ROUNDS):
        function_calls = []
        if hasattr(response, 'candidates') and response.candidates and response.candidates[0].content.parts:
            for part in response.candidates[0].content.parts:
                if hasattr(part, 'function_call') and part.function_call.name:
                    function_calls.append(part.function_call)

        if not function_calls:
            break

        tool_responses = []
        for fc in function_calls:
            args = dict(fc.args.items())
            result = dispatch_tool(db, fc.name, args)
            tools_called.append(ToolCallRecord(tool_name=fc.name, arguments=args, result=result))
            tool_responses.append(
                genai.protos.Part(
                    function_response=genai.protos.FunctionResponse(
                        name=fc.name,
                        response={"result": result}
                    )
                )
            )

        response = chat.send_message(tool_responses)

    text_response = ""
    if hasattr(response, 'candidates') and response.candidates and response.candidates[0].content.parts:
        for part in response.candidates[0].content.parts:
            if hasattr(part, 'text') and part.text:
                text_response += part.text

    proposal_data = extract_json_from_response(text_response)

    if not proposal_data:
        return AgentProposal(
            status="FAILED",
            tools_called=tools_called,
            error="Agent did not return a valid JSON proposal"
        ), tools_called

    return AgentProposal(
        status="SUCCESS",
        action=proposal_data.get("action", "NO_ACTION"),
        discount_percent=proposal_data.get("discount_percent"),
        confidence=proposal_data.get("confidence", 0.5),
        reasoning=proposal_data.get("reasoning", []),
        tools_called=tools_called
    ), tools_called


def run_agent(db: Session, opportunity: Opportunity) -> AgentProposal:
    """
    Fail-closed agent loop. Tries MODEL_CANDIDATES in order.
    - Model not found / unsupported / deprecated → skip to next model
    - Rate limit / quota exhausted → skip to next model (quotas are per-model)
    - Auth error / network error → fail immediately (same key for all models)
    """
    last_error = "No model candidates available"

    for model_name in MODEL_CANDIDATES:
        try:
            proposal, _ = _try_run_with_model(model_name, db, opportunity)
            return proposal
        except Exception as e:
            err_str = str(e).lower()
            # Skip to next model for recoverable errors (not-found OR per-model quota)
            if any(kw in err_str for kw in _SKIP_KEYWORDS):
                last_error = f"{model_name}: {type(e).__name__}"
                continue
            # Auth failures affect ALL models — fail immediately
            if any(kw in err_str for kw in ["401", "403", "unauthorized", "invalid api key", "api_key"]):
                return AgentProposal(
                    status="FAILED",
                    tools_called=[],
                    error=f"Auth error ({type(e).__name__}): {str(e)[:200]}"
                )
            # Unknown error — fail fast with full details
            return AgentProposal(
                status="FAILED",
                tools_called=[],
                error=f"{type(e).__name__}: {str(e)[:500]}"
            )

    # All models exhausted (rate limits across all)
    return AgentProposal(
        status="FAILED",
        tools_called=[],
        error=(
            f"All {len(MODEL_CANDIDATES)} model candidates exhausted. Last: {last_error}. "
            "Likely a daily quota limit across all models — wait 24h or use a paid API key. "
            "The agent failed CLOSED — no action was taken."
        )
    )
