import React from "react";

// The audit ledger row — the signature element of this product.
// Always rendered inside a .ledger-row grid.
export default function PolicyRuleCard({ rule_name, passed, proposed_value, allowed_value, message, is_hard_block }) {
  const isBlock = !passed && is_hard_block;
  const isWarn  = !passed && !is_hard_block;

  /* ── HARD BLOCK ─────────────────────────────────────────────── */
  if (isBlock) return (
    <div style={{ background: "#1a0505", borderBottom: "1px solid #7f1d1d" }}>
      {/* Ledger row */}
      <div className="ledger-row px-4 py-2.5">
        <div className="flex items-center gap-1.5">
          <div className="w-1.5 h-1.5 rounded-full dot-blocked shrink-0" />
          <span className="mono text-[10px] font-bold uppercase tracking-wider" style={{ color: "#f87171" }}>BLOCK</span>
        </div>
        <div className="mono text-xs font-bold uppercase pr-4" style={{ color: "#f87171" }}>{rule_name}</div>
        <div className="mono text-sm font-black text-right pr-3" style={{ color: "#f87171" }}>{proposed_value || "—"}</div>
        <div className="mono text-xs text-right pr-3" style={{ color: "#94a3b8" }}>{allowed_value || "—"}</div>
        <div className="text-xs" style={{ color: "#fca5a5" }}>{message}</div>
      </div>

      {/* Value comparison — the pitch moment */}
      {proposed_value && allowed_value && (
        <div className="grid grid-cols-3" style={{ borderTop: "1px solid #7f1d1d" }}>
          <div className="px-5 py-4 text-center" style={{ borderRight: "1px solid #7f1d1d" }}>
            <div className="mono text-[9px] font-bold uppercase tracking-widest mb-1" style={{ color: "#f87171" }}>
              Agent Proposed
            </div>
            <div className="mono font-black" style={{ fontSize: "2.5rem", lineHeight: 1, color: "#f87171" }}>
              {proposed_value}
            </div>
          </div>
          <div className="flex flex-col items-center justify-center gap-1">
            <svg className="w-5 h-5" fill="none" stroke="#7f1d1d" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M6 18L18 6M6 6l12 12" />
            </svg>
            <span className="mono text-[9px] uppercase tracking-widest" style={{ color: "#7f1d1d" }}>Exceeds</span>
          </div>
          <div className="px-5 py-4 text-center" style={{ borderLeft: "1px solid #7f1d1d" }}>
            <div className="mono text-[9px] font-bold uppercase tracking-widest mb-1" style={{ color: "#94a3b8" }}>
              Policy Ceiling
            </div>
            <div className="mono font-black" style={{ fontSize: "2.5rem", lineHeight: 1, color: "#e2ecf5" }}>
              {allowed_value}
            </div>
          </div>
        </div>
      )}
    </div>
  );

  /* ── WARNING ──────────────────────────────────────────────────── */
  if (isWarn) return (
    <div className="ledger-row px-4 py-2.5" style={{ background: "#120d00", borderBottom: "1px solid #78350f" }}>
      <div className="flex items-center gap-1.5">
        <div className="w-1.5 h-1.5 rounded-full dot-pending shrink-0" />
        <span className="mono text-[10px] font-bold uppercase tracking-wider" style={{ color: "#fbbf24" }}>WARN</span>
      </div>
      <div className="mono text-xs font-bold uppercase pr-4" style={{ color: "#fbbf24" }}>{rule_name}</div>
      <div className="mono text-xs font-bold text-right pr-3" style={{ color: "#fbbf24" }}>{proposed_value || "—"}</div>
      <div className="mono text-xs text-right pr-3" style={{ color: "#94a3b8" }}>{allowed_value || "—"}</div>
      <div className="text-xs" style={{ color: "#fde68a" }}>{message}</div>
    </div>
  );

  /* ── PASSED ───────────────────────────────────────────────────── */
  return (
    <div className="ledger-row px-4 py-2" style={{ borderBottom: "1px solid var(--border)" }}>
      <div className="flex items-center gap-1.5">
        <div className="w-1.5 h-1.5 rounded-full dot-approved shrink-0" />
        <span className="mono text-[10px] font-bold uppercase tracking-wider" style={{ color: "#4ade80" }}>PASS</span>
      </div>
      <div className="mono text-xs font-semibold uppercase pr-4" style={{ color: "var(--text-secondary)" }}>{rule_name}</div>
      <div className="mono text-xs text-right pr-3" style={{ color: "var(--text-muted)" }}>{proposed_value || "—"}</div>
      <div className="mono text-xs text-right pr-3" style={{ color: "var(--text-muted)" }}>{allowed_value || "—"}</div>
      <div className="text-xs" style={{ color: "var(--text-muted)" }}>{message}</div>
    </div>
  );
}
