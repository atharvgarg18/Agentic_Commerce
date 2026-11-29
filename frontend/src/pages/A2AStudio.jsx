import React, { useState, useRef, useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import { simulateA2A, sendA2AChatMessage, verifyConvPayment } from "../api/client";

function fmtINR(n) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(n || 0);
}

// Load Razorpay checkout.js dynamically
function loadRazorpay() {
  return new Promise((resolve) => {
    if (window.Razorpay) {
      resolve(true);
      return;
    }
    const s = document.createElement("script");
    s.src = "https://checkout.razorpay.com/v1/checkout.js";
    s.onload = () => resolve(true);
    s.onerror = () => resolve(false);
    document.body.appendChild(s);
  });
}

const PERSONA_OPTIONS = [
  {
    key: "startup_tech_lead",
    name: "Startup Tech Lead",
    role: "Engineering Procurement",
    budget: 85000,
    strategy: "balanced",
    icon: "💻",
    desc: "Procuring dev laptop and accessories under ₹85,000 with balanced value negotiation.",
  },
  {
    key: "budget_student",
    name: "Budget Student",
    role: "Student Consumer",
    budget: 5000,
    strategy: "aggressive",
    icon: "🎓",
    desc: "Looking for maximum savings on wireless audio with aggressive counter-bids.",
  },
  {
    key: "enterprise_procurement",
    name: "Enterprise IT Officer",
    role: "Corporate Fleet Buyer",
    budget: 120000,
    strategy: "balanced",
    icon: "🏢",
    desc: "Corporate procurement seeking premium workstation and peripheral bundles.",
  },
  {
    key: "speed_shopper",
    name: "Expedited Buyer",
    role: "Urgent Procurement",
    budget: 45000,
    strategy: "speed_procurement",
    icon: "⚡",
    desc: "Urgent timeline buyer prioritizing fast delivery and instant policy settlement.",
  },
];

const QUICK_PROMPTS = [
  "I need a laptop for programming with 16GB RAM under ₹75,000, negotiate the best deal",
  "Find me wireless earbuds with great bass under ₹4,000 and get me a discount",
  "I need a workstation setup with monitor and accessories under ₹1,20,000",
  "Get me the best deal on headphones with fast delivery under ₹45,000",
];

export default function A2AStudio() {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState("chat"); // "chat" | "arena"

  // ── Chat Mode State ──────────────────────────────────────────────────────────
  const [messages, setMessages] = useState([
    {
      role: "agent",
      id: 1,
      content:
        "👋 Hello! I am your **Autonomous Personal Buyer Agent**. Tell me what equipment or gadgets you need and your budget (e.g., *'I need a programming laptop under ₹75,000'*). I will scan the catalog, find the best items, negotiate policy-approved discounts with the merchant engine on your behalf, and prepare your order for instant Razorpay checkout!",
    },
  ]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [chatStep, setChatStep] = useState(null);
  const [chatSessionKey, setChatSessionKey] = useState(null);
  const [checkoutInProgress, setCheckoutInProgress] = useState(false);
  const messagesEndRef = useRef(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, chatLoading, chatStep]);

  // ── Simulation Arena State ───────────────────────────────────────────────────
  const [selectedPersonaKey, setSelectedPersonaKey] = useState("startup_tech_lead");
  const [customBudget, setCustomBudget] = useState(85000);
  const [maxTurns, setMaxTurns] = useState(4);
  const [simRunning, setSimRunning] = useState(false);
  const [simulationResult, setSimulationResult] = useState(null);
  const [activeJsonTurn, setActiveJsonTurn] = useState(null);
  const [error, setError] = useState(null);

  // ── Send Chat Message ────────────────────────────────────────────────────────
  const handleSendChat = async (overrideText) => {
    const textToSend = overrideText || chatInput;
    if (!textToSend.trim() || chatLoading) return;

    setChatInput("");
    setError(null);

    const userMsg = {
      role: "user",
      id: Date.now(),
      content: textToSend,
    };
    setMessages((prev) => [...prev, userMsg]);
    setChatLoading(true);
    setChatStep("Scanning merchant catalog for optimal items...");

    // Simulate animated step progression
    const timer1 = setTimeout(() => {
      setChatStep("Evaluating specs and bundling compatible accessories...");
    }, 900);
    const timer2 = setTimeout(() => {
      setChatStep("Initiating autonomous A2A negotiation against Merchant Policy Engine...");
    }, 1800);

    try {
      const res = await sendA2AChatMessage({
        message: textToSend,
        session_key: chatSessionKey,
        customer_name: "Personal Shopper",
      });

      clearTimeout(timer1);
      clearTimeout(timer2);

      const data = res.data;
      if (data.session_key) {
        setChatSessionKey(data.session_key);
      }

      const agentMsg = {
        role: "agent",
        id: Date.now() + 1,
        content: data.reply,
        deal: data.deal_found ? data : null,
      };

      setMessages((prev) => [...prev, agentMsg]);
    } catch (err) {
      clearTimeout(timer1);
      clearTimeout(timer2);
      console.error("Chat error:", err);
      setMessages((prev) => [
        ...prev,
        {
          role: "agent",
          id: Date.now() + 1,
          content:
            "⚠️ I encountered an error while negotiating with the merchant engine: " +
            (err?.response?.data?.detail || err.message),
        },
      ]);
    } finally {
      setChatLoading(false);
      setChatStep(null);
    }
  };

  // ── Handle Live Razorpay Checkout ────────────────────────────────────────────
  const handleRazorpayPayment = async (rzpPayload, sessionKey) => {
    if (!rzpPayload) return;
    setCheckoutInProgress(true);

    const loaded = await loadRazorpay();
    if (!loaded) {
      alert("Failed to load Razorpay payment gateway. Please check your network.");
      setCheckoutInProgress(false);
      return;
    }

    const options = {
      key: rzpPayload.key_id,
      amount: rzpPayload.amount_paise,
      currency: "INR",
      name: "AI Agentic Commerce",
      description: "A2A Negotiated Order",
      order_id: rzpPayload.razorpay_order_id,
      prefill: {
        name: rzpPayload.customer_name || "Personal Shopper",
        email: rzpPayload.customer_email || "shopper@ai-procure.io",
      },
      theme: { color: "#2563eb" },
      handler: async (resp) => {
        try {
          const verifyRes = await verifyConvPayment(sessionKey || chatSessionKey, {
            razorpay_payment_id: resp.razorpay_payment_id,
            razorpay_order_id: resp.razorpay_order_id,
            razorpay_signature: resp.razorpay_signature,
          });

          const { order_id, order_db_id } = verifyRes.data || {};
          const targetId = order_id || order_db_id || resp.razorpay_order_id;
          // Immediately redirect to Order Confirmation Page
          navigate(`/order-confirmation/${targetId}`);
        } catch (e) {
          alert("Payment signature verification failed. Please contact support.");
        } finally {
          setCheckoutInProgress(false);
        }
      },
      modal: {
        ondismiss: () => setCheckoutInProgress(false),
      },
    };

    const rzp = new window.Razorpay(options);
    rzp.open();
  };

  // ── Simulation Arena Runner ──────────────────────────────────────────────────
  const handleRunSimulation = async () => {
    try {
      setSimRunning(true);
      setError(null);
      setSimulationResult(null);
      setActiveJsonTurn(null);

      const res = await simulateA2A({
        persona_key: selectedPersonaKey,
        custom_budget: Number(customBudget),
        max_turns: Number(maxTurns),
      });

      setSimulationResult(res.data);
    } catch (err) {
      console.error("Simulation error:", err);
      setError(err?.response?.data?.detail || "Failed to execute A2A simulation.");
    } finally {
      setSimRunning(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      {/* ── Top Header ────────────────────────────────────────── */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mb-6 pb-6 border-b border-slate-800">
        <div>
          <div className="flex items-center gap-2 mb-1.5 flex-wrap">
            <h1 className="text-2xl font-bold text-slate-100">AI Personal Buyer & A2A Studio</h1>
            <span
              className="mono text-[10px] uppercase tracking-wider px-2 py-0.5 rounded font-semibold"
              style={{ background: "#1a2f1a", color: "#4ade80", border: "1px solid #14532d" }}
            >
              Phase 3 • Autonomous Commerce
            </span>
          </div>
          <p className="text-sm text-slate-400 max-w-2xl leading-relaxed">
            Delegate procurement to your autonomous AI Buyer Agent. Specify what you need and your budget; your agent discovers catalog items, negotiates multi-turn discounts with the merchant engine, and checks out directly via Razorpay.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {/* Mode Switcher Tabs */}
          <div className="p-1 rounded bg-slate-900 border border-slate-800 flex items-center gap-1">
            <button
              onClick={() => setActiveTab("chat")}
              className={`px-3 py-1.5 rounded text-xs font-semibold transition-colors flex items-center gap-1.5 ${
                activeTab === "chat"
                  ? "bg-blue-600 text-white shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
              </svg>
              <span>Chat with Buyer Agent</span>
            </button>
            <button
              onClick={() => setActiveTab("arena")}
              className={`px-3 py-1.5 rounded text-xs font-semibold transition-colors flex items-center gap-1.5 ${
                activeTab === "arena"
                  ? "bg-blue-600 text-white shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
              </svg>
              <span>Autonomous Arena</span>
            </button>
          </div>
        </div>
      </div>

      {/* ══════════════════════════════════════════════════════════════
          MODE 1: CONVERSATIONAL AI BUYER CHAT
         ══════════════════════════════════════════════════════════════ */}
      {activeTab === "chat" && (
        <div className="card rounded-lg border border-slate-800 overflow-hidden flex flex-col h-[760px] bg-slate-950/60 shadow-2xl">
          {/* Chat Header */}
          <div className="p-4 border-b border-slate-800 bg-slate-900/80 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-full bg-blue-500/20 border border-blue-500/40 flex items-center justify-center text-blue-400">
                <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 11V7a4 4 0 00-8 0v4M5 9h14l1 12H4L5 9z" />
                </svg>
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-bold text-slate-100">Personal AI Buyer Agent</span>
                  <span className="mono text-[10px] px-1.5 py-0.2 rounded bg-emerald-950 text-emerald-400 border border-emerald-800 font-semibold">
                    Autonomous Negotiator
                  </span>
                </div>
                <div className="text-[11px] text-slate-400">
                  Backed by Razorpay Checkout • Policy-Bounded Merchant Negotiation
                </div>
              </div>
            </div>
            {chatSessionKey && (
              <span className="mono text-[10px] text-slate-500 hidden sm:inline-block">
                Session: {chatSessionKey.slice(0, 10)}...
              </span>
            )}
          </div>

          {/* Messages Feed */}
          <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-6">
            {messages.map((msg) => {
              const isUser = msg.role === "user";
              return (
                <div key={msg.id} className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
                  {!isUser && (
                    <div className="w-8 h-8 rounded-full bg-blue-500/20 border border-blue-500/40 flex items-center justify-center text-blue-400 shrink-0 mt-1">
                      🤖
                    </div>
                  )}

                  <div className={`max-w-2xl space-y-3 ${isUser ? "items-end" : "items-start"}`}>
                    <div
                      className={`p-4 rounded-lg text-sm leading-relaxed ${
                        isUser
                          ? "bg-blue-600 text-white rounded-br-none shadow-md shadow-blue-500/10"
                          : "bg-slate-900 border border-slate-800 text-slate-200 rounded-bl-none"
                      }`}
                    >
                      <div className="whitespace-pre-wrap">{msg.content}</div>
                    </div>

                    {/* Rich Deal Card inside Chat if deal exists */}
                    {!isUser && msg.deal && msg.deal.deal_found && (
                      <div className="card rounded-lg p-5 border-2 border-emerald-500/40 bg-gradient-to-br from-emerald-950/20 via-slate-900 to-slate-900 shadow-xl space-y-4 animate-fadeIn">
                        <div className="flex items-center justify-between pb-3 border-b border-slate-800">
                          <div className="flex items-center gap-2">
                            <span className="w-2 h-2 rounded-full bg-emerald-400" />
                            <span className="mono text-xs uppercase font-bold text-emerald-400">
                              Agreed Purchase Contract
                            </span>
                          </div>
                          <span className="mono text-[11px] px-2 py-0.5 rounded bg-emerald-950 text-emerald-300 border border-emerald-800 font-semibold">
                            Saved {msg.deal.negotiation_summary?.discount_percentage}%
                          </span>
                        </div>

                        {/* Items in negotiated cart */}
                        <div className="divide-y divide-slate-800/80">
                          {msg.deal.items?.map((item, i) => (
                            <div key={i} className="py-2.5 first:pt-0 last:pb-0 flex items-center justify-between text-xs">
                              <div>
                                <span className="font-semibold text-slate-200">{item.name}</span>
                                <div className="text-[11px] text-slate-400">
                                  Qty: {item.quantity} • List: {fmtINR(item.unit_price)}
                                </div>
                              </div>
                              <div className="text-right">
                                <span className="mono font-bold text-slate-100">
                                  {fmtINR(item.final_unit_price * item.quantity)}
                                </span>
                                <div className="mono text-[10px] text-emerald-400">
                                  -{item.discount_percent}% applied
                                </div>
                              </div>
                            </div>
                          ))}
                        </div>

                        {/* Price Summary Breakdown */}
                        <div className="pt-3 border-t border-slate-800 text-xs space-y-1.5">
                          <div className="flex justify-between text-slate-400">
                            <span>Original Subtotal:</span>
                            <span className="mono line-through">{fmtINR(msg.deal.negotiation_summary?.original_subtotal)}</span>
                          </div>
                          <div className="flex justify-between text-emerald-400 font-semibold">
                            <span>Negotiated Savings:</span>
                            <span className="mono">-{fmtINR(msg.deal.negotiation_summary?.negotiated_savings)}</span>
                          </div>
                          <div className="flex justify-between items-baseline pt-2 border-t border-slate-800">
                            <span className="text-sm font-bold text-slate-100">Payable Total:</span>
                            <span className="mono text-xl font-extrabold text-blue-400">
                              {fmtINR(msg.deal.negotiation_summary?.final_amount_inr)}
                            </span>
                          </div>
                        </div>

                        {/* Direct Razorpay Checkout Action */}
                        <div className="pt-2">
                          <button
                            onClick={() => handleRazorpayPayment(msg.deal.razorpay, msg.deal.session_key)}
                            disabled={checkoutInProgress}
                            className="w-full py-3 px-4 rounded bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white text-xs uppercase font-bold tracking-wider transition-all shadow-lg shadow-blue-500/25 flex items-center justify-center gap-2"
                          >
                            {checkoutInProgress ? (
                              <>
                                <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                                <span>Opening Razorpay Gateway...</span>
                              </>
                            ) : (
                              <>
                                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 9V7a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2m2 4h10a2 2 0 002-2v-6a2 2 0 00-2-2H9a2 2 0 00-2 2v6a2 2 0 002 2zm7-5a2 2 0 11-4 0 2 2 0 014 0z" />
                                </svg>
                                <span>Pay {fmtINR(msg.deal.negotiation_summary?.final_amount_inr)} with Razorpay</span>
                              </>
                            )}
                          </button>
                          <div className="flex items-center justify-center gap-2 mt-2 text-[10px] text-slate-400">
                            <span>🔒 Secure Checkout</span>
                            <span>•</span>
                            <span>Test Mode Razorpay Verified</span>
                            <span>•</span>
                            <span>Instant Order Confirmation</span>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>

                  {isUser && (
                    <div className="w-8 h-8 rounded-full bg-slate-700 flex items-center justify-center text-slate-200 shrink-0 mt-1">
                      👤
                    </div>
                  )}
                </div>
              );
            })}

            {/* Agent Live Thinking Indicator */}
            {chatLoading && (
              <div className="flex gap-3 justify-start items-center animate-fadeIn">
                <div className="w-8 h-8 rounded-full bg-blue-500/20 border border-blue-500/40 flex items-center justify-center text-blue-400 shrink-0">
                  🤖
                </div>
                <div className="p-3.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-blue-300 flex items-center gap-3">
                  <div className="w-4 h-4 border-2 border-blue-400/30 border-t-blue-400 rounded-full animate-spin shrink-0" />
                  <span className="mono">{chatStep || "AI Buyer Agent reasoning..."}</span>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Quick Prompts Bar */}
          <div className="px-4 py-2 bg-slate-900/60 border-t border-slate-800/80 flex items-center gap-2 overflow-x-auto">
            <span className="text-[10px] uppercase font-bold text-slate-500 shrink-0">Quick Missions:</span>
            {QUICK_PROMPTS.map((prompt, i) => (
              <button
                key={i}
                onClick={() => handleSendChat(prompt)}
                disabled={chatLoading}
                className="mono text-[11px] px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 whitespace-nowrap transition-colors"
              >
                {prompt.length > 45 ? prompt.slice(0, 45) + "..." : prompt}
              </button>
            ))}
          </div>

          {/* Chat Input Bar */}
          <div className="p-4 border-t border-slate-800 bg-slate-900/90 flex items-center gap-3">
            <input
              type="text"
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSendChat();
                }
              }}
              placeholder="Tell your buyer agent what you need and budget (e.g. 'Laptop with 16GB RAM under 70k, best deal')..."
              className="flex-1 bg-slate-950 border border-slate-700 rounded-lg px-4 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500"
              disabled={chatLoading}
            />
            <button
              onClick={() => handleSendChat()}
              disabled={chatLoading || !chatInput.trim()}
              className="px-5 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:bg-slate-800 disabled:text-slate-500 text-white text-xs font-bold uppercase tracking-wider transition-colors flex items-center gap-1.5"
            >
              <span>Negotiate</span>
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M14 5l7 7m0 0l-7 7m7-7H3" />
              </svg>
            </button>
          </div>
        </div>
      )}

      {/* ══════════════════════════════════════════════════════════════
          MODE 2: AUTONOMOUS SIMULATION ARENA (DUAL-AGENT SPLIT)
         ══════════════════════════════════════════════════════════════ */}
      {activeTab === "arena" && (
        <div className="space-y-8 animate-fadeIn">
          {/* Persona Selection */}
          <div>
            <h2 className="text-xs uppercase tracking-wider font-bold text-slate-400 mb-3">
              1. Select Autonomous Buyer Persona
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {PERSONA_OPTIONS.map((persona) => {
                const isSelected = persona.key === selectedPersonaKey;
                return (
                  <button
                    key={persona.key}
                    onClick={() => {
                      setSelectedPersonaKey(persona.key);
                      setCustomBudget(persona.budget);
                    }}
                    className={`p-4 rounded-lg text-left transition-all border ${
                      isSelected
                        ? "bg-blue-950/40 border-blue-500 shadow-lg shadow-blue-500/10"
                        : "bg-slate-900/50 border-slate-800 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-2xl">{persona.icon}</span>
                      <span
                        className={`mono text-[10px] px-1.5 py-0.5 rounded uppercase font-semibold ${
                          isSelected
                            ? "bg-blue-900 text-blue-300 border border-blue-700"
                            : "bg-slate-800 text-slate-400"
                        }`}
                      >
                        {persona.strategy}
                      </span>
                    </div>
                    <div className="font-semibold text-sm text-slate-200">{persona.name}</div>
                    <div className="text-[11px] text-slate-400 mb-2">{persona.role}</div>
                    <p className="text-[11px] text-slate-500 leading-relaxed mb-3">{persona.desc}</p>
                    <div className="mono text-xs font-bold text-blue-400">
                      Target: {fmtINR(persona.budget)}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Configuration Parameters & Launch Bar */}
          <div className="card rounded-lg p-6 border border-slate-800">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-6 items-center">
              <div>
                <label className="text-xs uppercase tracking-wider font-semibold text-slate-400 block mb-1">
                  Procurement Budget (INR)
                </label>
                <div className="relative">
                  <span className="absolute left-3 top-2.5 text-slate-500 text-xs">₹</span>
                  <input
                    type="number"
                    value={customBudget}
                    onChange={(e) => setCustomBudget(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-700 rounded px-3 py-2 pl-7 text-sm mono text-slate-100 focus:outline-none focus:border-blue-500"
                  />
                </div>
              </div>

              <div>
                <label className="text-xs uppercase tracking-wider font-semibold text-slate-400 block mb-1">
                  Max Negotiation Rounds
                </label>
                <select
                  value={maxTurns}
                  onChange={(e) => setMaxTurns(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded px-3 py-2 text-sm mono text-slate-100 focus:outline-none focus:border-blue-500"
                >
                  <option value={2}>2 Rounds (Rapid)</option>
                  <option value={3}>3 Rounds (Standard)</option>
                  <option value={4}>4 Rounds (Comprehensive)</option>
                  <option value={6}>6 Rounds (Extended Bargain)</option>
                </select>
              </div>

              <div className="flex flex-col justify-end">
                <button
                  onClick={handleRunSimulation}
                  disabled={simRunning}
                  className={`w-full py-3 px-4 rounded text-xs uppercase font-bold tracking-wider transition-all flex items-center justify-center gap-2 ${
                    simRunning
                      ? "bg-blue-900 text-blue-300 cursor-not-allowed"
                      : "bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white shadow-lg shadow-blue-500/20"
                  }`}
                >
                  {simRunning ? (
                    <>
                      <div className="w-4 h-4 border-2 border-blue-300/30 border-t-blue-300 rounded-full animate-spin" />
                      <span>Agents Negotiating...</span>
                    </>
                  ) : (
                    <>
                      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
                      </svg>
                      <span>Launch Autonomous A2A Negotiation</span>
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>

          {error && (
            <div className="p-4 rounded bg-red-950/40 border border-red-800 text-red-300 text-xs">
              {error}
            </div>
          )}

          {/* Simulation Output */}
          {simulationResult && (
            <div className="space-y-6">
              <div className="card rounded-lg p-6 border border-slate-800 bg-gradient-to-r from-slate-900 via-navy-900 to-slate-900">
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="w-2.5 h-2.5 rounded-full bg-emerald-400 animate-pulse" />
                      <span className="mono text-xs uppercase tracking-wider font-semibold text-emerald-400">
                        {simulationResult.deal_settled ? "Deal Settled & Executed" : "Negotiation Ended"}
                      </span>
                      <span className="mono text-xs text-slate-500">•</span>
                      <span className="mono text-xs text-slate-400">
                        {simulationResult.turns_count} Turn(s)
                      </span>
                    </div>
                    <h3 className="text-lg font-bold text-slate-100 mt-1">
                      {simulationResult.buyer_persona?.name} vs. Merchant Policy Engine
                    </h3>
                    <p className="text-xs text-slate-400 mt-0.5">
                      {simulationResult.target_selection?.rationale}
                    </p>
                  </div>

                  {simulationResult.deal_settled && simulationResult.settlement_contract && (
                    <div className="flex flex-col items-start sm:items-end">
                      <span className="mono text-xs text-slate-400">Agreed Settlement Amount</span>
                      <div className="mono text-2xl font-extrabold text-blue-400">
                        {fmtINR(simulationResult.settlement_contract.final_amount_inr)}
                      </div>
                      <span className="mono text-[11px] text-emerald-400 font-semibold">
                        Saved {simulationResult.settlement_contract.discount_percentage}% (
                        {fmtINR(simulationResult.settlement_contract.negotiated_discount_total)})
                      </span>
                    </div>
                  )}
                </div>
              </div>

              {/* Stepper */}
              <div className="space-y-4">
                {simulationResult.transcript?.map((step, idx) => {
                  const bp = step.buyer_proposal;
                  const mr = step.merchant_response;
                  const bd = step.buyer_decision;
                  const isAccepted = mr.status === "accepted" || bd.decision === "accept";

                  return (
                    <div key={idx} className="card rounded-lg p-5 border border-slate-800">
                      <div className="flex items-center justify-between mb-4 pb-2 border-b border-slate-800">
                        <div className="flex items-center gap-2">
                          <span className="mono text-xs px-2 py-0.5 rounded bg-blue-950 text-blue-300 font-bold border border-blue-800">
                            TURN {step.turn}
                          </span>
                          <span
                            className={`mono text-[10px] px-2 py-0.5 rounded uppercase font-semibold ${
                              isAccepted
                                ? "bg-emerald-950 text-emerald-400 border border-emerald-800"
                                : "bg-amber-950 text-amber-400 border border-amber-800"
                            }`}
                          >
                            {mr.status.replace("_", " ")}
                          </span>
                        </div>

                        <button
                          onClick={() => setActiveJsonTurn(activeJsonTurn === idx ? null : idx)}
                          className="mono text-[11px] text-slate-400 hover:text-slate-200"
                        >
                          {activeJsonTurn === idx ? "Hide JSON" : "Inspect Protocol JSON"}
                        </button>
                      </div>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                        <div className="p-3.5 rounded bg-slate-950/60 border border-blue-900/30">
                          <div className="flex justify-between font-bold text-blue-300 mb-1">
                            <span>Buyer Proposal</span>
                            <span>Req: -{bp.requested_discount_percent}%</span>
                          </div>
                          <p className="text-slate-300 italic mb-2">"{bp.rationale}"</p>
                          <div className="flex justify-between text-slate-400">
                            <span>Requested Total:</span>
                            <span className="mono font-semibold text-slate-200">{fmtINR(bp.proposed_final_total)}</span>
                          </div>
                        </div>

                        <div className="p-3.5 rounded bg-slate-950/60 border border-slate-800">
                          <div className="flex justify-between font-bold text-amber-300 mb-1">
                            <span>Merchant Counter</span>
                            <span>Offered: -{mr.offered_discount_percent}%</span>
                          </div>
                          <p className="text-slate-300 mb-2">{mr.merchant_notes}</p>
                          <div className="flex justify-between text-slate-400">
                            <span>Counter Total:</span>
                            <span className="mono font-semibold text-slate-200">{fmtINR(mr.offered_final_total)}</span>
                          </div>
                        </div>
                      </div>

                      {activeJsonTurn === idx && (
                        <div className="mt-4 pt-4 border-t border-slate-800">
                          <pre className="mono text-[10px] p-3 rounded bg-slate-950 text-slate-300 overflow-x-auto border border-slate-800">
                            {JSON.stringify(step, null, 2)}
                          </pre>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>

              {/* Settlement Order Card */}
              {simulationResult.settlement_contract && simulationResult.executed_order && (
                <div className="card rounded-lg p-6 border-2 border-emerald-500/40 bg-gradient-to-br from-emerald-950/20 via-slate-900 to-slate-900 shadow-2xl">
                  <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
                    <div>
                      <h3 className="text-lg font-bold text-slate-100">
                        Autonomous Deal Executed with HMAC Proof
                      </h3>
                      <p className="text-xs text-slate-400 mt-0.5">
                        Order #{simulationResult.executed_order.order_id} recorded in ledger.
                      </p>
                    </div>

                    <button
                      onClick={() =>
                        navigate(
                          `/order-confirmation/${
                            simulationResult.executed_order.order_id ||
                            simulationResult.executed_order.razorpay_order_id
                          }`
                        )
                      }
                      className="px-4 py-2 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs uppercase tracking-wider transition-colors"
                    >
                      Open Order Confirmation Page →
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
