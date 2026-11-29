import React, { useState, useEffect, useRef, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import {
  startConversation, sendMessage, getConversationCart,
  getCheckoutOrder, verifyConvPayment, getCatalogProducts,
} from "../api/client";

const fmtINR = (v) =>
  v != null
    ? new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(v)
    : "—";

// Load Razorpay checkout.js once
function loadRazorpay() {
  return new Promise((resolve) => {
    if (window.Razorpay) { resolve(true); return; }
    const s = document.createElement("script");
    s.src = "https://checkout.razorpay.com/v1/checkout.js";
    s.onload  = () => resolve(true);
    s.onerror = () => resolve(false);
    document.body.appendChild(s);
  });
}

// ── ChatBubble ─────────────────────────────────────────────────────────────────
function ChatBubble({ msg }) {
  const isUser  = msg.role === "user";
  const isTool  = msg.role === "tool_call";
  const isSystem = msg.role === "system";

  if (isTool) {
    return (
      <div className="flex items-center gap-2 px-2 py-1 my-0.5">
        <span className="mono text-[9px] px-1.5 py-0.5 uppercase tracking-widest"
          style={{ color: "#60a5fa", background: "#030e1f", border: "1px solid #1e3a5f" }}>
          {msg.tool_name}
        </span>
        <span className="mono text-[9px]" style={{ color: "var(--text-muted)" }}>called</span>
      </div>
    );
  }

  if (isSystem) {
    return (
      <div className="text-center py-2">
        <span className="mono text-[10px] px-3 py-1" style={{ color: "var(--text-muted)", background: "var(--navy-800)", border: "1px solid var(--border)" }}>
          {msg.content}
        </span>
      </div>
    );
  }

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"} mb-2`}>
      <div
        className="max-w-[80%] px-4 py-2.5 text-sm leading-relaxed"
        style={{
          background: isUser ? "#1e3a5f" : "var(--navy-800)",
          border: `1px solid ${isUser ? "#2d5a8e" : "var(--border)"}`,
          color: isUser ? "#e2ecf5" : "var(--text-primary)",
          borderRadius: isUser ? "12px 12px 2px 12px" : "2px 12px 12px 12px",
          whiteSpace: "pre-wrap",
        }}
      >
        {msg.content}
      </div>
    </div>
  );
}

// ── CartPanel ──────────────────────────────────────────────────────────────────
function CartPanel({ cart, onCheckout, checkoutLoading, paymentDone }) {
  if (!cart || cart.item_count === 0) {
    return (
      <div className="p-5 text-center" style={{ color: "var(--text-muted)" }}>
        <div className="text-3xl mb-2">🛒</div>
        <p className="mono text-[10px] uppercase tracking-widest">Cart is empty</p>
      </div>
    );
  }

  // Defensive: compute totals from item line_totals so display is always consistent
  // with what each item row shows, even if the backend final_total is stale.
  const computedTotal   = (cart.items || []).reduce((s, i) => s + (i.line_total || (i.final_unit_price * i.quantity) || 0), 0);
  const computedSubtotal= (cart.items || []).reduce((s, i) => s + (i.unit_price * i.quantity || 0), 0);
  const displayTotal    = (cart.final_total && cart.final_total > 0) ? cart.final_total : computedTotal;
  const displaySubtotal = (cart.subtotal    && cart.subtotal    > 0) ? cart.subtotal    : computedSubtotal;
  const displayDiscount = Math.max(0, displaySubtotal - displayTotal);

  return (
    <div className="p-4 flex flex-col gap-3 h-full">
      <div className="mono text-[9px] font-bold uppercase tracking-widest mb-1"
        style={{ color: "var(--text-muted)" }}>
        Your Cart · {cart.item_count} item{cart.item_count !== 1 ? "s" : ""}
      </div>

      {/* Items */}
      <div className="flex-1 overflow-y-auto space-y-2">
        {cart.items?.map((item) => (
          <div key={item.product_id} className="px-3 py-2.5"
            style={{ background: "var(--navy-950)", border: "1px solid var(--border)" }}>
            <div className="text-xs font-medium mb-1" style={{ color: "var(--text-primary)" }}>
              {item.name}
            </div>
            <div className="flex items-center justify-between">
              <span className="mono text-[10px]" style={{ color: "var(--text-muted)" }}>
                Qty: {item.quantity}
              </span>
              <div className="text-right">
                {item.discount_percent > 0 && (
                  <div className="mono text-[9px] line-through" style={{ color: "var(--text-muted)" }}>
                    {fmtINR(item.unit_price)}
                  </div>
                )}
                <div className="mono text-xs font-bold" style={{ color: item.discount_percent > 0 ? "#4ade80" : "var(--text-primary)" }}>
                  {fmtINR(item.final_unit_price)}
                  {item.discount_percent > 0 && (
                    <span className="ml-1 text-[9px]" style={{ color: "#4ade80" }}>
                      -{item.discount_percent}%
                    </span>
                  )}
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Totals */}
      <div style={{ border: "1px solid var(--border)" }}>
        {displayDiscount > 0 && (
          <div className="flex justify-between px-3 py-1.5"
            style={{ borderBottom: "1px solid var(--border)" }}>
            <span className="mono text-[10px]" style={{ color: "var(--text-muted)" }}>Subtotal</span>
            <span className="mono text-[10px]" style={{ color: "var(--text-secondary)" }}>{fmtINR(displaySubtotal)}</span>
          </div>
        )}
        {displayDiscount > 0 && (
          <div className="flex justify-between px-3 py-1.5"
            style={{ borderBottom: "1px solid var(--border)", background: "#031a0a" }}>
            <span className="mono text-[10px]" style={{ color: "#4ade80" }}>Discount</span>
            <span className="mono text-[10px] font-bold" style={{ color: "#4ade80" }}>-{fmtINR(displayDiscount)}</span>
          </div>
        )}
        <div className="flex justify-between px-3 py-2">
          <span className="mono text-xs font-bold" style={{ color: "var(--text-secondary)" }}>Total</span>
          <span className="mono text-base font-black" style={{ color: "var(--text-primary)" }}>{fmtINR(displayTotal)}</span>
        </div>
      </div>


      {/* Checkout button */}
      {paymentDone ? (
        <div className="py-3 text-center" style={{ background: "#031a0a", border: "1px solid #14532d" }}>
          <div className="w-2 h-2 rounded-full dot-approved mx-auto mb-1" />
          <span className="mono text-[10px] font-bold uppercase tracking-widest" style={{ color: "#4ade80" }}>
            Payment Confirmed
          </span>
        </div>
      ) : (
        <button
          onClick={onCheckout}
          disabled={checkoutLoading}
          className="w-full py-3 mono text-[11px] font-black uppercase tracking-widest transition-all"
          style={{
            background: checkoutLoading ? "var(--navy-800)" : "#1e3a5f",
            color: checkoutLoading ? "var(--text-muted)" : "#60a5fa",
            border: "1px solid #2d5a8e",
            cursor: checkoutLoading ? "not-allowed" : "pointer",
          }}
        >
          {checkoutLoading ? "Opening payment…" : "Proceed to Pay →"}
        </button>
      )}
    </div>
  );
}

// ── FeaturedProducts ───────────────────────────────────────────────────────────
function FeaturedProducts({ onSuggest }) {
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getCatalogProducts({ limit: 8, in_stock_only: true })
      .then(r => setProducts(r.data?.products || []))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  if (loading) return (
    <div className="p-4 mono text-[10px]" style={{ color: "var(--text-muted)" }}>Loading catalog…</div>
  );

  return (
    <div className="p-4 space-y-2">
      <div className="mono text-[9px] font-bold uppercase tracking-widest mb-3"
        style={{ color: "var(--text-muted)" }}>
        Featured Products
      </div>
      {products.map(p => (
        <button key={p.id} onClick={() => onSuggest(`Tell me about the ${p.name}`)}
          className="w-full text-left px-3 py-2.5 transition-all group"
          style={{ background: "var(--navy-800)", border: "1px solid var(--border)" }}>
          <div className="flex items-start justify-between gap-2">
            <div>
              <div className="text-xs font-medium mb-0.5" style={{ color: "var(--text-primary)" }}>
                {p.name}
              </div>
              <div className="mono text-[9px]" style={{ color: "var(--text-muted)" }}>
                {p.brand} · {p.category}
              </div>
            </div>
            <div className="mono text-xs font-bold shrink-0" style={{ color: "#60a5fa" }}>
              {fmtINR(p.price)}
            </div>
          </div>
        </button>
      ))}
    </div>
  );
}

// ── Main Shop page ─────────────────────────────────────────────────────────────
export default function Shop() {
  const navigate = useNavigate();
  const [sessionKey,    setSessionKey]    = useState(null);
  const [sessionId,     setSessionId]     = useState(null);
  const [messages,      setMessages]      = useState([]);
  const [input,         setInput]         = useState("");
  const [sending,       setSending]       = useState(false);
  const [cart,          setCart]          = useState(null);
  const [checkoutLoading, setCheckoutLoading] = useState(false);
  const [paymentDone,   setPaymentDone]   = useState(false);
  const [error,         setError]         = useState(null);
  const chatEndRef  = useRef(null);
  const inputRef    = useRef(null);

  // ── Init session on mount ──────────────────────────────────────────────────
  useEffect(() => {
    let cancelled = false;
    startConversation({ customer_name: "Guest" })
      .then(r => {
        if (cancelled) return;          // StrictMode double-invoke guard
        const { session_key, session_id, initial_message } = r.data;
        setSessionKey(session_key);
        setSessionId(session_id);
        setMessages([{ role: "agent", content: initial_message, id: 0 }]);

        // Check if user arrived via "Ask AI about this" from /store
        const prefill = sessionStorage.getItem("ai_prefill");
        if (prefill) {
          sessionStorage.removeItem("ai_prefill");
          // Pre-populate input so user can review before sending
          setInput(prefill);
        }
      })
      .catch(() => {
        if (!cancelled) setError("Could not connect to the shopping agent. Is the backend running?");
      });
    return () => { cancelled = true; }; // cleanup on StrictMode second mount
  }, []);

  // ── Auto-scroll chat ───────────────────────────────────────────────────────
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // ── Send message ───────────────────────────────────────────────────────────
  const handleSend = useCallback(async (text) => {
    const msg = (text || input).trim();
    if (!msg || !sessionKey || sending) return;
    setInput("");
    setSending(true);
    setError(null);

    // Optimistic: show user message immediately
    const userMsg = { role: "user", content: msg, id: Date.now() };
    setMessages(prev => [...prev, userMsg]);

    try {
      const r = await sendMessage(sessionKey, msg);
      const { reply, cart: updatedCart, tool_calls, checkout_order } = r.data;

      // Show tool calls (for transparency)
      const toolMsgs = (tool_calls || []).map((tc, i) => ({
        role: "tool_call", tool_name: tc.tool_name, content: tc.tool_name, id: Date.now() + i + 1,
      }));

      setMessages(prev => [
        ...prev,
        ...toolMsgs,
        { role: "agent", content: reply, id: Date.now() + 999 },
      ]);

      // Always refresh cart from server — guarantees UI matches DB state
      // (agent may have called add_to_cart, apply_discount_to_cart, remove_from_cart)
      if (updatedCart) {
        setCart(updatedCart);
      }
      // Re-fetch from server to ensure consistency (handles tool-call race conditions)
      getConversationCart(sessionKey)
        .then(r => { if (r.data) setCart(r.data); })
        .catch(() => {}); // silent — the optimistic cart is already shown

      // If checkout order was created, refresh cart and show checkout prompt
      if (checkout_order?.order_created) {
        setMessages(prev => [...prev, {
          role: "system",
          content: "Payment screen is opening…",
          id: Date.now() + 1000,
        }]);
        // Small delay to let the message render, then open checkout
        setTimeout(() => handleRazorpayCheckout(checkout_order), 800);
      }
    } catch (e) {
      setMessages(prev => [...prev, {
        role: "agent",
        content: "I encountered an error. Please try again.",
        id: Date.now() + 9999,
      }]);
      setError(e?.response?.data?.detail || e.message);
    } finally {
      setSending(false);
      inputRef.current?.focus();
    }
  }, [input, sessionKey, sending]);


  // ── Razorpay Standard Checkout ─────────────────────────────────────────────
  const handleRazorpayCheckout = useCallback(async (_prefetchedOrder = null) => {
    if (!sessionKey) return;
    setCheckoutLoading(true);
    try {
      const loaded = await loadRazorpay();
      if (!loaded) { setError("Failed to load payment SDK"); setCheckoutLoading(false); return; }

      // Always call the backend /checkout endpoint — it returns key_id, customer info,
      // and auto-creates the Razorpay order if the agent didn't create one yet.
      // We never use the raw agent tool result directly because it lacks key_id.
      let orderData;
      try {
        const r = await getCheckoutOrder(sessionKey);
        orderData = r.data;
      } catch (checkoutErr) {
        setError(checkoutErr?.response?.data?.detail || "Could not create checkout order.");
        setCheckoutLoading(false);
        return;
      }

      if (!orderData?.razorpay_order_id) {
        setError("No active order found. Add items to your cart first.");
        setCheckoutLoading(false);
        return;
      }

      // key_id comes from the backend — never trust the frontend to know this
      const rzpKey = orderData.key_id;
      if (!rzpKey) {
        setError("Payment configuration error — contact support.");
        setCheckoutLoading(false);
        return;
      }

      const rzp = new window.Razorpay({
        key:         rzpKey,
        order_id:    orderData.razorpay_order_id,
        amount:      orderData.amount_paise,
        currency:    "INR",
        name:        "AI Shop",
        description: "Order via AI Shopping Assistant",
        prefill: {
          name:    orderData.customer_name || "Guest",
          email:   orderData.customer_email || "",
          contact: "",
        },
        theme: { color: "#1e3a5f" },
        modal: {
          ondismiss: () => {
            setCheckoutLoading(false);
            setMessages(prev => [...prev, {
              role: "agent",
              content: "Payment was cancelled. Your cart is still saved — let me know if you'd like to try again.",
              id: Date.now(),
            }]);
          }
        },
        handler: async (response) => {
          // Payment done — verify server-side
          try {
            const verifyRes = await verifyConvPayment(sessionKey, {
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_order_id:   response.razorpay_order_id,
              razorpay_signature:  response.razorpay_signature,
            });
            const { amount_inr, payment_id, order_id, order_db_id } = verifyRes.data;
            setPaymentDone(true);
            setCart(null);
            setCheckoutLoading(false);
            const targetOrderId = order_id || order_db_id || response.razorpay_order_id;
            navigate(`/order-confirmation/${targetOrderId}`);
          } catch (e) {
            setMessages(prev => [...prev, {
              role: "agent",
              content: "Payment was received but verification encountered an issue. Please contact support with your payment ID: " + response.razorpay_payment_id,
              id: Date.now(),
            }]);
            setCheckoutLoading(false);
          }
        },
      });

      rzp.open();
    } catch (e) {
      setError(e?.response?.data?.detail || e.message);
      setCheckoutLoading(false);
    }
  }, [sessionKey]);

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleSend(); }
  };

  const quickPrompts = [
    "I need wireless earbuds under ₹5,000",
    "Show me laptops for programming",
    "What's a good smartwatch?",
    "Give me the best deal on the ProBook Max",
  ];

  return (
    <div className="flex h-full" style={{ background: "var(--navy-950)", minHeight: "calc(100vh - 56px)" }}>

      {/* ── Left: Featured Products ────────────────────────────────────────── */}
      <div className="w-56 shrink-0 overflow-y-auto"
        style={{ borderRight: "1px solid var(--border)" }}>
        <FeaturedProducts onSuggest={(text) => handleSend(text)} />
      </div>

      {/* ── Centre: Chat ───────────────────────────────────────────────────── */}
      <div className="flex-1 flex flex-col min-w-0">

        {/* Header */}
        <div className="px-5 py-3 flex items-center gap-3"
          style={{ borderBottom: "1px solid var(--border)", background: "var(--navy-900)" }}>
          <div className="w-2 h-2 rounded-full" style={{ background: "#4ade80" }} />
          <span className="mono text-[10px] font-bold uppercase tracking-widest" style={{ color: "var(--text-secondary)" }}>
            AI Shopping Assistant
          </span>
          <span className="mono text-[9px] ml-auto" style={{ color: "var(--text-muted)" }}>
            Policy-bounded · Gemini-powered · Razorpay checkout
          </span>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-5 py-4">
          {error && (
            <div className="mb-3 px-3 py-2 mono text-[10px]"
              style={{ background: "#1a0505", border: "1px solid #7f1d1d", color: "#f87171" }}>
              {error}
            </div>
          )}

          {messages.map((msg, i) => <ChatBubble key={msg.id ?? i} msg={msg} />)}

          {sending && (
            <div className="flex justify-start mb-2">
              <div className="px-4 py-2.5" style={{ background: "var(--navy-800)", border: "1px solid var(--border)" }}>
                <div className="flex gap-1">
                  {[0, 1, 2].map(i => (
                    <div key={i} className="w-1.5 h-1.5 rounded-full"
                      style={{ background: "#60a5fa", animation: `pulse 1s ease-in-out ${i * 0.2}s infinite` }} />
                  ))}
                </div>
              </div>
            </div>
          )}

          <div ref={chatEndRef} />
        </div>

        {/* Quick prompts */}
        {messages.length <= 1 && (
          <div className="px-5 pb-3 flex flex-wrap gap-2">
            {quickPrompts.map((p, i) => (
              <button key={i} onClick={() => handleSend(p)}
                className="mono text-[10px] px-3 py-1.5 transition-all"
                style={{ background: "var(--navy-800)", border: "1px solid var(--border)", color: "var(--text-secondary)" }}>
                {p}
              </button>
            ))}
          </div>
        )}

        {/* Input */}
        <div className="px-5 py-3" style={{ borderTop: "1px solid var(--border)", background: "var(--navy-900)" }}>
          <div className="flex gap-2">
            <textarea
              ref={inputRef}
              rows={1}
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask about products, get recommendations, negotiate a deal…"
              disabled={!sessionKey || sending || paymentDone}
              className="flex-1 px-4 py-2.5 text-sm resize-none"
              style={{
                background:   "var(--navy-950)",
                border:       "1px solid var(--border)",
                color:        "var(--text-primary)",
                outline:      "none",
                fontFamily:   "inherit",
                lineHeight:   1.5,
              }}
            />
            <button
              onClick={() => handleSend()}
              disabled={!input.trim() || sending || !sessionKey || paymentDone}
              className="px-4 py-2 mono text-[10px] font-bold uppercase tracking-wider"
              style={{
                background: input.trim() && !sending ? "#1e3a5f" : "var(--navy-800)",
                color:      input.trim() && !sending ? "#60a5fa" : "var(--text-muted)",
                border:     "1px solid var(--border)",
                cursor:     input.trim() && !sending ? "pointer" : "not-allowed",
              }}
            >
              Send
            </button>
          </div>
        </div>
      </div>

      {/* ── Right: Cart ────────────────────────────────────────────────────── */}
      <div className="w-64 shrink-0 flex flex-col"
        style={{ borderLeft: "1px solid var(--border)" }}>
        <div className="px-4 py-3"
          style={{ borderBottom: "1px solid var(--border)", background: "var(--navy-900)" }}>
          <span className="mono text-[10px] font-bold uppercase tracking-widest"
            style={{ color: "var(--text-muted)" }}>Cart</span>
        </div>
        <div className="flex-1 overflow-y-auto">
          <CartPanel
            cart={cart}
            onCheckout={handleRazorpayCheckout}
            checkoutLoading={checkoutLoading}
            paymentDone={paymentDone}
          />
        </div>

        {/* Trust badge */}
        <div className="px-4 py-3" style={{ borderTop: "1px solid var(--border)" }}>
          <div className="mono text-[8px] leading-relaxed" style={{ color: "var(--text-muted)" }}>
            <div className="mb-1 font-bold uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>Trust Layer</div>
            Every discount is policy-validated before being offered. No amount is charged without your explicit confirmation and server-side Razorpay signature verification.
          </div>
        </div>
      </div>
    </div>
  );
}
