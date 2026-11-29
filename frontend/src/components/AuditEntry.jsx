import React, { useState } from "react";

const DOT = (type) => {
  if (type.includes("PAYMENT_COMPLETED")) return "dot-approved";
  if (type.includes("PAYMENT_FAILED"))    return "dot-blocked";
  if (type.includes("EXECUTED"))          return "dot-approved";
  if (type.includes("APPROVED"))          return "dot-approved";
  if (type.includes("DETECTED"))          return "dot-info";
  if (type.includes("BLOCKED"))           return "dot-blocked";
  if (type.includes("FAILED"))            return "dot-blocked";
  if (type.includes("CRASHED"))           return "dot-blocked";
  if (type.includes("REJECTED"))          return "";
  if (type.includes("PENDING"))           return "dot-pending";
  return "";
};

const fmtTime = (iso) => {
  if (!iso) return "--";
  return new Date(iso).toLocaleString("en-IN", {
    day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false,
  });
};

const fmtINR = (v) =>
  v != null ? new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(v) : null;

// ── Payment inline detail block ───────────────────────────────────────────────
function PaymentDetail({ payload, eventType }) {
  if (!payload || payload.provider !== "Razorpay") return null;

  const isPaid   = eventType === "PAYMENT_COMPLETED";
  const isFailed = eventType === "PAYMENT_FAILED";
  const c        = isPaid ? "#4ade80" : isFailed ? "#f87171" : "#fbbf24";
  const border   = isPaid ? "#14532d" : isFailed ? "#7f1d1d" : "#78350f";
  const bg       = isPaid ? "#031a0a" : isFailed ? "#1a0505" : "#120d00";

  const fields = [
    { label: "Provider", val: "Razorpay" },
    { label: "Mode",     val: "Test" },
    { label: "Status",   val: payload.status || "--", color: c },
    payload.payment_id       && { label: "Payment ID",   val: payload.payment_id },
    payload.payment_link_id  && { label: "Link ID",      val: payload.payment_link_id },
    payload.amount_inr != null && { label: "Amount",     val: fmtINR(payload.amount_inr), color: isPaid ? "#4ade80" : "var(--text-primary)" },
    payload.no_revenue_counted && { label: "Revenue",    val: "NOT counted", color: "#f87171" },
    payload.verified != null && { label: "Verified",    val: payload.verified ? "Yes" : "No",
      color: payload.verified ? "#4ade80" : "#fbbf24" },
    payload.source && { label: "Source", val: payload.source === "webhook" ? "Webhook" : payload.source === "api_poll" ? "API Poll" : payload.source },
    payload.error  && { label: "Error",  val: payload.error, color: "#f87171" },
  ].filter(Boolean);

  return (
    <div style={{ borderTop: `1px solid ${border}`, background: bg }}>
      <div className="px-4 py-2 flex items-center gap-2"
        style={{ borderBottom: `1px solid ${border}` }}>
        <div className={`w-1.5 h-1.5 rounded-full ${isPaid ? "dot-approved" : "dot-blocked"}`} />
        <span className="mono text-[10px] font-black uppercase tracking-widest" style={{ color: c }}>
          {isPaid ? "Razorpay · PAID · Signature Verified" : `Razorpay · ${payload.status || "FAILED"}`}
        </span>
        {isPaid && (
          <span className="mono text-[9px] uppercase tracking-widest ml-auto" style={{ color: "var(--text-muted)" }}>
            Test Mode
          </span>
        )}
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4">
        {fields.map(({ label, val, color }) => (
          <div key={label} className="px-4 py-2.5"
            style={{ borderRight: "1px solid var(--border)", borderBottom: "1px solid var(--border)" }}>
            <div className="mono text-[9px] uppercase tracking-widest mb-0.5" style={{ color: "var(--text-muted)" }}>{label}</div>
            <div className="mono text-xs font-bold break-all" style={{ color: color || "var(--text-primary)" }}>{String(val)}</div>
          </div>
        ))}
      </div>
      {payload.payment_link_url && (
        <div className="px-4 py-2" style={{ borderTop: `1px solid ${border}` }}>
          <span className="mono text-[9px] uppercase tracking-widest mr-2" style={{ color: "var(--text-muted)" }}>Payment URL</span>
          <a href={payload.payment_link_url} target="_blank" rel="noreferrer"
            className="mono text-[10px]" style={{ color: "#60a5fa" }}>
            {payload.payment_link_url}
          </a>
        </div>
      )}
    </div>
  );
}

// ── Execution link-creation block ─────────────────────────────────────────────
function ExecutionDetail({ payload }) {
  if (!payload || payload.provider !== "Razorpay") return null;
  if (payload.status === "PAID") return null; // handled by PaymentDetail
  const isOk = !payload.fail_closed;
  return (
    <div style={{ borderTop: "1px solid var(--border)", background: isOk ? "#030e1f" : "#1a0505" }}>
      <div className="px-4 py-2 flex items-center gap-2"
        style={{ borderBottom: "1px solid var(--border)" }}>
        <div className={`w-1.5 h-1.5 rounded-full ${isOk ? "dot-info" : "dot-blocked"}`} />
        <span className="mono text-[10px] font-black uppercase tracking-widest"
          style={{ color: isOk ? "#60a5fa" : "#f87171" }}>
          {isOk ? "Razorpay — Payment Link Created" : "Razorpay — Failed · Fail Closed"}
        </span>
        <span className="mono text-[9px] uppercase tracking-widest ml-auto" style={{ color: "var(--text-muted)" }}>
          Test Mode
        </span>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3">
        {[
          { label: "Link ID",  val: payload.payment_link_id },
          { label: "Amount",   val: fmtINR(payload.amount_inr), color: isOk ? "#60a5fa" : "#f87171" },
          { label: "Status",   val: isOk ? "LINK_CREATED" : "FAILED", color: isOk ? "#60a5fa" : "#f87171" },
          !isOk && payload.error && { label: "Error", val: payload.error, color: "#f87171" },
          !isOk && { label: "Revenue", val: "NOT counted · fail closed", color: "#fbbf24" },
        ].filter(Boolean).map(({ label, val, color }) => (
          <div key={label} className="px-4 py-2.5"
            style={{ borderRight: "1px solid var(--border)", borderBottom: "1px solid var(--border)" }}>
            <div className="mono text-[9px] uppercase tracking-widest mb-0.5" style={{ color: "var(--text-muted)" }}>{label}</div>
            <div className="mono text-xs font-bold break-all" style={{ color: color || "var(--text-primary)" }}>{String(val || "--")}</div>
          </div>
        ))}
      </div>
      {payload.payment_link_url && (
        <div className="px-4 py-2" style={{ borderTop: "1px solid var(--border)" }}>
          <a href={payload.payment_link_url} target="_blank" rel="noreferrer"
            className="mono text-[10px]" style={{ color: "#60a5fa" }}>
            {payload.payment_link_url}
          </a>
        </div>
      )}
    </div>
  );
}

// ── Main export ───────────────────────────────────────────────────────────────
export default function AuditEntry({ event }) {
  const [open, setOpen] = useState(false);
  let payload = null;
  try { payload = typeof event.payload_json === "string" ? JSON.parse(event.payload_json) : event.payload_json; } catch {}
  const dot = DOT(event.event_type);

  const isPaymentCompleted = event.event_type === "PAYMENT_COMPLETED";
  const isPaymentFailed    = event.event_type === "PAYMENT_FAILED";
  const isExecEvent        = event.event_type === "ACTION_EXECUTED" || event.event_type === "ACTION_FAILED";
  const showInline = isPaymentCompleted || isPaymentFailed || isExecEvent;

  return (
    <div className="relative pl-7 pb-4">
      {/* Spine */}
      <div className="absolute top-2.5 left-[9px] bottom-0 w-px" style={{ background: "var(--navy-600)" }} />
      {/* Dot */}
      <div className={`absolute top-1.5 left-0.5 w-3 h-3 rounded-full ${dot || "bg-slate-700"}`}
        style={{ border: "2px solid var(--navy-950)" }} />

      <div style={{ background: "var(--navy-900)", border: "1px solid var(--border)" }}>
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-2.5">
          <div className="flex items-center gap-3">
            <span className="mono text-[10px]" style={{ color: "var(--text-muted)" }}>opp#{event.opportunity_id}</span>
            <span className="mono text-xs font-bold uppercase tracking-wide"
              style={{ color: isPaymentCompleted ? "#4ade80" : isPaymentFailed ? "#f87171" : "var(--text-primary)" }}>
              {event.event_type.replace(/_/g, " ")}
            </span>
            {/* Quick value summary */}
            {isPaymentCompleted && payload?.amount_inr && (
              <span className="mono text-xs font-black" style={{ color: "#4ade80" }}>
                {fmtINR(payload.amount_inr)} · PAID
              </span>
            )}
          </div>
          <div className="flex items-center gap-3">
            <span className="mono text-[10px]" style={{ color: "var(--text-muted)" }}>{fmtTime(event.timestamp)}</span>
            {payload && !showInline && (
              <button className="mono text-[10px] uppercase tracking-wider" style={{ color: "#60a5fa" }}
                onClick={() => setOpen(!open)}>
                {open ? "Hide" : "Payload"}
              </button>
            )}
          </div>
        </div>

        {/* Inline details */}
        {(isPaymentCompleted || isPaymentFailed) && (
          <PaymentDetail payload={payload} eventType={event.event_type} />
        )}
        {isExecEvent && <ExecutionDetail payload={payload} />}

        {/* Generic payload */}
        {open && payload && !showInline && (
          <pre className="px-4 py-3 text-[11px] overflow-x-auto"
            style={{ fontFamily: "JetBrains Mono, Consolas, monospace",
                     color: "var(--text-secondary)", background: "var(--navy-950)",
                     borderTop: "1px solid var(--border)" }}>
            {JSON.stringify(payload, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
}
