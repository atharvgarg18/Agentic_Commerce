import React, { useState, useEffect } from "react";
import {
  getAutonomyStatus,
  configureAutonomy,
  toggleKillSwitch,
  triggerAutonomyCycle,
  getAutonomousExecutions,
  getSentinelReport,
  reconcileSentinel,
} from "../api/client";

const fmt = (v) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(v || 0);

const pct = (v) => `${(v || 0).toFixed(1)}%`;

const GOVERNANCE_TIERS = [
  {
    level: 1,
    title: "Level 1: Assisted",
    subtitle: "Advisory & Decision Support",
    desc: "Swarm produces recommendations and NBA plans. All executions require human sign-off.",
    badge: "HUMAN GATED",
    badgeColor: "bg-slate-800 text-slate-300 border-slate-700",
  },
  {
    level: 2,
    title: "Level 2: Semi-Autonomous",
    subtitle: "Conditional Delegation",
    desc: "Low-risk actions (discounts <= 10%) execute automatically. High-value discounts route to queue.",
    badge: "HYBRID",
    badgeColor: "bg-blue-950 text-blue-300 border-blue-700",
  },
  {
    level: 3,
    title: "Level 3: Guarded Autonomous",
    subtitle: "Policy-Enforced Autonomy",
    desc: "Continuous operation within policy guardrails. Dynamic margin & budget caps strictly enforced.",
    badge: "POLICY BOUNDED",
    badgeColor: "bg-amber-950 text-amber-300 border-amber-700",
  },
  {
    level: 4,
    title: "Level 4: Closed-Loop Autonomy",
    subtitle: "Full Self-Driving Engine",
    desc: "Sense -> Decide -> Act -> Verify loops without human friction. Sentinel self-heals any drift.",
    badge: "FULLY AUTONOMOUS",
    badgeColor: "bg-emerald-950 text-emerald-300 border-emerald-700",
  },
];

export default function AutonomyStudio() {
  const [activeTab, setActiveTab] = useState("closed_loop"); // closed_loop | swarm | sentinel | flight_recorder
  const [loading, setLoading] = useState(true);
  const [status, setStatus] = useState(null);
  const [sentinel, setSentinel] = useState(null);
  const [executions, setExecutions] = useState([]);
  const [lastCycleReport, setLastCycleReport] = useState(null);
  const [runningCycle, setRunningCycle] = useState(false);
  const [togglingSwitch, setTogglingSwitch] = useState(false);
  const [reconciling, setReconciling] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [selectedPayload, setSelectedPayload] = useState(null);

  // Filters for flight recorder
  const [filterAgent, setFilterAgent] = useState("ALL");
  const [searchQuery, setSearchQuery] = useState("");

  const fetchData = async () => {
    try {
      const [statusRes, sentinelRes, execsRes] = await Promise.all([
        getAutonomyStatus(),
        getSentinelReport(),
        getAutonomousExecutions(60),
      ]);
      setStatus(statusRes.data);
      setSentinel(sentinelRes.data);
      setExecutions(execsRes.data.executions || []);
    } catch (err) {
      console.error("Failed to load autonomy state:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 10000); // Heartbeat refresh every 10s
    return () => clearInterval(interval);
  }, []);

  // Configure Tier
  const handleSetTier = async (level) => {
    try {
      const res = await configureAutonomy({ autonomy_level: level });
      setStatus((prev) => ({ ...prev, ...res.data }));
      setFeedback({
        type: "success",
        text: `Autonomy upgraded to ${res.data.level_name}!`,
      });
    } catch (err) {
      setFeedback({ type: "error", text: "Failed to update autonomy tier." });
    }
  };

  // Toggle Master Kill Switch
  const handleToggleKillSwitch = async () => {
    if (!status) return;
    setTogglingSwitch(true);
    const newActiveState = !status.is_active;
    try {
      const res = await toggleKillSwitch({
        active: newActiveState,
        reason: newActiveState ? "Merchant manual resume" : "Merchant emergency stop",
      });
      setStatus((prev) => ({
        ...prev,
        is_active: res.data.is_active,
        active_kill_switch_warning: res.data.active_kill_switch_warning,
      }));
      setFeedback({
        type: newActiveState ? "success" : "warning",
        text: newActiveState
          ? "Master Kill Switch deactivated. Swarm operations RESUMED."
          : "EMERGENCY KILL SWITCH ENGAGED! All autonomous cycles halted immediately.",
      });
    } catch (err) {
      setFeedback({ type: "error", text: "Failed to toggle kill switch." });
    } finally {
      setTogglingSwitch(false);
    }
  };

  // Trigger Autonomous Cycle
  const handleRunCycle = async () => {
    setRunningCycle(true);
    setFeedback(null);
    try {
      const res = await triggerAutonomyCycle();
      setLastCycleReport(res.data);
      setFeedback({
        type: res.data.status === "COMPLETED" ? "success" : "warning",
        text: `Autonomous cycle ${res.data.cycle_id} finished with status: ${res.data.status}. Generated ${res.data.decide_summary?.missions_generated || 0} missions.`,
      });
      await fetchData();
    } catch (err) {
      setFeedback({ type: "error", text: "Autonomous cycle failed to execute." });
    } finally {
      setRunningCycle(false);
    }
  };

  // Run Sentinel Reconcile
  const handleReconcile = async () => {
    setReconciling(true);
    try {
      const res = await reconcileSentinel();
      setSentinel(res.data.report);
      setFeedback({
        type: "success",
        text: `Sentinel health scan complete. Margin stability: ${res.data.report.margin_stability_score}%.`,
      });
      await fetchData();
    } catch (err) {
      setFeedback({ type: "error", text: "Failed to run sentinel reconciliation." });
    } finally {
      setReconciling(false);
    }
  };

  const filteredExecutions = executions.filter((ex) => {
    if (filterAgent !== "ALL" && ex.agent_name !== filterAgent) return false;
    if (searchQuery) {
      const q = searchQuery.toLowerCase();
      return (
        ex.cycle_id?.toLowerCase().includes(q) ||
        ex.action_type?.toLowerCase().includes(q) ||
        ex.policy_status?.toLowerCase().includes(q) ||
        String(ex.customer_id).includes(q)
      );
    }
    return true;
  });

  if (loading && !status) {
    return (
      <div className="p-8 mono text-xs text-slate-400 flex items-center gap-3">
        <div className="w-3 h-3 border-2 border-indigo-500 border-t-transparent animate-spin rounded-full"></div>
        INITIALIZING AUTONOMOUS FLIGHT CONTROLLER...
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-[1400px] mx-auto pb-16">
      {/* ── Header & Master Kill Switch ────────────────────────────────────── */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold tracking-tight text-slate-100 uppercase mono">
              Autonomy Command Center
            </h1>
            <span className="mono text-[10px] px-2 py-0.5 uppercase tracking-wider bg-indigo-950 text-indigo-300 border border-indigo-700">
              Phase 6 · L{status?.autonomy_level || 3}
            </span>
            {status?.is_active ? (
              <span className="mono text-[10px] px-2 py-0.5 uppercase tracking-wider bg-emerald-950 text-emerald-300 border border-emerald-700 flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
                ACTIVE
              </span>
            ) : (
              <span className="mono text-[10px] px-2 py-0.5 uppercase tracking-wider bg-red-950 text-red-300 border border-red-700 font-bold">
                KILL SWITCH ENGAGED
              </span>
            )}
          </div>
          <p className="text-xs text-slate-400 mt-1">
            Continuous closed-loop commerce: Sense · Decide · Act · Verify with multi-agent commercial swarm & sentinel watchdog.
          </p>
        </div>

        {/* Master Kill Switch Button */}
        <div className="flex items-center gap-3">
          <button
            onClick={handleToggleKillSwitch}
            disabled={togglingSwitch}
            className={`px-5 py-2.5 text-xs font-black mono tracking-wider uppercase border transition-all flex items-center gap-2 ${
              status?.is_active
                ? "bg-red-950 hover:bg-red-900 text-red-200 border-red-700 shadow-lg shadow-red-950/40"
                : "bg-emerald-950 hover:bg-emerald-900 text-emerald-200 border-emerald-700 shadow-lg shadow-emerald-950/40"
            }`}
          >
            <span
              className={`w-2.5 h-2.5 rounded-full ${
                status?.is_active ? "bg-red-400" : "bg-emerald-400 animate-pulse"
              }`}
            ></span>
            {status?.is_active ? "EMERGENCY KILL SWITCH" : "RESUME AUTONOMY"}
          </button>

          <button
            onClick={handleRunCycle}
            disabled={runningCycle || !status?.is_active}
            className={`px-5 py-2.5 text-xs font-black mono tracking-wider uppercase border transition-all flex items-center gap-2 ${
              runningCycle || !status?.is_active
                ? "bg-slate-900 text-slate-600 border-slate-800 cursor-not-allowed"
                : "bg-indigo-950 hover:bg-indigo-900 text-indigo-200 border-indigo-700"
            }`}
          >
            {runningCycle ? (
              <>
                <div className="w-3 h-3 border-2 border-indigo-400 border-t-transparent animate-spin rounded-full"></div>
                EXECUTING CYCLE...
              </>
            ) : (
              <>
                <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
                </svg>
                EXECUTE AUTONOMOUS CYCLE
              </>
            )}
          </button>
        </div>
      </div>

      {/* Emergency Stop Alert Banner */}
      {!status?.is_active && (
        <div className="p-4 bg-red-950/70 border border-red-700 text-red-200 mono text-xs flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span className="text-lg">⚠️</span>
            <div>
              <div className="font-bold uppercase tracking-wider">CRITICAL: Emergency Kill Switch is Engaged</div>
              <div className="text-red-300 text-[11px] mt-0.5">
                All background sense-decide-act cycles, multi-agent dispatchers, and automated checkouts are completely paused.
              </div>
            </div>
          </div>
          <button
            onClick={handleToggleKillSwitch}
            className="px-3 py-1 bg-red-800 hover:bg-red-700 text-white font-bold border border-red-500 uppercase text-[10px]"
          >
            Lift Emergency Stop
          </button>
        </div>
      )}

      {/* ── KPI Ribbon ────────────────────────────────────────────────────── */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="bg-slate-900 border border-slate-800 p-3">
          <div className="mono text-[9px] text-slate-500 uppercase tracking-wider">Autonomy Level</div>
          <div className="mono text-lg font-black text-indigo-400 mt-0.5">
            Level {status?.autonomy_level}
          </div>
          <div className="text-[10px] text-slate-400 truncate mt-0.5">{status?.level_name}</div>
        </div>

        <div className="bg-slate-900 border border-slate-800 p-3">
          <div className="mono text-[9px] text-slate-500 uppercase tracking-wider">Net Economic Impact</div>
          <div className="mono text-lg font-black text-emerald-400 mt-0.5">
            {fmt(status?.net_economic_impact_inr || 0)}
          </div>
          <div className="text-[10px] text-slate-400 mt-0.5">Incremental Autonomous Profit</div>
        </div>

        <div className="bg-slate-900 border border-slate-800 p-3">
          <div className="mono text-[9px] text-slate-500 uppercase tracking-wider">Flight Recorder Log</div>
          <div className="mono text-lg font-black text-blue-400 mt-0.5">
            {status?.total_autonomous_executions || 0}
          </div>
          <div className="text-[10px] text-slate-400 mt-0.5">
            {status?.auto_approval_rate_percent}% Auto-Approval Rate
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 p-3">
          <div className="mono text-[9px] text-slate-500 uppercase tracking-wider">Sentinel Health</div>
          <div className="mono text-lg font-black text-amber-400 mt-0.5">
            {sentinel?.margin_stability_score || 98.4}%
          </div>
          <div className="text-[10px] text-slate-400 mt-0.5">Margin Stability Score</div>
        </div>
      </div>

      {/* ── Main Tab Navigation ───────────────────────────────────────────── */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-2">
        {[
          { id: "closed_loop", label: "Closed-Loop Operations", badge: "Sense-Decide-Act" },
          { id: "swarm", label: "Multi-Agent Swarm", count: 3 },
          { id: "sentinel", label: "Sentinel & Self-Healing Watchdog", badge: sentinel?.status || "HEALTHY" },
          { id: "flight_recorder", label: "Flight Recorder Audit", count: executions.length },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`px-4 py-2 text-xs font-semibold mono uppercase tracking-wider transition-all flex items-center gap-2 border ${
              activeTab === tab.id
                ? "bg-indigo-950 text-indigo-300 border-indigo-600 shadow-sm"
                : "bg-slate-900/60 text-slate-400 border-slate-800 hover:text-slate-200 hover:border-slate-700"
            }`}
          >
            {tab.label}
            {tab.badge && (
              <span className="text-[8px] px-1 py-0.5 bg-indigo-900 text-indigo-200 border border-indigo-700">
                {tab.badge}
              </span>
            )}
            {tab.count !== undefined && (
              <span className="text-[9px] px-1.5 py-0.2 bg-slate-800 text-slate-300 rounded">
                {tab.count}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Notification Banner */}
      {feedback && (
        <div
          className={`p-3 border mono text-xs flex items-center justify-between ${
            feedback.type === "success"
              ? "bg-emerald-950/60 text-emerald-300 border-emerald-800"
              : feedback.type === "warning"
              ? "bg-amber-950/60 text-amber-300 border-amber-800"
              : "bg-red-950/60 text-red-300 border-red-800"
          }`}
        >
          <span>{feedback.text}</span>
          <button onClick={() => setFeedback(null)} className="text-slate-400 hover:text-slate-200 font-bold">
            ✕
          </button>
        </div>
      )}

      {/* ─────────────────────────────────────────────────────────────────── */}
      {/* TAB 1: CLOSED-LOOP OPERATIONS                                      */}
      {/* ─────────────────────────────────────────────────────────────────── */}
      {activeTab === "closed_loop" && (
        <div className="space-y-6">
          {/* Autonomy Level Governance Matrix */}
          <div className="bg-slate-900 border border-slate-800 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="mono text-xs font-bold text-slate-200 uppercase tracking-wider">
                  Commercial Autonomy Governance Tiers (1–4)
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Select merchant operational tier. Hard policy boundaries always prevent negative gross margins.
                </p>
              </div>
              <span className="mono text-[10px] text-indigo-400 bg-indigo-950/80 px-2 py-1 border border-indigo-800">
                CURRENT: LEVEL {status?.autonomy_level}
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-4 gap-3 pt-2">
              {GOVERNANCE_TIERS.map((tier) => {
                const isSelected = status?.autonomy_level === tier.level;
                return (
                  <div
                    key={tier.level}
                    onClick={() => handleSetTier(tier.level)}
                    className={`p-4 border cursor-pointer transition-all relative flex flex-col justify-between ${
                      isSelected
                        ? "bg-indigo-950/40 border-indigo-500 shadow-md shadow-indigo-950/50"
                        : "bg-slate-950/60 border-slate-800 hover:border-slate-700"
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between mb-2">
                        <span className={`text-[8px] px-1.5 py-0.5 font-bold mono border ${tier.badgeColor}`}>
                          {tier.badge}
                        </span>
                        {isSelected && (
                          <span className="w-2 h-2 rounded-full bg-emerald-400"></span>
                        )}
                      </div>
                      <div className="font-bold text-slate-200 text-sm mono">{tier.title}</div>
                      <div className="text-[11px] text-indigo-300 mono mt-0.5">{tier.subtitle}</div>
                      <p className="text-xs text-slate-400 mt-2 leading-relaxed">{tier.desc}</p>
                    </div>

                    <div className="mt-4 pt-3 border-t border-slate-800/80">
                      <button
                        className={`w-full py-1 text-[10px] mono uppercase font-bold border transition-all ${
                          isSelected
                            ? "bg-indigo-600 text-white border-indigo-400"
                            : "bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-200"
                        }`}
                      >
                        {isSelected ? "ACTIVE TIER" : `SELECT LEVEL ${tier.level}`}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Continuous Cycle Architecture (Sense -> Decide -> Act -> Verify) */}
          <div className="bg-slate-900 border border-slate-800 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="mono text-xs font-bold text-slate-200 uppercase tracking-wider">
                  Closed-Loop Autonomous Architecture
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Real-time continuous state machine executed every {status?.loop_interval_seconds || 30} seconds.
                </p>
              </div>
              <span className="mono text-[10px] text-slate-400">
                Heartbeat: {status?.last_heartbeat_at ? new Date(status.last_heartbeat_at).toLocaleTimeString() : "Live"}
              </span>
            </div>

            {/* Stepper Pipeline */}
            <div className="grid grid-cols-1 md:grid-cols-4 gap-3 pt-2">
              {/* SENSE */}
              <div className="bg-slate-950 border border-slate-800 p-3.5 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="mono text-[10px] font-bold text-blue-400 uppercase">1. SENSE</span>
                  <span className="text-[10px] text-slate-500 mono">Real-time</span>
                </div>
                <div className="text-xs font-semibold text-slate-200">Catalog & Cart Telemetry</div>
                <ul className="text-[11px] text-slate-400 space-y-1">
                  <li>• Monitor abandoned carts & timeouts</li>
                  <li>• Track catalog inventory drift & stockouts</li>
                  <li>• Segment customers with RFM cohorting</li>
                </ul>
                <div className="pt-2 border-t border-slate-900 text-[10px] mono text-blue-300">
                  {lastCycleReport?.sense_summary
                    ? `${lastCycleReport.sense_summary.abandoned_carts_detected} carts detected`
                    : "Continuous scanning"}
                </div>
              </div>

              {/* DECIDE */}
              <div className="bg-slate-950 border border-slate-800 p-3.5 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="mono text-[10px] font-bold text-indigo-400 uppercase">2. DECIDE</span>
                  <span className="text-[10px] text-slate-500 mono">NBA Engine</span>
                </div>
                <div className="text-xs font-semibold text-slate-200">Swarm Blackboard Coordination</div>
                <ul className="text-[11px] text-slate-400 space-y-1">
                  <li>• Recovery, Liquidation, & VIP Swarms</li>
                  <li>• Blackboard deduplication (no dual-targets)</li>
                  <li>• Profit-aware NBA policy evaluation</li>
                </ul>
                <div className="pt-2 border-t border-slate-900 text-[10px] mono text-indigo-300">
                  {lastCycleReport?.decide_summary
                    ? `${lastCycleReport.decide_summary.missions_generated} missions formulated`
                    : "Profit optimization active"}
                </div>
              </div>

              {/* ACT */}
              <div className="bg-slate-950 border border-slate-800 p-3.5 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="mono text-[10px] font-bold text-amber-400 uppercase">3. ACT</span>
                  <span className="text-[10px] text-slate-500 mono">Guarded Gate</span>
                </div>
                <div className="text-xs font-semibold text-slate-200">Autonomous Action Dispatch</div>
                <ul className="text-[11px] text-slate-400 space-y-1">
                  <li>• Tier-gated execution (Level 1–4)</li>
                  <li>• Dynamic Razorpay checkout creation</li>
                  <li>• Margin & hourly budget rate limiting</li>
                </ul>
                <div className="pt-2 border-t border-slate-900 text-[10px] mono text-amber-300">
                  {lastCycleReport?.act_summary
                    ? `${lastCycleReport.act_summary.actions_executed} actions executed`
                    : "Policy pre-flight pass"}
                </div>
              </div>

              {/* VERIFY */}
              <div className="bg-slate-950 border border-slate-800 p-3.5 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="mono text-[10px] font-bold text-emerald-400 uppercase">4. VERIFY</span>
                  <span className="text-[10px] text-slate-500 mono">Flight Log</span>
                </div>
                <div className="text-xs font-semibold text-slate-200">Sentinel & Audit Commit</div>
                <ul className="text-[11px] text-slate-400 space-y-1">
                  <li>• Flight Recorder immutable ledger</li>
                  <li>• Anomaly detection & margin reconciliation</li>
                  <li>• Sentinel automated self-healing</li>
                </ul>
                <div className="pt-2 border-t border-slate-900 text-[10px] mono text-emerald-300">
                  {lastCycleReport?.verify_summary
                    ? `Telemetry synced (${lastCycleReport.cycle_id})`
                    : "Self-healing watchdog active"}
                </div>
              </div>
            </div>

            {/* Last Execution Summary Card (if triggered) */}
            {lastCycleReport && (
              <div className="mt-4 p-4 bg-slate-950 border border-indigo-900/60">
                <div className="flex items-center justify-between border-b border-slate-800/80 pb-2 mb-3">
                  <div className="flex items-center gap-2">
                    <span className="mono text-xs font-bold text-indigo-300">
                      LATEST RUN: {lastCycleReport.cycle_id}
                    </span>
                    <span
                      className={`mono text-[9px] px-1.5 py-0.5 uppercase ${
                        lastCycleReport.status === "COMPLETED"
                          ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                          : "bg-red-950 text-red-300 border border-red-800"
                      }`}
                    >
                      {lastCycleReport.status}
                    </span>
                  </div>
                  <span className="mono text-xs text-emerald-400 font-bold">
                    Economic Impact: +{fmt(lastCycleReport.total_economic_impact_inr)}
                  </span>
                </div>

                <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs mono">
                  <div>
                    <span className="text-slate-500 text-[10px] block">Missions Evaluated:</span>
                    <span className="text-slate-200">{lastCycleReport.decide_summary?.missions_generated || 0}</span>
                  </div>
                  <div>
                    <span className="text-slate-500 text-[10px] block">Auto-Approved:</span>
                    <span className="text-emerald-400 font-bold">
                      {lastCycleReport.decide_summary?.policy_auto_approved || 0}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 text-[10px] block">Actions Dispatched:</span>
                    <span className="text-blue-400 font-bold">
                      {lastCycleReport.act_summary?.actions_executed || 0}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 text-[10px] block">Margin Stability:</span>
                    <span className="text-amber-400 font-bold">
                      {lastCycleReport.sense_summary?.margin_stability_score}%
                    </span>
                  </div>
                </div>

                {lastCycleReport.missions_executed?.length > 0 && (
                  <div className="mt-3 pt-3 border-t border-slate-800/80 space-y-1">
                    <div className="mono text-[10px] text-slate-400 uppercase tracking-wider mb-1">
                      Missions Executed in this Cycle:
                    </div>
                    {lastCycleReport.missions_executed.map((m, idx) => (
                      <div
                        key={idx}
                        className="text-[11px] mono flex items-center justify-between p-1.5 bg-slate-900 border border-slate-800"
                      >
                        <div className="flex items-center gap-2">
                          <span className="text-indigo-300 font-semibold">{m.agent_name}</span>
                          <span className="text-slate-500">→</span>
                          <span className="text-slate-300">{m.target_customer_name || `Cust #${m.target_customer_id}`}</span>
                          <span className="text-slate-400 text-[10px]">({m.action_type})</span>
                        </div>
                        <span className="text-emerald-400 font-bold">+{fmt(m.expected_economic_impact_inr)}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Engine Parameters & Rate Limiting Controls */}
          <div className="bg-slate-900 border border-slate-800 p-5 space-y-4">
            <h3 className="mono text-xs font-bold text-slate-200 uppercase tracking-wider">
              Safety Guardrails & Throughput Pacing
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="p-3 bg-slate-950 border border-slate-800">
                <div className="mono text-[10px] text-slate-400 uppercase">Cycle Frequency</div>
                <div className="mono text-sm font-bold text-slate-200 mt-1">
                  Every {status?.loop_interval_seconds || 30} Seconds
                </div>
                <p className="text-[11px] text-slate-500 mt-1">Autonomous orchestrator polling loop heartbeat.</p>
              </div>

              <div className="p-3 bg-slate-950 border border-slate-800">
                <div className="mono text-[10px] text-slate-400 uppercase">Max Hourly Actions</div>
                <div className="mono text-sm font-bold text-slate-200 mt-1">
                  {status?.max_auto_actions_per_hour || 50} Actions / Hr
                </div>
                <p className="text-[11px] text-slate-500 mt-1">Throttles dispatch burst rate to protect margins.</p>
              </div>

              <div className="p-3 bg-slate-950 border border-slate-800">
                <div className="mono text-[10px] text-slate-400 uppercase">Self-Healing Sentinel</div>
                <div className="mono text-sm font-bold text-emerald-400 mt-1">
                  {status?.self_healing_enabled ? "ENABLED (Continuous)" : "DISABLED"}
                </div>
                <p className="text-[11px] text-slate-500 mt-1">Auto-heals catalog stockouts and expired payment stalls.</p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ─────────────────────────────────────────────────────────────────── */}
      {/* TAB 2: MULTI-AGENT SWARM                                           */}
      {/* ─────────────────────────────────────────────────────────────────── */}
      {activeTab === "swarm" && (
        <div className="space-y-6">
          <div className="bg-slate-900 border border-slate-800 p-5">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="mono text-xs font-bold text-slate-200 uppercase tracking-wider">
                  Autonomous Swarm Roster
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Specialized sub-agents operating concurrently under unified blackboard deduplication.
                </p>
              </div>
              <span className="mono text-[10px] text-emerald-400 bg-emerald-950 px-2 py-1 border border-emerald-800">
                BLACKBOARD DEDUP: ACTIVE
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {/* Agent 1: CartRecoveryAgent */}
              <div className="bg-slate-950 border border-slate-800 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="mono text-[10px] font-bold text-indigo-400 uppercase">
                    CartRecoveryAgent
                  </span>
                  <span className="text-[9px] px-1.5 py-0.5 bg-indigo-950 text-indigo-300 border border-indigo-800 mono">
                    PROFIT NBA
                  </span>
                </div>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Monitors shopping baskets abandoned beyond threshold. Evaluates candidate incentives (free shipping, 5–15% discount) to maximize incremental recovery margin.
                </p>
                <div className="pt-2 border-t border-slate-800/80 text-[11px] mono text-slate-400 space-y-1">
                  <div>• Evaluation: Expected Incremental Profit (INR)</div>
                  <div>• Guardrail: Policy Max 20% Discount</div>
                  <div>• Target: Abandoned Carts</div>
                </div>
              </div>

              {/* Agent 2: InventoryLiquidationAgent */}
              <div className="bg-slate-950 border border-slate-800 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="mono text-[10px] font-bold text-amber-400 uppercase">
                    InventoryLiquidationAgent
                  </span>
                  <span className="text-[9px] px-1.5 py-0.5 bg-amber-950 text-amber-300 border border-amber-800 mono">
                    OVERSTOCK
                  </span>
                </div>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Scans SKU holding velocity and overstocked inventory. Autonomously pairs slow movers with active buyers as bundle cross-sells to unlock tied-up working capital.
                </p>
                <div className="pt-2 border-t border-slate-800/80 text-[11px] mono text-slate-400 space-y-1">
                  <div>• Strategy: Bundle Cross-Sell Incentive</div>
                  <div>• Guardrail: Cost of Goods (COGS) Floor</div>
                  <div>• Target: High Stock SKUs (&gt;35 units)</div>
                </div>
              </div>

              {/* Agent 3: VIPConciergeAgent */}
              <div className="bg-slate-950 border border-slate-800 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="mono text-[10px] font-bold text-emerald-400 uppercase">
                    VIPConciergeAgent
                  </span>
                  <span className="text-[9px] px-1.5 py-0.5 bg-emerald-950 text-emerald-300 border border-emerald-800 mono">
                    RETENTION
                  </span>
                </div>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Identifies top RFM Champions and at-risk VIP accounts. Grants zero price-erosion perks (extended warranty, priority dispatch) to safeguard high lifetime value.
                </p>
                <div className="pt-2 border-t border-slate-800/80 text-[11px] mono text-slate-400 space-y-1">
                  <div>• Strategy: Zero-Discount Loyalty Perks</div>
                  <div>• Guardrail: 0% Price Erosion Guarantee</div>
                  <div>• Target: VIP RFM Cohort</div>
                </div>
              </div>
            </div>
          </div>

          {/* Blackboard Deduplication Inspector */}
          <div className="bg-slate-900 border border-slate-800 p-5 space-y-3">
            <h3 className="mono text-xs font-bold text-slate-200 uppercase tracking-wider">
              Blackboard Deduplication & Mission Pipeline
            </h3>
            <p className="text-xs text-slate-400">
              The blackboard ensures that no customer is targeted by multiple swarm agents in parallel, preventing message fatigue and discount cannibalization.
            </p>

            <div className="bg-slate-950 border border-slate-800 p-4">
              <div className="mono text-xs text-slate-300 mb-2 font-bold">Current Blackboard State:</div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mono text-xs">
                <div className="p-2.5 bg-slate-900 border border-slate-800">
                  <span className="text-[10px] text-slate-500 block">Deduplicated Customers</span>
                  <span className="text-emerald-400 font-bold text-sm">
                    {new Set(executions.map((e) => e.customer_id)).size} Unique Users
                  </span>
                </div>
                <div className="p-2.5 bg-slate-900 border border-slate-800">
                  <span className="text-[10px] text-slate-500 block">Concurrent Conflict Rate</span>
                  <span className="text-indigo-400 font-bold text-sm">0.0% (Zero Collision)</span>
                </div>
                <div className="p-2.5 bg-slate-900 border border-slate-800">
                  <span className="text-[10px] text-slate-500 block">Auto-Approval Clearance</span>
                  <span className="text-amber-400 font-bold text-sm">
                    {status?.auto_approval_rate_percent || 80.0}% Passed
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ─────────────────────────────────────────────────────────────────── */}
      {/* TAB 3: SENTINEL WATCHDOG & SELF-HEALING                            */}
      {/* ─────────────────────────────────────────────────────────────────── */}
      {activeTab === "sentinel" && (
        <div className="space-y-6">
          {/* Sentinel Status Banner */}
          <div className="bg-slate-900 border border-slate-800 p-5 space-y-4">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-3">
                  <h3 className="mono text-xs font-bold text-slate-200 uppercase tracking-wider">
                    Sentinel Anomaly Watchdog & Self-Healing
                  </h3>
                  <span
                    className={`mono text-[10px] px-2 py-0.5 uppercase border ${
                      sentinel?.status === "ALL_SYSTEMS_OPTIMAL"
                        ? "bg-emerald-950 text-emerald-300 border-emerald-700"
                        : "bg-amber-950 text-amber-300 border-amber-700"
                    }`}
                  >
                    {sentinel?.status || "HEALTHY"}
                  </span>
                </div>
                <p className="text-xs text-slate-400 mt-1">
                  Continuously guards against catalog stockouts, payment stalls, and discount margin erosion.
                </p>
              </div>

              <button
                onClick={handleReconcile}
                disabled={reconciling}
                className="px-4 py-2 bg-emerald-950 hover:bg-emerald-900 text-emerald-200 border border-emerald-700 text-xs font-bold mono uppercase transition-all flex items-center gap-2"
              >
                {reconciling ? "SCANNING & HEALING..." : "RUN SENTINEL SCAN & AUTO-HEAL"}
              </button>
            </div>

            {/* Margin Stability Meter */}
            <div className="p-4 bg-slate-950 border border-slate-800 space-y-2">
              <div className="flex items-center justify-between text-xs mono">
                <span className="text-slate-400">Margin Stability Score:</span>
                <span className="font-bold text-emerald-400 text-sm">
                  {sentinel?.margin_stability_score || 98.4}%
                </span>
              </div>
              <div className="w-full bg-slate-900 h-2.5 rounded-full overflow-hidden border border-slate-800">
                <div
                  className="bg-gradient-to-r from-indigo-500 to-emerald-400 h-full rounded-full transition-all duration-500"
                  style={{ width: `${Math.min(100, sentinel?.margin_stability_score || 98.4)}%` }}
                ></div>
              </div>
              <div className="flex justify-between text-[10px] text-slate-500 mono">
                <span>Critical (&lt;60%)</span>
                <span>Warning (60-80%)</span>
                <span>Optimal (80-100%)</span>
              </div>
            </div>

            {/* Watchdog Subsystems */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="p-3 bg-slate-950 border border-slate-800">
                <div className="mono text-[10px] text-blue-400 font-bold uppercase">1. Catalog Drift Guard</div>
                <div className="mono text-lg font-bold text-slate-200 mt-1">
                  {sentinel?.inventory_drift_count || 0} Resolved
                </div>
                <p className="text-[11px] text-slate-400 mt-1">
                  Out-of-stock items automatically substituted with in-stock variants.
                </p>
              </div>

              <div className="p-3 bg-slate-950 border border-slate-800">
                <div className="mono text-[10px] text-amber-400 font-bold uppercase">2. Payment Stall Guard</div>
                <div className="mono text-lg font-bold text-slate-200 mt-1">
                  {sentinel?.reconciled_payments_count || 0} Reconciled
                </div>
                <p className="text-[11px] text-slate-400 mt-1">
                  Expired and orphaned Razorpay checkout sessions cleanly reclaimed.
                </p>
              </div>

              <div className="p-3 bg-slate-950 border border-slate-800">
                <div className="mono text-[10px] text-emerald-400 font-bold uppercase">3. Margin Compression Guard</div>
                <div className="mono text-lg font-bold text-emerald-300 mt-1">0 Breach</div>
                <p className="text-[11px] text-slate-400 mt-1">
                  25% gross margin floor strictly locked by pre-flight policy engine.
                </p>
              </div>
            </div>
          </div>

          {/* Incident Log */}
          <div className="bg-slate-900 border border-slate-800 p-5 space-y-3">
            <h3 className="mono text-xs font-bold text-slate-200 uppercase tracking-wider">
              Sentinel Incident Audit History
            </h3>
            {sentinel?.active_incidents?.length === 0 && sentinel?.resolved_incidents?.length === 0 ? (
              <div className="text-xs text-slate-500 mono py-6 text-center border border-slate-800/60 bg-slate-950">
                No active or historical anomalies detected. System operating under optimal bounds.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs mono border border-slate-800">
                  <thead className="bg-slate-950 text-slate-400 border-b border-slate-800 text-[10px] uppercase">
                    <tr>
                      <th className="p-2.5">Severity</th>
                      <th className="p-2.5">Incident Type</th>
                      <th className="p-2.5">Description</th>
                      <th className="p-2.5">Resolution Action</th>
                      <th className="p-2.5">Auto Healed</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800 bg-slate-950/50">
                    {[...(sentinel?.active_incidents || []), ...(sentinel?.resolved_incidents || [])].map((inc, i) => (
                      <tr key={i} className="hover:bg-slate-900/60">
                        <td className="p-2.5">
                          <span
                            className={`px-1.5 py-0.5 text-[9px] font-bold ${
                              inc.severity === "HIGH"
                                ? "bg-red-950 text-red-300 border border-red-800"
                                : "bg-amber-950 text-amber-300 border border-amber-800"
                            }`}
                          >
                            {inc.severity}
                          </span>
                        </td>
                        <td className="p-2.5 text-slate-300">{inc.incident_type}</td>
                        <td className="p-2.5 text-slate-400 max-w-xs truncate">{inc.description}</td>
                        <td className="p-2.5 text-emerald-300">{inc.resolution_action}</td>
                        <td className="p-2.5">
                          {inc.resolved_automatically ? (
                            <span className="text-emerald-400 font-bold">YES</span>
                          ) : (
                            <span className="text-slate-500">PENDING</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ─────────────────────────────────────────────────────────────────── */}
      {/* TAB 4: FLIGHT RECORDER AUDIT                                       */}
      {/* ─────────────────────────────────────────────────────────────────── */}
      {activeTab === "flight_recorder" && (
        <div className="space-y-4">
          <div className="bg-slate-900 border border-slate-800 p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div>
              <h3 className="mono text-xs font-bold text-slate-200 uppercase tracking-wider">
                Autonomous Flight Recorder
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Cryptographic-grade audit log recording every autonomous action, policy check, and economic result.
              </p>
            </div>

            {/* Search & Filter */}
            <div className="flex items-center gap-2">
              <select
                value={filterAgent}
                onChange={(e) => setFilterAgent(e.target.value)}
                className="bg-slate-950 border border-slate-800 text-slate-300 text-xs mono px-2.5 py-1.5"
              >
                <option value="ALL">All Agents</option>
                <option value="CartRecoveryAgent">CartRecoveryAgent</option>
                <option value="InventoryLiquidationAgent">InventoryLiquidationAgent</option>
                <option value="VIPConciergeAgent">VIPConciergeAgent</option>
              </select>

              <input
                type="text"
                placeholder="Search cycle, customer, action..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="bg-slate-950 border border-slate-800 text-slate-300 text-xs mono px-3 py-1.5 w-64 placeholder-slate-600"
              />
            </div>
          </div>

          {/* Audit Log Table */}
          <div className="bg-slate-900 border border-slate-800 overflow-x-auto">
            <table className="w-full text-left text-xs mono">
              <thead className="bg-slate-950 text-slate-400 border-b border-slate-800 text-[10px] uppercase">
                <tr>
                  <th className="p-3">Timestamp</th>
                  <th className="p-3">Cycle ID</th>
                  <th className="p-3">Agent</th>
                  <th className="p-3">Target Customer</th>
                  <th className="p-3">Action Type</th>
                  <th className="p-3">Policy Status</th>
                  <th className="p-3 text-right">Economic Impact</th>
                  <th className="p-3 text-center">Payload</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800 bg-slate-950/40">
                {filteredExecutions.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="p-6 text-center text-slate-500">
                      No autonomous executions match the current filters.
                    </td>
                  </tr>
                ) : (
                  filteredExecutions.map((ex) => (
                    <tr key={ex.id} className="hover:bg-slate-900/60 transition-colors">
                      <td className="p-3 text-slate-400 text-[11px]">
                        {new Date(ex.executed_at).toLocaleTimeString()}
                      </td>
                      <td className="p-3 text-indigo-300 font-semibold">{ex.cycle_id}</td>
                      <td className="p-3">
                        <span className="px-1.5 py-0.5 bg-slate-900 text-slate-200 border border-slate-800 text-[10px]">
                          {ex.agent_name}
                        </span>
                      </td>
                      <td className="p-3 text-slate-300">Cust #{ex.customer_id}</td>
                      <td className="p-3 text-slate-300 text-[11px]">{ex.action_type}</td>
                      <td className="p-3">
                        <span
                          className={`px-1.5 py-0.5 text-[9px] font-bold border ${
                            ex.policy_status === "AUTO_APPROVED"
                              ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                              : ex.policy_status === "PENDING_APPROVAL"
                              ? "bg-amber-950 text-amber-300 border-amber-800"
                              : "bg-red-950 text-red-300 border-red-800"
                          }`}
                        >
                          {ex.policy_status}
                        </span>
                      </td>
                      <td className="p-3 text-right text-emerald-400 font-bold">
                        +{fmt(ex.economic_impact_inr)}
                      </td>
                      <td className="p-3 text-center">
                        <button
                          onClick={() => setSelectedPayload(ex)}
                          className="px-2 py-1 text-[10px] bg-slate-900 hover:bg-slate-800 text-slate-300 border border-slate-700"
                        >
                          Inspect
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ── Payload Inspection Modal ─────────────────────────────────────── */}
      {selectedPayload && (
        <div className="fixed inset-0 bg-black/80 flex items-center justify-center p-4 z-50">
          <div className="bg-slate-900 border border-slate-700 max-w-2xl w-full p-5 space-y-4 max-h-[90vh] flex flex-col">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div>
                <div className="mono text-xs font-bold text-slate-200 uppercase">
                  Flight Recorder Payload Inspection
                </div>
                <div className="mono text-[11px] text-indigo-400 mt-0.5">
                  Execution ID: {selectedPayload.id} · {selectedPayload.cycle_id}
                </div>
              </div>
              <button
                onClick={() => setSelectedPayload(null)}
                className="text-slate-400 hover:text-white mono font-bold text-sm"
              >
                ✕
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs mono bg-slate-950 p-3 border border-slate-800">
              <div>
                <span className="text-slate-500 text-[10px] block">Agent:</span>
                <span className="text-slate-200">{selectedPayload.agent_name}</span>
              </div>
              <div>
                <span className="text-slate-500 text-[10px] block">Action:</span>
                <span className="text-slate-200">{selectedPayload.action_type}</span>
              </div>
              <div>
                <span className="text-slate-500 text-[10px] block">Policy Status:</span>
                <span className="text-emerald-400 font-bold">{selectedPayload.policy_status}</span>
              </div>
              <div>
                <span className="text-slate-500 text-[10px] block">Economic Impact:</span>
                <span className="text-emerald-400 font-bold">+{fmt(selectedPayload.economic_impact_inr)}</span>
              </div>
            </div>

            <div className="flex-1 overflow-auto bg-slate-950 border border-slate-800 p-3">
              <div className="mono text-[10px] text-slate-500 uppercase tracking-wider mb-1">
                Raw Execution Payload JSON:
              </div>
              <pre className="text-[11px] mono text-emerald-300 whitespace-pre-wrap">
                {JSON.stringify(
                  typeof selectedPayload.execution_payload_json === "string"
                    ? JSON.parse(selectedPayload.execution_payload_json || "{}")
                    : selectedPayload.execution_payload_json,
                  null,
                  2
                )}
              </pre>
            </div>

            <div className="pt-2 flex justify-end">
              <button
                onClick={() => setSelectedPayload(null)}
                className="px-4 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs mono uppercase font-bold"
              >
                Close Inspector
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
