import React, { useState, useEffect } from "react";
import { getAnalytics, getPolicy } from "../api/client";

const fmt = (v) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(v || 0);
const pct = (n, d) => d ? Math.min(100, Math.round((n / d) * 100)) : 0;

function MetricCard({ label, value, color, note }) {
  return (
    <div style={{ background: "var(--navy-900)", border: "1px solid var(--border)" }}>
      <div className="px-5 pt-4 pb-1">
        <div className="mono text-[9px] font-bold uppercase tracking-widest mb-2" style={{ color: "var(--text-muted)" }}>{label}</div>
        <div className="mono font-black" style={{ fontSize: "2rem", lineHeight: 1, color: color || "var(--text-primary)" }}>
          {value}
        </div>
      </div>
      {note && <div className="px-5 pb-3 mt-1"><span className="mono text-[10px]" style={{ color: "var(--text-muted)" }}>{note}</span></div>}
    </div>
  );
}

function BarRow({ label, count, total, color, dotClass }) {
  const w = pct(count, total);
  return (
    <div className="flex items-center gap-3 py-2" style={{ borderBottom: "1px solid var(--border)" }}>
      <div className={`w-1.5 h-1.5 rounded-full shrink-0 ${dotClass}`} />
      <div className="mono text-xs font-semibold uppercase flex-1" style={{ color }}>{label}</div>
      <div className="mono text-xs font-black" style={{ color }}>{count}</div>
      <div className="w-28 h-1" style={{ background: "var(--navy-700)" }}>
        <div className="h-1 transition-all" style={{ width: `${w}%`, background: color }} />
      </div>
      <div className="mono text-[10px] w-8 text-right" style={{ color: "var(--text-muted)" }}>{w}%</div>
    </div>
  );
}

function PolicyRow({ label, value, note }) {
  return (
    <div className="flex items-center justify-between py-3" style={{ borderBottom: "1px solid var(--border)" }}>
      <div>
        <span className="mono text-xs uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>{label}</span>
        {note && <div className="mono text-[9px] mt-0.5" style={{ color: "var(--text-muted)" }}>{note}</div>}
      </div>
      <span className="mono text-lg font-black" style={{ color: "var(--text-primary)" }}>{value}</span>
    </div>
  );
}

export default function Analytics() {
  const [metrics, setMetrics] = useState(null);
  const [policy,  setPolicy]  = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([getAnalytics(), getPolicy()]).then(([m, p]) => {
      setMetrics(m.data); setPolicy(p.data); setLoading(false);
    }).catch(console.error);
  }, []);

  if (loading) return (
    <div className="flex items-center justify-center h-64">
      <span className="mono text-[11px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>Loading...</span>
    </div>
  );

  const total = (metrics?.opportunities_detected) || 1;

  return (
    <div className="max-w-7xl mx-auto space-y-6">

      {/* Page title */}
      <div style={{ borderBottom: "1px solid var(--border)", paddingBottom: "1rem" }}>
        <h1 className="text-lg font-bold" style={{ color: "var(--text-primary)", letterSpacing: "-0.01em" }}>
          Performance Analytics
        </h1>
        <p className="mono text-[10px] uppercase tracking-widest mt-0.5" style={{ color: "var(--text-muted)" }}>
          Session summary · Razorpay test mode · Revenue = verified payments only
        </p>
      </div>

      {/* Revenue notice */}
      <div className="px-4 py-2.5 flex items-center gap-3"
        style={{ background: "#030e1f", border: "1px solid #1e3a5f" }}>
        <div className="w-1.5 h-1.5 rounded-full dot-info shrink-0" />
        <p className="mono text-[10px]" style={{ color: "#60a5fa" }}>
          Revenue is counted only when Razorpay confirms payment as PAID. Payment link creation alone does not count as revenue.
          Click <strong>Verify Payment</strong> in the Decisions tab after completing a test payment.
        </p>
      </div>

      {/* Top KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <MetricCard label="Test Revenue Recovered"  value={fmt(metrics?.total_revenue_recovered_inr)} color="#4ade80"
          note="Razorpay-verified only" />
        <MetricCard label="Links Created"            value={metrics?.actions_link_created ?? 0}         color="#60a5fa"
          note="Payment sent to customer" />
        <MetricCard label="Payments Verified"        value={metrics?.actions_payment_verified ?? 0}     color="#4ade80"
          note="Confirmed PAID by Razorpay" />
        <MetricCard label="Hard Blocked"             value={metrics?.actions_hard_blocked ?? 0}         color="#f87171"
          note="Policy engine intercepts" />
      </div>

      {/* Middle row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">

        {/* Agent throughput */}
        <div style={{ background: "var(--navy-900)", border: "1px solid var(--border)" }}>
          <div className="px-5 pt-4 pb-2" style={{ borderBottom: "1px solid var(--border)" }}>
            <span className="mono text-[9px] font-bold uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
              Agent Throughput
            </span>
          </div>
          <div className="px-5 py-3">
            {[
              { label: "Opportunities Detected", val: metrics?.opportunities_detected ?? 0, color: "#60a5fa" },
              { label: "Payment Links Created",  val: metrics?.actions_link_created ?? 0,   color: "#60a5fa" },
              { label: "Payments Verified Paid", val: metrics?.actions_payment_verified ?? 0, color: "#4ade80" },
              { label: "Awaiting Approval",      val: metrics?.actions_pending_approval ?? 0, color: "#fbbf24" },
              { label: "Payment Failures",       val: metrics?.actions_payment_failed ?? 0,   color: "#f87171" },
            ].map(({ label, val, color }) => (
              <div key={label} className="flex items-center justify-between py-2.5" style={{ borderBottom: "1px solid var(--border)" }}>
                <span className="mono text-xs uppercase" style={{ color: "var(--text-muted)" }}>{label}</span>
                <span className="mono text-xl font-black" style={{ color }}>{val}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Policy engine */}
        <div style={{ background: "var(--navy-900)", border: "1px solid var(--border)" }}>
          <div className="px-5 pt-4 pb-2" style={{ borderBottom: "1px solid var(--border)" }}>
            <span className="mono text-[9px] font-bold uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
              Policy Engine Routing
            </span>
          </div>
          <div className="px-5 py-3">
            <BarRow label="Auto-Approved"    count={metrics?.actions_auto_approved ?? 0}    total={total} color="#4ade80" dotClass="dot-approved" />
            <BarRow label="Pending Approval" count={metrics?.actions_pending_approval ?? 0} total={total} color="#fbbf24" dotClass="dot-pending" />
            <BarRow label="Hard Blocked"     count={metrics?.actions_hard_blocked ?? 0}     total={total} color="#f87171" dotClass="dot-blocked" />
          </div>
        </div>

        {/* Revenue */}
        <div style={{ background: "var(--navy-900)", border: "1px solid var(--border)" }}>
          <div className="px-5 pt-4 pb-2" style={{ borderBottom: "1px solid var(--border)" }}>
            <span className="mono text-[9px] font-bold uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
              Revenue Impact
            </span>
          </div>
          <div className="px-5 py-4">
            <div className="mono text-[9px] uppercase tracking-widest mb-1" style={{ color: "var(--text-muted)" }}>
              Verified Recovered — Test Mode
            </div>
            <div className="mono font-black mb-4" style={{ fontSize: "2rem", color: "#4ade80", lineHeight: 1 }}>
              {fmt(metrics?.total_revenue_recovered_inr)}
            </div>
            <div className="mono text-[9px] uppercase tracking-widest mb-1" style={{ color: "var(--text-muted)" }}>Carts Recovered</div>
            <div className="mono font-black" style={{ fontSize: "1.4rem", color: "#60a5fa", lineHeight: 1 }}>
              {metrics?.abandoned_carts_recovered ?? 0}
            </div>
            <div className="mt-4 px-3 py-2" style={{ background: "var(--navy-950)", border: "1px solid var(--border)" }}>
              <p className="mono text-[9px]" style={{ color: "var(--text-muted)" }}>
                Razorpay test mode — transactions are simulated. Revenue only increments when Razorpay confirms PAID status.
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Merchant Policy */}
      <div style={{ background: "var(--navy-900)", border: "1px solid var(--border)" }}>
        <div className="flex items-center justify-between px-5 pt-4 pb-3" style={{ borderBottom: "1px solid var(--border)" }}>
          <span className="mono text-[9px] font-bold uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
            Merchant Policy — Active Guardrails
          </span>
          <span className="tag status-pending">Enforced · Cannot be overridden by agent</span>
        </div>
        <div className="px-5 py-2">
          <PolicyRow label="Max Discount"              value={`${policy?.max_discount_percent ?? 0}%`}
            note="Above this → HARD BLOCKED · No exceptions" />
          <PolicyRow label="Auto-Approval Limit"       value={`${policy?.auto_approval_limit ?? 0}%`}
            note="Below this → auto-executes · No human required" />
          <PolicyRow label="Approval Required Above"   value={`${policy?.approval_required_above ?? 0}%`}
            note={`${policy?.auto_approval_limit ?? 0}% – ${policy?.max_discount_percent ?? 0}% → merchant must approve`} />
          <PolicyRow label="Campaign Budget"           value={fmt(policy?.campaign_budget_remaining_inr)} />
          <PolicyRow label="Max Actions / Customer"    value={policy?.max_actions_per_customer ?? 0} />
        </div>
        {policy?.summary && (
          <div className="grid grid-cols-3 px-5 py-3" style={{ borderTop: "1px solid var(--border)", background: "var(--navy-800)" }}>
            {[
              { label: "🟢 Auto",     val: policy.summary.auto_approved_if,    c: "#4ade80" },
              { label: "🟡 Approval", val: policy.summary.approval_required_if, c: "#fbbf24" },
              { label: "🔴 Block",    val: policy.summary.hard_blocked_if,     c: "#f87171" },
            ].map(({ label, val, c }) => (
              <div key={label} className="text-center">
                <div className="text-xs font-semibold mb-1" style={{ color: "var(--text-primary)" }}>{label}</div>
                <div className="mono text-[10px]" style={{ color: c }}>{val}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
