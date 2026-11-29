import React from "react";
import { NavLink } from "react-router-dom";

const NAV_ITEMS = [
  { to: "/",            label: "Dashboard" },
  { to: "/store",       label: "Store",         badge: "Phase 2" },
  { to: "/shop",        label: "AI Shop",       badge: "Phase 1" },
  { to: "/a2a",         label: "A2A Studio",    badge: "Phase 3" },
  { to: "/growth",      label: "Growth Studio", badge: "Phase 4" },
  { to: "/experiments", label: "Experiments",   badge: "Phase 5" },
  { to: "/autonomy",    label: "Autonomy",      badge: "Phase 6" },
  { to: "/analytics",   label: "Analytics" },
];

export default function Navbar() {
  return (
    <nav style={{ backgroundColor: "var(--navy-900)", borderBottom: "1px solid var(--border)" }}>
      <div className="max-w-[1400px] mx-auto px-6">
        <div className="flex items-center justify-between h-12">

          {/* Wordmark */}
          <div className="flex items-center gap-3">
            <div className="flex items-center justify-center w-6 h-6 border"
              style={{ borderColor: "var(--navy-600)" }}>
              <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"
                style={{ color: "#60a5fa" }}>
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                  d="M3 10h18M3 14h18M10 3v18M14 3v18" />
              </svg>
            </div>
            <div>
              <div className="text-sm font-semibold leading-none"
                style={{ color: "var(--text-primary)", letterSpacing: "-0.01em" }}>
                Merchant Commerce Engine
              </div>
              <div className="mono text-[9px] mt-0.5 uppercase tracking-widest"
                style={{ color: "var(--text-muted)" }}>
                Groq · Gemini · Razorpay · Policy-bounded
              </div>
            </div>
          </div>

          {/* Nav */}
          <div className="flex items-center gap-1">
            {NAV_ITEMS.map(({ to, label, badge }) => (
              <NavLink key={to} to={to} end={to === "/"}
                className={({ isActive }) =>
                  `mono text-[10px] font-semibold uppercase tracking-widest px-3 py-1.5 transition-colors flex items-center gap-1.5 ${
                    isActive
                      ? "text-blue-400 bg-blue-950"
                      : "text-slate-500 hover:text-slate-300"
                  }`
                }
              >
                {label}
                {badge && (
                  <span className="mono text-[8px] px-1 py-0.5 uppercase tracking-wide"
                    style={{ background: "#1a2f1a", color: "#4ade80", border: "1px solid #14532d" }}>
                    {badge}
                  </span>
                )}
              </NavLink>
            ))}
          </div>
        </div>
      </div>
    </nav>
  );
}
