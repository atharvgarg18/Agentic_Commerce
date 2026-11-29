import React from "react";
import PolicyRuleCard from "./PolicyRuleCard";

const fmt = (v) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(v || 0);

export default function ApprovalPanel({ decision, execution, onApprove, onReject }) {
  if (!decision) return null;
  const actioned = ["approved", "rejected", "executed"].includes(execution?.status);

  return (
    <div style={{ background: "var(--navy-900)", border: "1px solid #78350f" }}>

      {/* Header */}
      <div className="flex items-center justify-between px-5 py-3"
        style={{ background: "#120d00", borderBottom: "1px solid #78350f" }}>
        <div className="flex items-center gap-2.5">
          <div className="w-2 h-2 rounded-full dot-pending" />
          <span className="mono text-[10px] font-black uppercase tracking-widest" style={{ color: "#fbbf24" }}>
            Pending Merchant Approval
          </span>
        </div>
        <span className="mono text-[10px]" style={{ color: "var(--text-muted)" }}>
          Decision #{decision.id} · Opp #{decision.opportunity_id}
        </span>
      </div>

      {/* Metrics */}
      <div className="grid grid-cols-3" style={{ borderBottom: "1px solid var(--border)" }}>
        {[
          { label: "Customer",        val: decision.customer_name || "—",          mono: false },
          { label: "Proposed Action", val: decision.proposed_action || "—",        mono: true  },
          { label: "Discount",        val: decision.discount_percent != null ? `${decision.discount_percent}%` : "—", mono: true, big: true, color: "#fbbf24" },
        ].map(({ label, val, mono, big, color }, i) => (
          <div key={i} className="px-5 py-4" style={{ borderRight: i < 2 ? "1px solid var(--border)" : "none" }}>
            <div className="mono text-[9px] font-bold uppercase tracking-widest mb-1" style={{ color: "var(--text-muted)" }}>{label}</div>
            <div className={`${mono ? "mono" : ""} ${big ? "font-black" : "font-semibold text-sm"}`}
              style={{ color: color || "var(--text-primary)", fontSize: big ? "2rem" : undefined, lineHeight: big ? 1 : undefined }}>
              {val}
            </div>
          </div>
        ))}
      </div>

      {/* Cart context */}
      {decision.cart_total > 0 && (
        <div className="px-5 py-2.5 flex items-center gap-3" style={{ borderBottom: "1px solid var(--border)", background: "var(--navy-800)" }}>
          <span className="mono text-[9px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>Cart at Risk</span>
          <span className="mono text-sm font-bold" style={{ color: "var(--text-primary)" }}>{fmt(decision.cart_total)}</span>
          {decision.discount_percent > 0 && (
            <>
              <span style={{ color: "var(--text-muted)" }}>·</span>
              <span className="mono text-[10px]" style={{ color: "var(--text-muted)" }}>
                Discount cost: {fmt(decision.cart_total * decision.discount_percent / 100)}
              </span>
            </>
          )}
        </div>
      )}

      {/* Policy ledger */}
      <div className="px-5 py-4" style={{ borderBottom: "1px solid var(--border)" }}>
        <div className="mono text-[9px] font-bold uppercase tracking-widest mb-2" style={{ color: "var(--text-muted)" }}>Policy Evaluation</div>
        <div className="ledger-header px-4 py-1.5"
          style={{ background: "var(--navy-950)", border: "1px solid var(--border)", borderBottom: "none" }}>
          {["Status","Rule","Proposed","Allowed","Explanation"].map((h, i) => (
            <div key={h} className={`mono text-[9px] font-bold uppercase tracking-widest ${i>=2&&i<=3?"text-right":""}`}
              style={{ color: "var(--text-muted)" }}>{h}</div>
          ))}
        </div>
        <div style={{ border: "1px solid var(--border)" }}>
          {decision.policy_checks?.filter(c => !c.passed && c.is_hard_block).map(c => <PolicyRuleCard key={c.id} {...c} />)}
          {decision.policy_checks?.filter(c => !c.passed && !c.is_hard_block).map(c => <PolicyRuleCard key={c.id} {...c} />)}
          {decision.policy_checks?.filter(c => c.passed).map(c => <PolicyRuleCard key={c.id} {...c} />)}
        </div>
      </div>

      {/* Reasoning */}
      {decision.reasoning?.length > 0 && (
        <div className="px-5 py-4" style={{ borderBottom: "1px solid var(--border)" }}>
          <div className="mono text-[9px] font-bold uppercase tracking-widest mb-2" style={{ color: "var(--text-muted)" }}>Agent Reasoning</div>
          <ul className="space-y-1">
            {decision.reasoning.map((r, i) => (
              <li key={i} className="flex gap-2 text-xs" style={{ color: "var(--text-secondary)" }}>
                <span style={{ color: "var(--text-muted)" }} className="shrink-0">›</span>{r}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Actions */}
      <div className="flex items-center justify-end gap-3 px-5 py-3" style={{ background: "var(--navy-800)" }}>
        {actioned ? (
          <span className={`tag ${execution.status === "rejected" ? "" : "status-approved"}`}
            style={execution.status === "rejected" ? { color: "var(--text-muted)", borderColor: "var(--border)" } : {}}>
            {execution.status.toUpperCase()}
          </span>
        ) : (
          <>
            <button onClick={() => onReject(decision.id)}
              className="mono text-[11px] font-bold uppercase tracking-wider px-4 py-2 transition-colors"
              style={{ border: "1px solid #7f1d1d", color: "#f87171", background: "transparent" }}
              onMouseEnter={e => e.currentTarget.style.background = "#1a0505"}
              onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
              Reject
            </button>
            <button onClick={() => onApprove(decision.id)}
              className="mono text-[11px] font-bold uppercase tracking-wider px-4 py-2 transition-colors"
              style={{ background: "#14532d", color: "#4ade80", border: "1px solid #166534" }}
              onMouseEnter={e => e.currentTarget.style.background = "#166534"}
              onMouseLeave={e => e.currentTarget.style.background = "#14532d"}>
              Approve Action
            </button>
          </>
        )}
      </div>
    </div>
  );
}
