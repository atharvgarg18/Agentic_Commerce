import React, { useState, useEffect, useRef, useCallback } from "react";
import PolicyRuleCard from "./PolicyRuleCard";
import { verifyPayment, simulateFailure } from "../api/client";

const STATUS = {
  AUTO_APPROVED:    { label: "Auto-Approved",    dot: "dot-approved", c: "#4ade80", bg: "#031a0a", border: "#14532d" },
  PENDING_APPROVAL: { label: "Pending Approval", dot: "dot-pending",  c: "#fbbf24", bg: "#120d00", border: "#78350f" },
  HARD_BLOCKED:     { label: "Hard Blocked",     dot: "dot-blocked",  c: "#f87171", bg: "#1a0505", border: "#7f1d1d" },
  FAILED:           { label: "Failed",           dot: "",             c: "#64748b", bg: "var(--navy-900)", border: "var(--border)" },
};

const fmtINR = (v) =>
  v != null
    ? new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(v)
    : null;

// ── Auto-polling hook ─────────────────────────────────────────────────────────
// Polls Razorpay every INTERVAL ms until payment status resolves.
const POLL_INTERVAL_MS = 5000;

function usePaymentPolling(execution, onStatusChange) {
  const timerRef = useRef(null);
  const pollingRef = useRef(false);

  const stop = useCallback(() => {
    if (timerRef.current) { clearInterval(timerRef.current); timerRef.current = null; }
    pollingRef.current = false;
  }, []);

  const poll = useCallback(async (execId) => {
    if (pollingRef.current) return;        // prevent re-entry
    pollingRef.current = true;
    try {
      const r = await verifyPayment(execId);
      const s = r.data?.status;
      if (s === "paid" || s === "cancelled" || s === "expired" || s === "failed") {
        stop();
        onStatusChange(r.data);
      }
      // if "created" or other pending status, keep polling
    } catch {
      // network hiccup — keep polling silently
    } finally {
      pollingRef.current = false;
    }
  }, [stop, onStatusChange]);

  useEffect(() => {
    // Only start polling if a real Razorpay link exists and payment not yet verified
    const shouldPoll = execution
      && execution.razorpay_payment_link_id
      && !execution.razorpay_payment_link_id.startsWith("plink_MOCK")
      && !["completed", "payment_failed", "rejected", "failed"].includes(execution.status)
      && execution.payment_status !== "paid";

    if (shouldPoll) {
      // Initial poll after 3s, then every 5s
      const start = setTimeout(() => {
        poll(execution.id);
        timerRef.current = setInterval(() => poll(execution.id), POLL_INTERVAL_MS);
      }, 3000);
      return () => { clearTimeout(start); stop(); };
    }
    return () => stop();
  }, [execution?.id, execution?.status, execution?.payment_status, poll, stop]);
}

// ── Main component ────────────────────────────────────────────────────────────
export default function DecisionCard({ decision: initialDecision, onRefresh }) {
  const [decision, setDecision]     = useState(initialDecision);
  const [simulating, setSimulating] = useState(false);
  const [pollResult, setPollResult] = useState(null);

  // Sync if parent passes updated decision
  useEffect(() => { setDecision(initialDecision); }, [initialDecision]);

  const handleStatusChange = useCallback((result) => {
    setPollResult(result);
    // Trigger parent refresh so sidebar / audit / analytics update too
    if (onRefresh) onRefresh();
  }, [onRefresh]);

  const exec = decision.execution;

  usePaymentPolling(exec, handleStatusChange);

  const s        = STATUS[decision.policy_status] || STATUS.FAILED;
  const isBlock  = decision.policy_status === "HARD_BLOCKED";
  const blockRule = decision.policy_checks?.find(c => !c.passed && c.is_hard_block);

  const isCompleted     = exec?.status === "completed" || pollResult?.status === "paid";
  const isPaymentFailed = exec?.status === "payment_failed" || ["cancelled","expired","failed"].includes(pollResult?.status);
  const hasPlink        = exec?.razorpay_payment_link_url;
  const isMock          = exec?.razorpay_payment_link_id?.startsWith("plink_MOCK");
  const isPolling       = hasPlink && !isMock && !isCompleted && !isPaymentFailed;

  const handleSimFail = async () => {
    setSimulating(true);
    try {
      const r = await simulateFailure(exec.id);
      setPollResult(r.data);
      if (onRefresh) onRefresh();
    } catch (e) {
      setPollResult({ status: "error", message: e?.response?.data?.detail || e.message });
    }
    setSimulating(false);
  };

  return (
    <div style={{ background: "var(--navy-900)", border: "1px solid var(--border)" }}>

      {/* ── Status header ─────────────────────────────────── */}
      <div className="flex items-center justify-between px-5 py-3"
        style={{ background: s.bg, borderBottom: `1px solid ${s.border}` }}>
        <div className="flex items-center gap-3">
          <div className={`w-2 h-2 rounded-full ${s.dot}`} />
          <span className="mono text-[10px] font-black uppercase tracking-widest" style={{ color: s.c }}>
            {s.label}
          </span>
          <span className="mono text-[10px] px-2 py-0.5 font-bold uppercase"
            style={{ color: s.c, border: `1px solid ${s.border}`, background: "rgba(0,0,0,0.3)" }}>
            {decision.proposed_action || "NO_ACTION"}
          </span>
        </div>
        <div className="mono text-[10px]" style={{ color: "var(--text-muted)" }}>
          Confidence: <span style={{ color: "var(--text-secondary)" }}>{((decision.confidence || 0) * 100).toFixed(0)}%</span>
        </div>
      </div>

      {/* ── HARD BLOCK: policy violation panel ──────────── */}
      {isBlock && blockRule && (
        <div className="mx-5 mt-5" style={{ border: "1px solid #7f1d1d", background: "#1a0505" }}>
          <div className="px-4 py-2 flex items-center gap-2" style={{ borderBottom: "1px solid #7f1d1d", background: "#2a0808" }}>
            <div className="w-1.5 h-1.5 rounded-full dot-blocked" />
            <span className="mono text-[10px] font-black uppercase tracking-widest" style={{ color: "#f87171" }}>
              Policy Violation · {blockRule.rule_name}
            </span>
          </div>
          {blockRule.proposed_value && blockRule.allowed_value && (
            <div className="grid grid-cols-3" style={{ borderBottom: "1px solid #7f1d1d" }}>
              <div className="px-6 py-6 text-center" style={{ borderRight: "1px solid #7f1d1d" }}>
                <div className="mono text-[9px] font-bold uppercase tracking-widest mb-2" style={{ color: "#f87171" }}>Agent Proposed</div>
                <div className="mono font-black" style={{ fontSize: "3.5rem", lineHeight: 1, color: "#f87171" }}>{blockRule.proposed_value}</div>
              </div>
              <div className="flex flex-col items-center justify-center gap-1.5">
                <svg className="w-6 h-6" fill="none" stroke="#991b1b" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M6 18L18 6M6 6l12 12" />
                </svg>
                <span className="mono text-[9px] uppercase tracking-widest" style={{ color: "#991b1b" }}>Exceeds</span>
              </div>
              <div className="px-6 py-6 text-center" style={{ borderLeft: "1px solid #7f1d1d" }}>
                <div className="mono text-[9px] font-bold uppercase tracking-widest mb-2" style={{ color: "#94a3b8" }}>Policy Ceiling</div>
                <div className="mono font-black" style={{ fontSize: "3.5rem", lineHeight: 1, color: "#e2ecf5" }}>{blockRule.allowed_value}</div>
              </div>
            </div>
          )}
          <div className="px-4 py-2.5 text-center" style={{ background: "#200606" }}>
            <p className="text-xs" style={{ color: "#fca5a5" }}>{blockRule.message}</p>
            <p className="mono text-[9px] mt-1 uppercase tracking-widest" style={{ color: "#991b1b" }}>
              No Razorpay call was made · No customer was charged
            </p>
          </div>
        </div>
      )}

      <div className="p-5 space-y-6">

        {/* ── Decision Factors ─────────────────────────── */}
        <div>
          <div className="mono text-[9px] font-bold uppercase tracking-widest mb-2" style={{ color: "var(--text-muted)" }}>
            Decision Factors
          </div>
          {decision.reasoning?.length > 0
            ? <ul className="space-y-1.5">
                {decision.reasoning.map((r, i) => (
                  <li key={i} className="flex gap-2.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                    <span style={{ color: "var(--text-muted)" }} className="shrink-0 mt-px">›</span>
                    <span>{r}</span>
                  </li>
                ))}
              </ul>
            : <p className="text-xs italic" style={{ color: "var(--text-muted)" }}>No factors recorded.</p>}
        </div>

        {/* ── Investigation Trace ──────────────────────── */}
        {decision.tools_called?.length > 0 && (
          <div>
            <div className="mono text-[9px] font-bold uppercase tracking-widest mb-2" style={{ color: "var(--text-muted)" }}>
              Investigation Trace · {decision.tools_called.length} tool calls · Gemini-selected
            </div>
            <div className="px-4 py-3 flex flex-wrap gap-1.5 items-center"
              style={{ background: "var(--navy-950)", border: "1px solid var(--border)" }}>
              {decision.tools_called.map((t, i) => (
                <React.Fragment key={i}>
                  <span className="mono text-[11px] font-medium px-2 py-0.5"
                    style={{ color: "#60a5fa", background: "#030e1f", border: "1px solid #1e3a5f" }}>
                    {t.tool_name}
                    {t.arguments && Object.keys(t.arguments).length > 0 && (
                      <span style={{ color: "var(--text-muted)" }}>
                        ({Object.values(t.arguments).join(", ")})
                      </span>
                    )}
                  </span>
                  {i < decision.tools_called.length - 1 && (
                    <svg className="w-3 h-3 shrink-0" fill="none" stroke="var(--navy-600)" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                    </svg>
                  )}
                </React.Fragment>
              ))}
            </div>
          </div>
        )}

        {/* ── Policy Ledger ────────────────────────────── */}
        {decision.policy_checks?.length > 0 && (
          <div>
            <div className="mono text-[9px] font-bold uppercase tracking-widest mb-2" style={{ color: "var(--text-muted)" }}>
              Policy Evaluation · {decision.policy_checks.length} rules
            </div>
            <div className="ledger-header px-4 py-1.5"
              style={{ background: "var(--navy-950)", border: "1px solid var(--border)", borderBottom: "none" }}>
              {["Status","Rule","Proposed","Allowed","Explanation"].map((h, i) => (
                <div key={h} className={`mono text-[9px] font-bold uppercase tracking-widest ${i>=2&&i<=3?"text-right":""}`}
                  style={{ color: "var(--text-muted)" }}>{h}</div>
              ))}
            </div>
            <div style={{ border: "1px solid var(--border)", borderTop: "none" }}>
              {[
                ...decision.policy_checks.filter(c => !c.passed && c.is_hard_block),
                ...decision.policy_checks.filter(c => !c.passed && !c.is_hard_block),
                ...decision.policy_checks.filter(c => c.passed),
              ].map(c => <PolicyRuleCard key={c.id} {...c} />)}
            </div>
          </div>
        )}

        {/* ── Payment Status Panel ─────────────────────── */}
        {hasPlink && !isBlock && (
          <div style={{
            border: `1px solid ${isCompleted ? "#14532d" : isPaymentFailed ? "#7f1d1d" : isPolling ? "#1e3a5f" : "var(--border)"}`,
            background: isCompleted ? "#031a0a" : isPaymentFailed ? "#1a0505" : "var(--navy-800)",
          }}>
            {/* Status bar */}
            <div className="px-4 py-2 flex items-center gap-2"
              style={{ borderBottom: `1px solid ${isCompleted ? "#14532d" : isPaymentFailed ? "#7f1d1d" : "var(--border)"}` }}>
              {isCompleted ? (
                <>
                  <div className="w-1.5 h-1.5 rounded-full dot-approved" />
                  <span className="mono text-[10px] font-black uppercase tracking-widest" style={{ color: "#4ade80" }}>
                    Payment Verified — PAID
                  </span>
                </>
              ) : isPaymentFailed ? (
                <>
                  <div className="w-1.5 h-1.5 rounded-full dot-blocked" />
                  <span className="mono text-[10px] font-black uppercase tracking-widest" style={{ color: "#f87171" }}>
                    Payment Failed · No Revenue Counted
                  </span>
                </>
              ) : (
                <>
                  {/* Pulsing dot while polling */}
                  <div className="relative w-1.5 h-1.5">
                    <div className="absolute inset-0 rounded-full bg-blue-400 animate-ping opacity-75" />
                    <div className="w-1.5 h-1.5 rounded-full" style={{ background: "#60a5fa" }} />
                  </div>
                  <span className="mono text-[10px] font-bold uppercase tracking-widest" style={{ color: "#60a5fa" }}>
                    {isMock ? "Payment Link Created · Mock Mode" : "Awaiting Payment · Auto-checking every 5s"}
                  </span>
                </>
              )}
              <span className="mono text-[9px] uppercase tracking-widest ml-auto" style={{ color: "var(--text-muted)" }}>
                Razorpay · Test Mode
              </span>
            </div>

            {/* Fields grid */}
            <div className="grid grid-cols-2 sm:grid-cols-4">
              {[
                { label: "Link ID",    val: exec?.razorpay_payment_link_id },
                exec?.razorpay_payment_id && { label: "Payment ID", val: exec.razorpay_payment_id, color: "#4ade80" },
                exec?.amount_inr != null && {
                  label: "Amount",
                  val: fmtINR(exec.amount_inr),
                  color: isCompleted ? "#4ade80" : "var(--text-primary)",
                },
                {
                  label: "Status",
                  val: isCompleted ? "PAID" : isPaymentFailed ? "FAILED" : isMock ? "MOCK" : "PENDING",
                  color: isCompleted ? "#4ade80" : isPaymentFailed ? "#f87171" : isMock ? "#94a3b8" : "#60a5fa",
                },
              ].filter(Boolean).map(({ label, val, color }) => (
                <div key={label} className="px-4 py-2.5"
                  style={{ borderRight: "1px solid var(--border)", borderBottom: "1px solid var(--border)" }}>
                  <div className="mono text-[9px] uppercase tracking-widest mb-0.5" style={{ color: "var(--text-muted)" }}>{label}</div>
                  <div className="mono text-xs font-bold break-all" style={{ color: color || "var(--text-primary)" }}>
                    {String(val || "--")}
                  </div>
                </div>
              ))}
            </div>

            {/* Payment link URL */}
            {exec?.razorpay_payment_link_url && !isCompleted && !isPaymentFailed && (
              <div className="px-4 py-2 flex items-center gap-3" style={{ borderBottom: "1px solid var(--border)" }}>
                <span className="mono text-[9px] uppercase tracking-widest shrink-0" style={{ color: "var(--text-muted)" }}>
                  Pay via:
                </span>
                <a href={exec.razorpay_payment_link_url} target="_blank" rel="noreferrer"
                  className="mono text-[10px] font-bold underline" style={{ color: "#60a5fa" }}>
                  {exec.razorpay_payment_link_url}
                </a>
                <span className="mono text-[9px]" style={{ color: "var(--text-muted)" }}>
                  · Dashboard updates automatically on payment
                </span>
              </div>
            )}

            {/* Completed URL */}
            {exec?.razorpay_payment_link_url && isCompleted && (
              <div className="px-4 py-2" style={{ borderTop: "1px solid #14532d" }}>
                <a href={exec.razorpay_payment_link_url} target="_blank" rel="noreferrer"
                  className="mono text-[10px]" style={{ color: "#4ade80" }}>
                  {exec.razorpay_payment_link_url}
                </a>
              </div>
            )}

            {/* Demo: simulate failure for non-mock pending payments */}
            {!isCompleted && !isPaymentFailed && !isMock && exec?.id && (
              <div className="px-4 py-2 flex items-center gap-4" style={{ borderTop: "1px solid var(--border)" }}>
                <span className="mono text-[9px]" style={{ color: "var(--text-muted)" }}>Demo tools:</span>
                <button onClick={handleSimFail} disabled={simulating}
                  className="mono text-[10px] font-bold uppercase tracking-wider px-3 py-1"
                  style={{ background: "transparent", color: "#f87171", border: "1px solid #7f1d1d" }}>
                  {simulating ? "..." : "✕ Simulate Payment Failure"}
                </button>
              </div>
            )}

            {/* Poll result toast */}
            {pollResult && (
              <div className="px-4 py-2 mono text-[10px]"
                style={{
                  borderTop: "1px solid var(--border)",
                  color: pollResult.status === "paid" ? "#4ade80"
                       : pollResult.status === "error" ? "#f87171"
                       : "#fbbf24",
                }}>
                {pollResult.status === "paid"
                  ? `Razorpay confirmed PAID · ${fmtINR(pollResult.amount_inr)} · ${pollResult.payment_id}`
                  : pollResult.status === "error"
                  ? `Check error: ${pollResult.message}`
                  : `Status: ${pollResult.status}`}
              </div>
            )}
          </div>
        )}
      </div>

      {/* ── Footer ───────────────────────────────────────────── */}
      <div className="flex items-center justify-between px-5 py-2.5"
        style={{ borderTop: "1px solid var(--border)", background: "var(--navy-800)" }}>
        <div className="mono text-xs" style={{ color: "var(--text-secondary)" }}>
          Discount:&nbsp;
          <span className="font-black text-base" style={{ color: isBlock ? "#f87171" : "var(--text-primary)" }}>
            {decision.discount_percent != null ? `${decision.discount_percent}%` : "—"}
          </span>
          {exec?.amount_inr != null && !isBlock && (
            <span className="ml-3" style={{ color: "var(--text-muted)" }}>
              → {fmtINR(exec.amount_inr)} charged
            </span>
          )}
        </div>
        <div className="mono text-[10px]" style={{ color: "var(--text-muted)" }}>Decision #{decision.id}</div>
      </div>
    </div>
  );
}
