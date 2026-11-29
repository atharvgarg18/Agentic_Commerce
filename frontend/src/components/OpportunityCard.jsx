import React from "react";

const fmt = (v) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(v || 0);

const AGE = (iso) => {
  if (!iso) return "--";
  const h = Math.round((Date.now() - new Date(iso).getTime()) / 3_600_000);
  return h < 24 ? `${h}h` : `${Math.floor(h / 24)}d ${h % 24}h`;
};

const TYPE_LABELS = { ABANDONED_CART: "Abandoned Cart", UPSELL: "Upsell", INACTIVE_CUSTOMER: "Inactive" };

export default function OpportunityCard({ opportunity: opp, onRunAgent, onViewAudit, agentRunning }) {
  const done       = opp.status === "COMPLETED";
  const running    = opp.status === "PROCESSING" || agentRunning;
  const cartVal    = opp.cart_value || opp.cart_total;
  const ageLabel   = opp.hours_since_abandoned ? `${opp.hours_since_abandoned}h abandoned` : AGE(opp.detected_at) + " ago";

  return (
    <div className="flex flex-col" style={{ background: "var(--navy-900)", border: "1px solid var(--border)" }}>

      {/* Top: type + age */}
      <div className="flex items-center justify-between px-4 pt-3 pb-2"
        style={{ borderBottom: "1px solid var(--border)" }}>
        <span className="tag" style={{ color: "#94a3b8", borderColor: "var(--navy-600)" }}>
          {TYPE_LABELS[opp.type] || opp.type}
        </span>
        <span className="mono text-[10px]" style={{ color: "var(--text-muted)" }}>{ageLabel}</span>
      </div>

      {/* Body */}
      <div className="flex-1 px-4 py-3">
        <div className="font-semibold text-sm" style={{ color: "var(--text-primary)" }}>
          {opp.customer_name || "Unknown"}
        </div>
        <div className="mono text-[10px] mt-0.5" style={{ color: "var(--text-muted)" }}>
          cust#{opp.customer_id} · opp#{opp.id}
        </div>

        {cartVal > 0 && (
          <div className="mt-3">
            <div className="mono text-[9px] uppercase tracking-widest mb-0.5" style={{ color: "var(--text-muted)" }}>
              Cart Value
            </div>
            <div className="mono font-bold text-2xl" style={{ color: "var(--text-primary)", letterSpacing: "-0.02em" }}>
              {fmt(cartVal)}
            </div>
          </div>
        )}
      </div>

      {/* Footer */}
      <div className="flex items-center justify-between px-4 py-2.5"
        style={{ borderTop: "1px solid var(--border)", background: "var(--navy-800)" }}>
        <span className={`tag ${done ? "status-approved" : "status-info"}`}>
          {opp.status}
        </span>
        <div className="flex items-center gap-2">
          <button onClick={() => onViewAudit(opp.id)}
            className="mono text-[10px] font-medium px-2 py-1 transition-colors"
            style={{ color: "var(--text-muted)" }}
            onMouseEnter={e => e.target.style.color = "#60a5fa"}
            onMouseLeave={e => e.target.style.color = "var(--text-muted)"}>
            Audit
          </button>
          <button
            onClick={() => onRunAgent(opp.id)}
            disabled={done || running}
            className="mono flex items-center gap-1.5 px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider transition-colors"
            style={{
              background: done || running ? "var(--navy-700)" : "#1d4ed8",
              color: done || running ? "var(--text-muted)" : "#fff",
              cursor: done || running ? "not-allowed" : "pointer",
            }}>
            {running && (
              <svg className="animate-spin h-3 w-3" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
            )}
            {done ? "Done" : running ? "Running" : "Run Agent"}
          </button>
        </div>
      </div>
    </div>
  );
}
