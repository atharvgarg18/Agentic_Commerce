"""
Commerce Agent — Groq-first, Gemini fallback.

Provider priority:
  1. Groq  llama-3.3-70b-versatile  — best tool-calling, fast, generous rate limits
  2. Groq  llama-3.1-8b-instant     — fallback if 70b is rate-limited
  3. Gemini gemini-2.0-flash         — final fallback if both Groq models fail

Groq uses the OpenAI-compatible SDK.
Gemini uses the google-generativeai SDK (kept for resilience).

The tool calling contract is identical regardless of provider — dispatch_commerce_tool()
is called with the same (db, session_id, tool_name, args) signature in both paths.
"""
import json
import logging
from typing import Optional
from sqlalchemy.orm import Session
from backend.db.models import ConversationMessage, ConversationSession
from backend.agent.commerce_tools import dispatch_commerce_tool
from backend.agent.commerce_prompts import build_commerce_system_prompt
from backend.config import settings

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 8
MAX_HISTORY_TURNS = 6   # max user+agent turn PAIRS sent to LLM (configurable)

# ── OpenAI-format tool declarations (for Groq) ────────────────────────────────
# These mirror COMMERCE_TOOL_DECLARATIONS but in the OpenAI function-calling schema.

GROQ_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_catalog",
            "description": "Search the product catalog. Use this to find products matching a query, category, or price range.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query":    {"type": "string",  "description": "Free-text search (name, brand, description)"},
                    "category": {"type": "string",  "description": "Category filter e.g. 'Laptops', 'Audio', 'Accessories'"},
                    "max_price":{"type": "number",  "description": "Maximum price in INR"},
                    "min_price":{"type": "number",  "description": "Minimum price in INR"},
                    "limit":    {"type": "integer", "description": "Max results (default 8)"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_product",
            "description": "Get full details for a single product by ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "Product ID"},
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_products",
            "description": "Compare two or more products side-by-side on specs and price.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "List of product IDs to compare (2–4 products)",
                    },
                },
                "required": ["product_ids"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_cross_sells",
            "description": "Get compatible/complementary products for a given product.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "Product ID to find accessories for"},
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_merchant_policy_for_commerce",
            "description": "Get the merchant's discount policy: max_discount_percent, auto_approval_limit, budget_remaining. ALWAYS call this before quoting any discount.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_session_cart",
            "description": "Get the current cart contents and totals for this session.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_to_cart",
            "description": "Add a product to the cart at full price.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "Product to add"},
                    "quantity":   {"type": "integer", "description": "Quantity (default 1)"},
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remove_from_cart",
            "description": "Remove a product from the cart.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "Product to remove"},
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_offer",
            "description": "Calculate the policy-validated maximum discount for a product. ALWAYS call this before quoting a discount to the customer — never invent a number.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id":       {"type": "integer", "description": "Product to calculate offer for"},
                    "requested_percent":{"type": "number",  "description": "Discount percentage the customer asked for (0 if none)"},
                },
                "required": ["product_id", "requested_percent"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "apply_discount_to_cart",
            "description": "Apply a policy-validated discount to a cart item. Only call AFTER the customer has explicitly agreed to the discount amount.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id":      {"type": "integer", "description": "Product to discount"},
                    "discount_percent":{"type": "number",  "description": "Discount percentage to apply (must not exceed policy maximum)"},
                },
                "required": ["product_id", "discount_percent"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_checkout_order",
            "description": "Create a Razorpay order for the current cart. Call this ONLY when the customer has confirmed they want to pay. This creates a real payment order.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_product_alternatives",
            "description": (
                "Get substitute/alternative products for a given product. "
                "Call this when: (1) a product is out of stock, (2) the customer says it is too expensive, "
                "(3) the customer asks 'what else do you have?'. "
                "Returns alternatives with price deltas and key tradeoffs — do not hallucinate these."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "Product to find alternatives for"},
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_inventory",
            "description": (
                "Check if a specific product is currently in stock. "
                "If out of stock, automatically returns alternatives. "
                "Call this when the customer names a specific product."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "Product ID to check inventory for"},
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_product_bundle",
            "description": (
                "Get a product together with compatible accessories as a suggested bundle. "
                "Use this after a customer confirms they want a product to suggest a complete setup. "
                "Present 1-2 top accessories naturally — not all at once."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "Anchor product ID for the bundle"},
                },
                "required": ["product_id"],
            },
        },
    },
]


# ── Groq provider ─────────────────────────────────────────────────────────────

GROQ_MODELS = [
    "openai/gpt-oss-20b",    # PRIMARY — ~0.4s/round, tool calling works
    "openai/gpt-oss-120b",   # FALLBACK — ~1.1s/round (can hallucinate tool names — skip on 400)
    "qwen/qwen3.8-27b",      # LAST-RESORT Groq fallback before hitting Gemini
]

# Skip to next Groq model on any of these — don't retry the same model
_GROQ_SKIP = [
    "429", "rate_limit", "rate limit", "overloaded",
    "503", "502", "timeout",
    "400",              # 400 = tool call validation error (gpt-oss-120b hallucinating tool names)
    "tool call valid",  # explicit tool-call validation failure message
    "empty",            # empty response from model
]



def _build_openai_history(db: Session, session_id: int,
                          extra_system_messages: Optional[list[dict]] = None) -> list:
    """
    Convert ConversationMessage rows to OpenAI-format messages.

    Changes from Phase 2A:
    - Applies MAX_HISTORY_TURNS sliding window (avoids unbounded context growth)
    - Accepts optional extra_system_messages (e.g. NegotiationState summary)
      which are injected just before the most recent user message so the LLM
      sees the negotiation context on the current turn.
    """
    rows = (
        db.query(ConversationMessage)
        .filter(
            ConversationMessage.session_id == session_id,
            ConversationMessage.role.in_(["user", "agent"]),
        )
        .order_by(ConversationMessage.created_at)
        .all()
    )

    # Sliding window: keep the most recent MAX_HISTORY_TURNS pairs
    # Each "pair" = one user + one agent message, so window = 2 × MAX_HISTORY_TURNS rows
    max_rows = MAX_HISTORY_TURNS * 2
    if len(rows) > max_rows:
        rows = rows[-max_rows:]

    messages = []
    for row in rows:
        role = "assistant" if row.role == "agent" else "user"
        messages.append({"role": role, "content": row.content or ""})

    # Inject extra system messages (e.g. NegotiationState) before the last user msg
    # so they appear in context right before the LLM needs to act on them.
    if extra_system_messages:
        # Find the index of the last user message
        last_user_idx = None
        for i in range(len(messages) - 1, -1, -1):
            if messages[i]["role"] == "user":
                last_user_idx = i
                break
        if last_user_idx is not None:
            for sm in reversed(extra_system_messages):
                messages.insert(last_user_idx, sm)
        else:
            # No user messages yet — prepend
            messages = extra_system_messages + messages

    return messages


def _build_filtered_groq_tools(allowed_tool_names: frozenset) -> list:
    """Return only the GROQ_TOOLS entries whose names are in allowed_tool_names."""
    return [
        t for t in GROQ_TOOLS
        if t.get("function", {}).get("name") in allowed_tool_names
    ]


def _run_with_groq(model_name: str, db: Session, session: ConversationSession,
                   user_message: str, history: list,
                   filtered_tools: Optional[list] = None) -> dict:
    """Run one commerce turn using Groq's OpenAI-compatible API."""
    from groq import Groq
    from backend.agent.llm_context_builder import sanitize_tool_result
    client = Groq(api_key=settings.GROQ_API_KEY, timeout=20.0)  # fail fast — don't block for 45s

    tools_to_use = filtered_tools if filtered_tools is not None else GROQ_TOOLS

    messages = [{"role": "system", "content": build_commerce_system_prompt()}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_message})

    tools_called  = []
    checkout_order = None

    for _ in range(MAX_TOOL_ROUNDS):
        response = client.chat.completions.create(
            model=model_name,
            messages=messages,
            tools=tools_to_use,
            tool_choice="auto",
            temperature=0.3,
            max_tokens=512,     # 512 is plenty for conversational replies — was 1024
        )

        msg = response.choices[0].message

        # Append assistant turn to rolling messages
        messages.append({"role": "assistant", "content": msg.content or "",
                         "tool_calls": [tc.model_dump() for tc in msg.tool_calls] if msg.tool_calls else None})

        if not msg.tool_calls:
            reply_text = (msg.content or "").strip()
            if not reply_text:
                if not tools_called:
                    raise ValueError(f"Groq {model_name} returned empty text and no tool calls")
                else:
                    # Tools were executed, but the LLM produced no accompanying text
                    has_add = any(tc.get("tool_name") == "add_to_cart" for tc in tools_called)
                    has_disc = any(tc.get("tool_name") == "apply_discount_to_cart" for tc in tools_called)
                    if has_add and has_disc:
                        reply_text = "I've added that to your cart with your agreed discount applied! Ready to checkout whenever you are."
                    elif has_add:
                        reply_text = "I've added that item to your cart. Let me know if you'd like to explore accessories or proceed to checkout."
                    else:
                        reply_text = "All set! Let me know if you'd like to do anything else."

            return {
                "reply":          reply_text,
                "tool_calls":     tools_called,
                "checkout_order": checkout_order,
                "error":          None,
                "provider":       f"groq/{model_name}",
            }


        # ── Execute tool calls (parallel where safe) ──────────────────────────
        # Read-only tools are safe to run concurrently.
        # Write tools (cart mutations, checkout) must run sequentially.
        WRITE_TOOLS = {"add_to_cart", "remove_from_cart", "apply_discount_to_cart",
                       "create_checkout_order"}

        def _exec_one(tc):
            tool_name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except Exception:
                args = {}
            result = dispatch_commerce_tool(db, session.id, tool_name, args)
            # Sanitize BEFORE feeding back to LLM — strips policy ceiling etc.
            safe_result = sanitize_tool_result(tool_name, result)
            return tc, tool_name, args, result, safe_result

        tool_results = []
        has_write = any(
            tc.function.name in WRITE_TOOLS for tc in msg.tool_calls
        )

        if len(msg.tool_calls) > 1 and not has_write:
            # Safe to parallelise — all read-only
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=len(msg.tool_calls)) as pool:
                futures = [pool.submit(_exec_one, tc) for tc in msg.tool_calls]
                ordered = [f.result() for f in futures]
        else:
            ordered = [_exec_one(tc) for tc in msg.tool_calls]

        for tc, tool_name, args, result, safe_result in ordered:
            # Store the RAW result in tools_called (for audit trail)
            tools_called.append({"tool_name": tool_name, "args": args, "result": result})

            if tool_name == "create_checkout_order" and result.get("order_created"):
                checkout_order = result

            # Feed the SANITIZED result back to LLM (strips policy_max_percent, etc.)
            tool_results.append({
                "role":         "tool",
                "tool_call_id": tc.id,
                "content":      json.dumps(safe_result),
            })

        messages.extend(tool_results)

    # Max rounds reached — return empty
    return {
        "reply": "I've gathered the information — is there anything specific you'd like to know?",
        "tool_calls": tools_called, "checkout_order": checkout_order,
        "error": "max_tool_rounds", "provider": f"groq/{model_name}",
    }


# ── Gemini fallback ───────────────────────────────────────────────────────────

GEMINI_FALLBACK_MODELS = [
    "gemini-flash-latest",       # always points to latest flash — most reliable alias
    "gemini-2.5-flash",          # specific stable version
    "gemini-flash-lite-latest",  # lighter, faster
    "gemini-3-flash-preview",    # newest available
]

_GEMINI_SKIP = [
    "404", "not found", "not supported", "deprecated", "invalid model",
    "429", "quota", "resource_exhausted", "rate limit",
    "output text or tool calls", "both be empty",
    "candidate was blocked", "safety",
    "500", "503", "internal", "service unavailable",
    "timeout", "timed out", "deadline exceeded",
]


def _build_gemini_history(db: Session, session_id: int) -> list:
    """Build Gemini-format content history (with sliding window)."""
    import google.generativeai as genai
    rows = (
        db.query(ConversationMessage)
        .filter(
            ConversationMessage.session_id == session_id,
            ConversationMessage.role.in_(["user", "agent"]),
        )
        .order_by(ConversationMessage.created_at)
        .all()
    )
    # Apply same sliding window as Groq path
    max_rows = MAX_HISTORY_TURNS * 2
    if len(rows) > max_rows:
        rows = rows[-max_rows:]
    history = []
    for row in rows:
        role = "model" if row.role == "agent" else "user"
        history.append(genai.types.ContentDict(
            role=role, parts=[row.content or ""]
        ))
    return history


def _run_with_gemini(model_name: str, db: Session, session: ConversationSession,
                     user_message: str) -> dict:
    """Run one commerce turn using Gemini (last-resort fallback)."""
    import google.generativeai as genai
    from backend.agent.commerce_tools import COMMERCE_TOOL_DECLARATIONS
    from backend.agent.llm_context_builder import sanitize_tool_result

    genai.configure(api_key=settings.GEMINI_API_KEY)
    model = genai.GenerativeModel(
        model_name=model_name,
        system_instruction=build_commerce_system_prompt(),
        tools=COMMERCE_TOOL_DECLARATIONS,
    )
    history = _build_gemini_history(db, session.id)
    chat = model.start_chat(history=history, enable_automatic_function_calling=False)
    _req_opts = {"timeout": 25}   # was 45 — fail faster so next fallback kicks in sooner
    response = chat.send_message(user_message, request_options=_req_opts)

    # Guard against empty response (raises so run_commerce_turn can skip to next Gemini model)
    if not (hasattr(response, "candidates") and response.candidates
            and response.candidates[0].content.parts):
        raise ValueError("Gemini returned empty candidates — no output text or tool calls")

    tools_called   = []
    checkout_order = None

    for _ in range(MAX_TOOL_ROUNDS):
        function_calls = []
        if (hasattr(response, "candidates") and response.candidates
                and response.candidates[0].content.parts):
            for part in response.candidates[0].content.parts:
                if hasattr(part, "function_call") and part.function_call.name:
                    function_calls.append(part.function_call)

        if not function_calls:
            break

        tool_responses = []
        for fc in function_calls:
            args   = dict(fc.args.items())
            result = dispatch_commerce_tool(db, session.id, fc.name, args)
            # Sanitize before feeding back to Gemini — strip policy_max_percent etc.
            safe_result = sanitize_tool_result(fc.name, result)
            # Store RAW result in tools_called (for audit trail in DB)
            tools_called.append({"tool_name": fc.name, "args": args, "result": result})
            if fc.name == "create_checkout_order" and result.get("order_created"):
                checkout_order = result
            # Feed SANITIZED result back to Gemini
            tool_responses.append(
                genai.protos.Part(function_response=genai.protos.FunctionResponse(
                    name=fc.name, response={"result": safe_result}
                ))
            )

        try:
            response = chat.send_message(tool_responses, request_options=_req_opts)
        except Exception as e:
            if checkout_order:
                return {
                    "reply": "Your order is ready! Click 'Proceed to Pay' to complete your purchase.",
                    "tool_calls": tools_called, "checkout_order": checkout_order,
                    "error": str(e)[:100], "provider": f"gemini/{model_name}",
                }
            raise

    reply_text = ""
    if (hasattr(response, "candidates") and response.candidates
            and response.candidates[0].content.parts):
        for part in response.candidates[0].content.parts:
            if hasattr(part, "text") and part.text:
                reply_text += part.text

    return {
        "reply":          (reply_text or "Let me know if you need anything else!").strip(),
        "tool_calls":     tools_called,
        "checkout_order": checkout_order,
        "error":          None,
        "provider":       f"gemini/{model_name}",
    }


# ── Main entrypoint ───────────────────────────────────────────────────────────

def run_commerce_turn(db: Session, session: ConversationSession,
                      user_message: str,
                      ctx=None) -> dict:
    """
    Process one conversational turn.

    Provider chain (fastest to slowest):
      1. Groq gpt-oss-20b   (~0.4s/round) — primary
      2. Groq gpt-oss-120b  (~1.1s/round) — skip on 400 tool-name errors
      3. Groq qwen3.8-27b   (~0.8s/round) — last Groq option before Gemini
      4. Gemini flash-latest             — final fallback

    Args:
      ctx: Optional ConversationContext. When provided, negotiation state
           is injected into the LLM history and tool manifest is filtered.

    Returns:
      {reply, tool_calls, checkout_order, error, provider}
    """
    from backend.agent.llm_context_builder import (
        get_filtered_tool_names,
        should_inject_negotiation_context, build_negotiation_system_message,
    )
    # _build_filtered_groq_tools is defined in this module — no import needed

    # Build extra system messages (negotiation context) if applicable
    extra_system_msgs = []
    current_intent = None
    if ctx is not None:
        # Determine current intent for tool filtering (best-effort from context)
        current_intent = ctx.last_intent
        if should_inject_negotiation_context(ctx, current_intent):
            neg = ctx.active_negotiation
            if neg:
                extra_system_msgs.append(build_negotiation_system_message(neg))
                logger.debug(
                    "Injecting negotiation context for product %s (offered Rs.%.0f)",
                    neg.product_name, neg.last_offered_price or neg.regular_price,
                )
        elif ctx.selected_product_id:
            from backend.db.models import Product as PModel
            p_focus = db.query(PModel).filter(PModel.id == ctx.selected_product_id).first()
            if p_focus:
                extra_system_msgs.append({
                    "role": "system",
                    "content": (
                        f"[PRODUCT IN FOCUS] Customer is inquiring about: {p_focus.name} "
                        f"(Product ID: {p_focus.id}, Regular Price: ₹{p_focus.price:,.0f}). "
                        f"When calling commerce tools (calculate_offer, check_inventory, add_to_cart), "
                        f"use product_id={p_focus.id}."
                    ),
                })


    # Build history with optional negotiation context injected
    history = _build_openai_history(
        db, session.id,
        extra_system_messages=extra_system_msgs if extra_system_msgs else None,
    )

    # Get filtered tool list for this intent
    allowed_names = get_filtered_tool_names(current_intent)
    filtered_tools = _build_filtered_groq_tools(allowed_names)

    # ── 1. Try Groq models first ──────────────────────────────────────────────
    if settings.GROQ_API_KEY:
        for model_name in GROQ_MODELS:
            try:
                result = _run_with_groq(
                    model_name, db, session, user_message, history,
                    filtered_tools=filtered_tools,
                )
                if not result.get("reply", "").strip() and not result.get("tool_calls"):
                    logger.warning(f"Groq {model_name} returned blank reply — skipping")
                    continue
                logger.info(f"Commerce turn via {result.get('provider')} "
                            f"(tools={len(filtered_tools)}/{len(GROQ_TOOLS)})")
                return result
            except Exception as e:
                err = str(e).lower()
                if any(kw in err for kw in _GROQ_SKIP):
                    logger.warning(f"Groq {model_name} skipped: {str(e)[:120]}")
                else:
                    logger.error(f"Groq {model_name} hard error: {str(e)[:200]}")
                continue  # always try next model

    # ── 2. Fall back to Gemini ────────────────────────────────────────────────
    if settings.GEMINI_API_KEY:
        for model_name in GEMINI_FALLBACK_MODELS:
            try:
                result = _run_with_gemini(model_name, db, session, user_message)
                if not result.get("reply", "").strip() and not result.get("tool_calls"):
                    logger.warning(f"Gemini {model_name} returned blank reply — skipping")
                    continue
                logger.info(f"Commerce turn via {result.get('provider')} (Gemini fallback)")
                return result

            except Exception as e:
                err = str(e).lower()
                if any(kw in err for kw in _GEMINI_SKIP):
                    logger.warning(f"Gemini {model_name} skipped: {str(e)[:120]}")
                else:
                    logger.error(f"Gemini {model_name} hard error: {str(e)[:200]}")
                continue  # always try next model

    return {
        "reply": "I'm temporarily unavailable. Please try again in a moment.",
        "error": "all_providers_exhausted",
        "tool_calls": [], "checkout_order": None, "provider": "none",
    }
