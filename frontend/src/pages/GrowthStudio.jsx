import React, { useState, useEffect } from "react";
import {
  getNBA,
  evaluateNBA,
  executeNBA,
  getCohorts,
  getInventoryYield,
  getGrowthTriggers,
  detectGrowthTriggers,
  simulateCampaign,
} from "../api/client";

const fmt = (v) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(v || 0);

const pct = (v) => `${Math.round(v || 0)}%`;

export default function GrowthStudio() {
  const [activeTab, setActiveTab] = useState("nba"); // nba | cohorts | yield | simulator | triggers
  const [loading, setLoading] = useState(true);

  // NBA Data
  const [nbaList, setNbaList] = useState([]);
  const [selectedNbaIdx, setSelectedNbaIdx] = useState(0);
  const [executing, setExecuting] = useState(false);
  const [execMessage, setExecMessage] = useState(null);

  // Cohorts Data
  const [cohortSummary, setCohortSummary] = useState(null);
  const [cohortFilter, setCohortFilter] = useState("ALL");

  // Inventory Yield Data
  const [yieldMatrix, setYieldMatrix] = useState(null);
  const [quadrantFilter, setQuadrantFilter] = useState("ALL");

  // Growth Triggers Data
  const [triggersList, setTriggersList] = useState([]);

  // Campaign Simulator Form State
  const [simForm, setSimForm] = useState({
    target_cohort: "ALL",
    incentive_type: "DISCOUNT_PERCENT",
    incentive_value: 10.0,
    campaign_budget_inr: 50000.0,
    projected_audience_scale: 80,
  });
  const [simResult, setSimResult] = useState(null);
  const [simulating, setSimulating] = useState(false);

  // Initial Load
  const fetchAllData = async () => {
    setLoading(true);
    try {
      const [nbaRes, cohortRes, yieldRes, trigRes] = await Promise.all([
        getNBA(),
        getCohorts(),
        getInventoryYield(),
        getGrowthTriggers(),
      ]);
      setNbaList(nbaRes.data.evaluations || []);
      setCohortSummary(cohortRes.data);
      setYieldMatrix(yieldRes.data);
      setTriggersList(trigRes.data.triggers || []);

      // Initial simulation
      const simRes = await simulateCampaign(simForm);
      setSimResult(simRes.data);
    } catch (err) {
      console.error("Failed to load Growth Intelligence data:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAllData();
  }, []);

  // Handle NBA Action Execution
  const handleExecuteNBA = async (evaluation, action) => {
    setExecuting(true);
    setExecMessage(null);
    try {
      const res = await executeNBA({
        customer_id: evaluation.customer_id,
        action_type: action.action_type,
        discount_percent: action.discount_percent || 0,
        discount_amount_inr: action.discount_amount_inr || 0,
        note: `Executed optimal action via Growth Studio: ${action.label}`,
      });
      setExecMessage({
        type: "success",
        text: `Successfully executed: ${action.label} for ${evaluation.customer_name}! Audit Log recorded.`,
      });
      // Refresh NBA
      const updated = await getNBA();
      setNbaList(updated.data.evaluations || []);
    } catch (err) {
      setExecMessage({
        type: "error",
        text: err.response?.data?.detail || "Execution failed. Check merchant policy guardrails.",
      });
    } finally {
      setExecuting(false);
    }
  };

  // Handle Campaign Simulation Form Change
  const handleSimChange = (field, value) => {
    const updated = { ...simForm, [field]: value };
    setSimForm(updated);
    runSimulation(updated);
  };

  const runSimulation = async (params) => {
    setSimulating(true);
    try {
      const res = await simulateCampaign(params);
      setSimResult(res.data);
    } catch (err) {
      console.error("Simulation error:", err);
    } finally {
      setSimulating(false);
    }
  };

  const selectedEvaluation = nbaList[selectedNbaIdx] || nbaList[0];

  if (loading) {
    return (
      <div className="flex items-center justify-center h-80">
        <div className="text-center space-y-3">
          <div className="w-8 h-8 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin mx-auto" />
          <div className="mono text-xs text-slate-400 uppercase tracking-widest">
            Loading Growth Intelligence Models...
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-[1400px] mx-auto space-y-6 pb-12">
      {/* ── Page Header & Top Metrics ─────────────────────────────────────── */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold text-slate-100 tracking-tight">
              Growth Intelligence Studio
            </h1>
            <span
              className="mono text-[9px] px-2 py-0.5 uppercase tracking-widest font-semibold border"
              style={{
                background: "rgba(16, 185, 129, 0.12)",
                color: "#10b981",
                borderColor: "rgba(16, 185, 129, 0.3)",
              }}
            >
              Phase 4 · Profit-Aware NBA
            </span>
          </div>
          <p className="mono text-xs text-slate-400 mt-1">
            Mathematical Expected Profit Optimization · Predictive RFM Cohorts · Margin Defense · Inventory Yield
          </p>
        </div>

        {/* Top KPI Snapshot */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="bg-slate-900 border border-slate-800 px-3 py-2">
            <div className="mono text-[9px] text-slate-500 uppercase tracking-wider">Projected LTV</div>
            <div className="mono text-sm font-black text-emerald-400">
              {fmt(cohortSummary?.total_projected_ltv_inr)}
            </div>
          </div>
          <div className="bg-slate-900 border border-slate-800 px-3 py-2">
            <div className="mono text-[9px] text-slate-500 uppercase tracking-wider">Gross Profit Pool</div>
            <div className="mono text-sm font-black text-blue-400">
              {fmt(yieldMatrix?.total_gross_profit_potential_inr)}
            </div>
          </div>
          <div className="bg-slate-900 border border-slate-800 px-3 py-2">
            <div className="mono text-[9px] text-slate-500 uppercase tracking-wider">Avg Churn Risk</div>
            <div className="mono text-sm font-black text-amber-400">
              {pct((cohortSummary?.average_churn_probability || 0) * 100)}
            </div>
          </div>
          <div className="bg-slate-900 border border-slate-800 px-3 py-2">
            <div className="mono text-[9px] text-slate-500 uppercase tracking-wider">Growth Triggers</div>
            <div className="mono text-sm font-black text-purple-400">
              {triggersList.length} Active
            </div>
          </div>
        </div>
      </div>

      {/* ── Main Tab Navigation ───────────────────────────────────────────── */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-2">
        {[
          { id: "nba", label: "Next Best Action (NBA) Engine", badge: "Profit-Aware" },
          { id: "cohorts", label: "Predictive RFM & LTV Cohorts", count: cohortSummary?.total_customers },
          { id: "yield", label: "Product Margin & Yield Matrix", count: yieldMatrix?.total_products },
          { id: "simulator", label: "Campaign Profit Simulator", badge: "Monte Carlo" },
          { id: "triggers", label: "Autonomous Growth Triggers", count: triggersList.length },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`px-4 py-2 text-xs font-semibold mono uppercase tracking-wider transition-all flex items-center gap-2 border ${
              activeTab === tab.id
                ? "bg-blue-950 text-blue-300 border-blue-600 shadow-sm"
                : "bg-slate-900/60 text-slate-400 border-slate-800 hover:text-slate-200 hover:border-slate-700"
            }`}
          >
            {tab.label}
            {tab.badge && (
              <span className="text-[8px] px-1 py-0.5 bg-emerald-950 text-emerald-300 border border-emerald-800">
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

      {/* ══════════════════════════════════════════════════════════════════════
          TAB 1: NEXT BEST ACTION (NBA) DECISION ENGINE
      ══════════════════════════════════════════════════════════════════════ */}
      {activeTab === "nba" && (
        <div className="space-y-6">
          {/* Mathematical Rationale Banner */}
          <div className="p-4 bg-slate-900/80 border border-slate-800 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-emerald-400" />
                <span className="mono text-xs font-bold uppercase tracking-wider text-emerald-400">
                  Mathematical Expected Profit Optimization:
                </span>
                <code className="mono text-[11px] bg-slate-950 px-2 py-0.5 text-slate-300 border border-slate-800">
                  E[ΔProfit] = P(Convert|a) × [Revenue(a) × Margin% − Cost(a)] − Baseline
                </code>
              </div>
              <p className="text-xs text-slate-400">
                Unlike naive recovery bots that erode margin by discounting everything, the NBA Engine compares candidate actions and chooses{" "}
                <strong className="text-slate-200">DO_NOTHING</strong> when the expected incremental return is non-positive (e.g. low-ticket carts).
              </p>
            </div>
            <button
              onClick={fetchAllData}
              className="px-3 py-1.5 mono text-[10px] uppercase tracking-wider bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 shrink-0"
            >
              Recalculate All
            </button>
          </div>

          {/* Feedback banner */}
          {execMessage && (
            <div
              className={`p-3 border mono text-xs flex items-center justify-between ${
                execMessage.type === "success"
                  ? "bg-emerald-950/50 text-emerald-300 border-emerald-800"
                  : "bg-red-950/50 text-red-300 border-red-800"
              }`}
            >
              <span>{execMessage.text}</span>
              <button onClick={() => setExecMessage(null)} className="text-slate-400 hover:text-slate-200">
                ✕
              </button>
            </div>
          )}

          {/* NBA Customer Split Screen */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Left: Customer List */}
            <div className="lg:col-span-4 space-y-3">
              <div className="mono text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Active Customer Baskets & Recovery Queues ({nbaList.length})
              </div>
              <div className="space-y-2">
                {nbaList.map((evaluation, idx) => {
                  const isSelected = idx === selectedNbaIdx;
                  const isDoNothing = evaluation.optimal_action.action_type === "DO_NOTHING";
                  const isOptOut = evaluation.optimal_action.action_type === "NO_ACTION";

                  return (
                    <div
                      key={evaluation.customer_id}
                      onClick={() => setSelectedNbaIdx(idx)}
                      className={`p-3.5 border cursor-pointer transition-all ${
                        isSelected
                          ? "bg-slate-900 border-blue-500 shadow-md"
                          : "bg-slate-900/40 border-slate-800 hover:border-slate-700 hover:bg-slate-900/70"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-200 text-sm">
                          {evaluation.customer_name}
                        </span>
                        <span className="mono text-xs font-bold text-slate-300">
                          {fmt(evaluation.cart_value_inr)}
                        </span>
                      </div>

                      <div className="flex items-center gap-2 mt-2">
                        <span
                          className={`mono text-[9px] px-1.5 py-0.5 uppercase tracking-wide border ${
                            evaluation.cohort === "CHAMPIONS"
                              ? "bg-purple-950 text-purple-300 border-purple-800"
                              : evaluation.cohort === "AT_RISK_HIGH_VALUE"
                              ? "bg-red-950 text-red-300 border-red-800"
                              : evaluation.cohort === "PRICE_SENSITIVE"
                              ? "bg-amber-950 text-amber-300 border-amber-800"
                              : "bg-blue-950 text-blue-300 border-blue-800"
                          }`}
                        >
                          {evaluation.cohort}
                        </span>

                        <span
                          className={`mono text-[9px] px-1.5 py-0.5 uppercase font-bold ${
                            isDoNothing
                              ? "bg-slate-800 text-slate-300"
                              : isOptOut
                              ? "bg-red-950 text-red-400"
                              : "bg-emerald-950 text-emerald-400"
                          }`}
                        >
                          {evaluation.optimal_action.action_type}
                        </span>
                      </div>

                      <div className="mt-2 flex items-center justify-between text-[11px] text-slate-400 mono">
                        <span>Elasticity: {evaluation.price_elasticity}</span>
                        <span>
                          E[ΔProfit]:{" "}
                          <strong
                            className={
                              evaluation.optimal_action.expected_incremental_profit_inr > 0
                                ? "text-emerald-400"
                                : "text-slate-400"
                            }
                          >
                            {evaluation.optimal_action.expected_incremental_profit_inr > 0 ? "+" : ""}
                            {fmt(evaluation.optimal_action.expected_incremental_profit_inr)}
                          </strong>
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Right: Detailed NBA Evaluation & Candidate Matrix */}
            <div className="lg:col-span-8 space-y-4">
              {selectedEvaluation && (
                <div className="bg-slate-900 border border-slate-800 p-5 space-y-5">
                  {/* Selected Customer Header */}
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-slate-800">
                    <div>
                      <div className="flex items-center gap-2">
                        <h2 className="text-base font-bold text-slate-100">
                          {selectedEvaluation.customer_name}
                        </h2>
                        <span className="mono text-[10px] text-slate-400">
                          (Segment: {selectedEvaluation.customer_segment})
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 mt-0.5">
                        Cart Value:{" "}
                        <strong className="text-slate-200">{fmt(selectedEvaluation.cart_value_inr)}</strong> · Basket Gross Margin:{" "}
                        <strong className="text-slate-200">{selectedEvaluation.basket_margin_percent}%</strong> · Baseline Conv:{" "}
                        <strong className="text-slate-200">{pct(selectedEvaluation.baseline_conversion_prob * 100)}</strong>
                      </p>
                    </div>

                    {/* Policy Status Badge */}
                    <div className="flex items-center gap-2">
                      <span
                        className={`mono text-[10px] px-2.5 py-1 uppercase font-bold border ${
                          selectedEvaluation.optimal_action.policy_status === "AUTO_APPROVED"
                            ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                            : selectedEvaluation.optimal_action.policy_status === "PENDING_APPROVAL"
                            ? "bg-amber-950 text-amber-300 border-amber-800"
                            : selectedEvaluation.optimal_action.policy_status === "HARD_BLOCKED"
                            ? "bg-red-950 text-red-300 border-red-800"
                            : "bg-slate-800 text-slate-300 border-slate-700"
                        }`}
                      >
                        {selectedEvaluation.optimal_action.policy_status}
                      </span>
                    </div>
                  </div>

                  {/* Decision Reasoning Box */}
                  <div className="p-3.5 bg-slate-950 border border-slate-800 rounded space-y-1.5">
                    <div className="flex items-center gap-2">
                      <span className="mono text-[10px] font-bold uppercase tracking-wider text-blue-400">
                        Agent Decision Rationale:
                      </span>
                      <span className="mono text-[10px] px-1.5 py-0.5 bg-blue-950 text-blue-300 border border-blue-900">
                        {selectedEvaluation.optimal_action.label}
                      </span>
                    </div>
                    <p className="text-xs text-slate-300 leading-relaxed">
                      {selectedEvaluation.decision_reasoning}
                    </p>
                    <div className="mono text-[10px] text-slate-500 pt-1 border-t border-slate-900">
                      {selectedEvaluation.policy_guardrail_note}
                    </div>
                  </div>

                  {/* Candidate Actions Ranked Table */}
                  <div className="space-y-2">
                    <div className="mono text-[10px] font-bold uppercase tracking-wider text-slate-400">
                      Candidate Actions Evaluated by Profit Engine
                    </div>

                    <div className="overflow-x-auto border border-slate-800">
                      <table className="w-full text-left text-xs border-collapse">
                        <thead>
                          <tr className="bg-slate-950 border-b border-slate-800 mono text-[9px] uppercase text-slate-400">
                            <th className="p-2.5">Candidate Action</th>
                            <th className="p-2.5">Incentive</th>
                            <th className="p-2.5">Conv Prob</th>
                            <th className="p-2.5">Exp Revenue</th>
                            <th className="p-2.5">Exp Gross Profit</th>
                            <th className="p-2.5">E[ΔProfit]</th>
                            <th className="p-2.5">Policy</th>
                            <th className="p-2.5 text-right">Action</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800">
                          {selectedEvaluation.candidate_actions.map((action, aIdx) => {
                            const isOpt = action.is_optimal;
                            const isBlocked = action.policy_status === "HARD_BLOCKED";

                            return (
                              <tr
                                key={aIdx}
                                className={`transition-colors ${
                                  isOpt
                                    ? "bg-emerald-950/20"
                                    : isBlocked
                                    ? "bg-red-950/10 opacity-70"
                                    : "hover:bg-slate-800/40"
                                }`}
                              >
                                <td className="p-2.5">
                                  <div className="font-semibold text-slate-200 flex items-center gap-1.5">
                                    {action.label}
                                    {isOpt && (
                                      <span className="mono text-[8px] px-1 py-0.2 bg-emerald-500 text-slate-950 font-black rounded">
                                        OPTIMAL
                                      </span>
                                    )}
                                  </div>
                                  <div className="text-[10px] text-slate-400 line-clamp-1">
                                    {action.description}
                                  </div>
                                </td>

                                <td className="p-2.5 mono">
                                  {action.discount_percent > 0 ? (
                                    <span className="text-amber-400">{action.discount_percent}%</span>
                                  ) : action.incentive_cost_inr > 0 ? (
                                    <span className="text-slate-300">{fmt(action.incentive_cost_inr)}</span>
                                  ) : (
                                    <span className="text-slate-500">₹0</span>
                                  )}
                                </td>

                                <td className="p-2.5 mono font-semibold text-slate-200">
                                  {pct(action.projected_conversion_prob * 100)}
                                </td>

                                <td className="p-2.5 mono text-slate-300">
                                  {fmt(action.expected_revenue_inr)}
                                </td>

                                <td className="p-2.5 mono font-semibold text-slate-200">
                                  {fmt(action.expected_gross_profit_inr)}
                                </td>

                                <td className="p-2.5 mono font-black">
                                  <span
                                    className={
                                      action.expected_incremental_profit_inr > 0
                                        ? "text-emerald-400"
                                        : action.expected_incremental_profit_inr < 0
                                        ? "text-red-400"
                                        : "text-slate-400"
                                    }
                                  >
                                    {action.expected_incremental_profit_inr > 0 ? "+" : ""}
                                    {fmt(action.expected_incremental_profit_inr)}
                                  </span>
                                </td>

                                <td className="p-2.5 mono text-[10px]">
                                  <span
                                    className={`px-1.5 py-0.5 rounded ${
                                      action.policy_status === "AUTO_APPROVED"
                                        ? "bg-emerald-950 text-emerald-300"
                                        : action.policy_status === "PENDING_APPROVAL"
                                        ? "bg-amber-950 text-amber-300"
                                        : action.policy_status === "HARD_BLOCKED"
                                        ? "bg-red-950 text-red-300"
                                        : "bg-slate-800 text-slate-400"
                                    }`}
                                  >
                                    {action.policy_status}
                                  </span>
                                </td>

                                <td className="p-2.5 text-right">
                                  <button
                                    disabled={isBlocked || executing || selectedEvaluation.customer_segment === "AT_RISK" && action.action_type !== "NO_ACTION"}
                                    onClick={() => handleExecuteNBA(selectedEvaluation, action)}
                                    className={`mono text-[9px] px-2.5 py-1 uppercase tracking-wider font-semibold border ${
                                      isOpt
                                        ? "bg-emerald-600 hover:bg-emerald-500 text-slate-950 border-emerald-400"
                                        : isBlocked
                                        ? "bg-slate-800 text-slate-500 border-slate-700 cursor-not-allowed"
                                        : "bg-slate-800 hover:bg-slate-700 text-slate-300 border-slate-700"
                                    }`}
                                  >
                                    {isOpt ? "Execute NBA" : "Select"}
                                  </button>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ══════════════════════════════════════════════════════════════════════
          TAB 2: PREDICTIVE RFM & LTV CUSTOMER COHORTS
      ══════════════════════════════════════════════════════════════════════ */}
      {activeTab === "cohorts" && (
        <div className="space-y-6">
          {/* Cohort Strategy Cards */}
          <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-5 gap-3">
            {[
              {
                cohort: "CHAMPIONS",
                color: "#c084fc",
                border: "#581c87",
                bg: "rgba(88, 28, 135, 0.2)",
                desc: "High Spend · Recent · Low Churn (<15%)",
                playbook: "VIP loyalty concierge, zero price discounts.",
              },
              {
                cohort: "LOYALISTS",
                color: "#60a5fa",
                border: "#1e3a5f",
                bg: "rgba(30, 58, 95, 0.2)",
                desc: "Frequent · Steady AOV · Moderate Elasticity",
                playbook: "Cross-sell high-margin accessory bundles.",
              },
              {
                cohort: "AT_RISK_HIGH_VALUE",
                color: "#f87171",
                border: "#7f1d1d",
                bg: "rgba(127, 29, 29, 0.2)",
                desc: "High Lifetime Spend · High Lapse (>96h)",
                playbook: "Policy-approved win-back incentives.",
              },
              {
                cohort: "PRICE_SENSITIVE",
                color: "#fbbf24",
                border: "#78350f",
                bg: "rgba(120, 53, 15, 0.2)",
                desc: "High Price Elasticity (>1.4) · Deal Seekers",
                playbook: "Targeted flash savings or free shipping.",
              },
              {
                cohort: "DORMANT",
                color: "#94a3b8",
                border: "#334155",
                bg: "rgba(51, 65, 85, 0.2)",
                desc: "Low Spend · High Inactivity (>7 days)",
                playbook: "Low-cost automated re-engagement.",
              },
            ].map((card) => {
              const count = cohortSummary?.cohort_distribution?.[card.cohort] || 0;
              const ltvVal = cohortSummary?.cohort_ltv_inr?.[card.cohort] || 0;

              return (
                <div
                  key={card.cohort}
                  onClick={() => setCohortFilter(cohortFilter === card.cohort ? "ALL" : card.cohort)}
                  className={`p-4 border cursor-pointer transition-all ${
                    cohortFilter === card.cohort ? "ring-2 ring-blue-400" : ""
                  }`}
                  style={{ background: card.bg, borderColor: card.border }}
                >
                  <div className="flex items-center justify-between">
                    <span className="mono text-[10px] font-bold uppercase tracking-wider" style={{ color: card.color }}>
                      {card.cohort.replace("_", " ")}
                    </span>
                    <span className="mono text-xs font-black text-slate-100 bg-slate-900/80 px-1.5 py-0.5 rounded">
                      {count}
                    </span>
                  </div>
                  <div className="mono text-base font-black text-slate-100 mt-2">
                    {fmt(ltvVal)}
                  </div>
                  <div className="text-[10px] text-slate-400 mt-1 line-clamp-1">{card.desc}</div>
                  <div className="mono text-[9px] text-slate-300 mt-2 pt-2 border-t border-slate-800/60">
                    {card.playbook}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Customer Cohort Table */}
          <div className="bg-slate-900 border border-slate-800 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div className="mono text-xs font-bold uppercase tracking-wider text-slate-300">
                Customer RFM & Lifetime Value Matrix
              </div>
              <div className="flex items-center gap-2">
                <span className="mono text-[10px] text-slate-500 uppercase">Filter:</span>
                <select
                  value={cohortFilter}
                  onChange={(e) => setCohortFilter(e.target.value)}
                  className="mono text-xs bg-slate-950 text-slate-200 border border-slate-700 px-2 py-1"
                >
                  <option value="ALL">All Cohorts</option>
                  <option value="CHAMPIONS">Champions</option>
                  <option value="LOYALISTS">Loyalists</option>
                  <option value="AT_RISK_HIGH_VALUE">At-Risk High-Value</option>
                  <option value="PRICE_SENSITIVE">Price-Sensitive</option>
                  <option value="DORMANT">Dormant</option>
                </select>
              </div>
            </div>

            <div className="overflow-x-auto border border-slate-800">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-950 border-b border-slate-800 mono text-[9px] uppercase text-slate-400">
                    <th className="p-3">Customer</th>
                    <th className="p-3">Cohort</th>
                    <th className="p-3">Recency</th>
                    <th className="p-3">Frequency</th>
                    <th className="p-3">Historical Spend</th>
                    <th className="p-3">Churn Probability</th>
                    <th className="p-3">Price Elasticity</th>
                    <th className="p-3">Projected LTV</th>
                    <th className="p-3">Recommended Playbook</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {cohortSummary?.profiles
                    ?.filter((p) => cohortFilter === "ALL" || p.cohort === cohortFilter)
                    .map((profile) => (
                      <tr key={profile.customer_id} className="hover:bg-slate-800/30">
                        <td className="p-3 font-semibold text-slate-200">
                          <div>{profile.customer_name}</div>
                          <div className="mono text-[10px] text-slate-500">{profile.customer_email}</div>
                        </td>

                        <td className="p-3">
                          <span className="mono text-[9px] px-1.5 py-0.5 uppercase bg-slate-800 text-slate-300 border border-slate-700">
                            {profile.cohort}
                          </span>
                        </td>

                        <td className="p-3 mono text-slate-300">
                          {profile.recency_days} days
                        </td>

                        <td className="p-3 mono text-slate-300 font-semibold">
                          {profile.frequency} orders
                        </td>

                        <td className="p-3 mono text-slate-200 font-bold">
                          {fmt(profile.monetary_total_inr)}
                        </td>

                        <td className="p-3 mono">
                          <div className="flex items-center gap-2">
                            <span
                              className={`font-semibold ${
                                profile.churn_probability > 0.6
                                  ? "text-red-400"
                                  : profile.churn_probability > 0.3
                                  ? "text-amber-400"
                                  : "text-emerald-400"
                              }`}
                            >
                              {pct(profile.churn_probability * 100)}
                            </span>
                          </div>
                        </td>

                        <td className="p-3 mono text-slate-300">
                          {profile.price_elasticity}
                        </td>

                        <td className="p-3 mono font-black text-emerald-400">
                          {fmt(profile.ltv_projected_inr)}
                        </td>

                        <td className="p-3 text-[11px] text-slate-400 max-w-xs">
                          {profile.playbook_strategy}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ══════════════════════════════════════════════════════════════════════
          TAB 3: PRODUCT MARGIN & INVENTORY YIELD MATRIX
      ══════════════════════════════════════════════════════════════════════ */}
      {activeTab === "yield" && (
        <div className="space-y-6">
          {/* Quadrant Overview Cards */}
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            {[
              {
                key: "STAR",
                title: "🌟 Stars",
                sub: "Margin >= 40% · Healthy Stock",
                desc: "Highest gross margin generators. Actively promote in A2A deals & cross-sells.",
                color: "#10b981",
              },
              {
                key: "CASH_COW",
                title: "🐄 Cash Cows",
                sub: "Margin 25–39% · Stable Volume",
                desc: "Reliable core revenue. Pair with high-margin accessories to boost blended cart margin.",
                color: "#60a5fa",
              },
              {
                key: "SLOW_MOVER",
                title: "📦 Slow Movers",
                sub: "Inventory > 35 · Low Velocity",
                desc: "Working capital drag. Liquidate through dynamic bundle add-on discounts.",
                color: "#fbbf24",
              },
              {
                key: "PROTECTED_MARGIN",
                title: "🛡️ Protected Margin",
                sub: "High Price · Low Stock",
                desc: "High scarcity value. Strictly enforce list price; reject promotional discounts.",
                color: "#f87171",
              },
            ].map((q) => {
              const count = yieldMatrix?.quadrant_counts?.[q.key] || 0;
              return (
                <div
                  key={q.key}
                  onClick={() => setQuadrantFilter(quadrantFilter === q.key ? "ALL" : q.key)}
                  className={`p-4 bg-slate-900 border cursor-pointer transition-all ${
                    quadrantFilter === q.key ? "border-blue-500 ring-1 ring-blue-500" : "border-slate-800"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-sm text-slate-100">{q.title}</span>
                    <span className="mono text-xs font-black px-2 py-0.5 bg-slate-800 text-slate-200 rounded">
                      {count} items
                    </span>
                  </div>
                  <div className="mono text-[10px] text-slate-400 mt-1">{q.sub}</div>
                  <p className="text-[11px] text-slate-400 mt-2 line-clamp-2">{q.desc}</p>
                </div>
              );
            })}
          </div>

          {/* Product Matrix Table */}
          <div className="bg-slate-900 border border-slate-800 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div className="mono text-xs font-bold uppercase tracking-wider text-slate-300">
                Catalog Profit Yield & Inventory Quadrants
              </div>
              <div className="flex items-center gap-2">
                <span className="mono text-[10px] text-slate-500 uppercase">Filter:</span>
                <select
                  value={quadrantFilter}
                  onChange={(e) => setQuadrantFilter(e.target.value)}
                  className="mono text-xs bg-slate-950 text-slate-200 border border-slate-700 px-2 py-1"
                >
                  <option value="ALL">All Quadrants</option>
                  <option value="STAR">Stars</option>
                  <option value="CASH_COW">Cash Cows</option>
                  <option value="SLOW_MOVER">Slow Movers</option>
                  <option value="PROTECTED_MARGIN">Protected Margin</option>
                </select>
              </div>
            </div>

            <div className="overflow-x-auto border border-slate-800">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-950 border-b border-slate-800 mono text-[9px] uppercase text-slate-400">
                    <th className="p-3">Product</th>
                    <th className="p-3">Category</th>
                    <th className="p-3">Price</th>
                    <th className="p-3">Gross Margin</th>
                    <th className="p-3">Stock Count</th>
                    <th className="p-3">Unit Profit</th>
                    <th className="p-3">Total Holding Value</th>
                    <th className="p-3">Quadrant</th>
                    <th className="p-3">Growth Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {Object.entries(yieldMatrix?.quadrants || {})
                    .flatMap(([qKey, items]) => items)
                    .filter((p) => quadrantFilter === "ALL" || p.quadrant === quadrantFilter)
                    .map((item) => (
                      <tr key={item.product_id} className="hover:bg-slate-800/30">
                        <td className="p-3 font-semibold text-slate-200">
                          {item.name}
                          <div className="mono text-[9px] text-slate-500">SKU: {item.sku || "N/A"}</div>
                        </td>

                        <td className="p-3 mono text-slate-400">{item.category}</td>

                        <td className="p-3 mono font-semibold text-slate-200">{fmt(item.price)}</td>

                        <td className="p-3 mono font-black text-emerald-400">{item.margin_percent}%</td>

                        <td className="p-3 mono">
                          <span
                            className={`px-1.5 py-0.5 rounded text-[10px] ${
                              item.inventory_count <= 5
                                ? "bg-red-950 text-red-300"
                                : item.inventory_count > 35
                                ? "bg-amber-950 text-amber-300"
                                : "bg-slate-800 text-slate-300"
                            }`}
                          >
                            {item.inventory_count} units
                          </span>
                        </td>

                        <td className="p-3 mono text-emerald-300">{fmt(item.unit_profit_inr)}</td>

                        <td className="p-3 mono text-slate-300">{fmt(item.total_inventory_value_inr)}</td>

                        <td className="p-3">
                          <span
                            className={`mono text-[9px] px-1.5 py-0.5 uppercase tracking-wide border ${
                              item.quadrant === "STAR"
                                ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                                : item.quadrant === "SLOW_MOVER"
                                ? "bg-amber-950 text-amber-300 border-amber-800"
                                : item.quadrant === "PROTECTED_MARGIN"
                                ? "bg-red-950 text-red-300 border-red-800"
                                : "bg-blue-950 text-blue-300 border-blue-800"
                            }`}
                          >
                            {item.quadrant}
                          </span>
                        </td>

                        <td className="p-3 text-[11px] text-slate-400 max-w-xs">
                          {item.recommended_growth_action}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ══════════════════════════════════════════════════════════════════════
          TAB 4: CAMPAIGN PROFIT & POLICY SIMULATOR
      ══════════════════════════════════════════════════════════════════════ */}
      {activeTab === "simulator" && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Left: Interactive Campaign Parameter Controls */}
            <div className="lg:col-span-4 bg-slate-900 border border-slate-800 p-5 space-y-4">
              <div className="mono text-xs font-bold uppercase tracking-wider text-slate-200">
                Campaign Parameters
              </div>

              {/* Target Cohort */}
              <div className="space-y-1.5">
                <label className="mono text-[10px] text-slate-400 uppercase">Target Audience Cohort</label>
                <select
                  value={simForm.target_cohort}
                  onChange={(e) => handleSimChange("target_cohort", e.target.value)}
                  className="w-full mono text-xs bg-slate-950 text-slate-200 border border-slate-700 px-3 py-2"
                >
                  <option value="ALL">All Eligible Customers</option>
                  <option value="PRICE_SENSITIVE">Price-Sensitive Cohort</option>
                  <option value="LOYALISTS">Loyalists (Basket Builders)</option>
                  <option value="AT_RISK_HIGH_VALUE">At-Risk High-Value</option>
                  <option value="CHAMPIONS">Champions (VIP Perks)</option>
                  <option value="DORMANT">Dormant Re-Engagement</option>
                </select>
              </div>

              {/* Incentive Type */}
              <div className="space-y-1.5">
                <label className="mono text-[10px] text-slate-400 uppercase">Incentive Mechanism</label>
                <select
                  value={simForm.incentive_type}
                  onChange={(e) => handleSimChange("incentive_type", e.target.value)}
                  className="w-full mono text-xs bg-slate-950 text-slate-200 border border-slate-700 px-3 py-2"
                >
                  <option value="DISCOUNT_PERCENT">Promotional Discount %</option>
                  <option value="FREE_SHIPPING">Free Priority Express Shipping</option>
                  <option value="BUNDLE_CROSS_SELL">Accessory Bundle Savings (15%)</option>
                  <option value="LOYALTY_PERK">VIP Warranty & Concierge</option>
                </select>
              </div>

              {/* Incentive Value Slider */}
              {simForm.incentive_type === "DISCOUNT_PERCENT" && (
                <div className="space-y-1.5">
                  <div className="flex justify-between mono text-[10px] text-slate-400">
                    <span>Discount Percentage</span>
                    <span className="text-emerald-400 font-bold">{simForm.incentive_value}%</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="20"
                    step="1"
                    value={simForm.incentive_value}
                    onChange={(e) => handleSimChange("incentive_value", parseFloat(e.target.value))}
                    className="w-full accent-emerald-500"
                  />
                  <div className="mono text-[9px] text-slate-500">
                    Policy Bound: Maximum allowed is 20%. Auto-approved up to 10%.
                  </div>
                </div>
              )}

              {/* Audience Scale */}
              <div className="space-y-1.5">
                <div className="flex justify-between mono text-[10px] text-slate-400">
                  <span>Audience Reach</span>
                  <span className="text-blue-400 font-bold">{simForm.projected_audience_scale} customers</span>
                </div>
                <input
                  type="range"
                  min="20"
                  max="300"
                  step="10"
                  value={simForm.projected_audience_scale}
                  onChange={(e) => handleSimChange("projected_audience_scale", parseInt(e.target.value))}
                  className="w-full accent-blue-500"
                />
              </div>

              {/* Campaign Budget */}
              <div className="space-y-1.5">
                <label className="mono text-[10px] text-slate-400 uppercase">Allocated Campaign Budget (INR)</label>
                <input
                  type="number"
                  value={simForm.campaign_budget_inr}
                  onChange={(e) => handleSimChange("campaign_budget_inr", parseFloat(e.target.value) || 0)}
                  className="w-full mono text-xs bg-slate-950 text-slate-200 border border-slate-700 px-3 py-2"
                />
              </div>
            </div>

            {/* Right: Simulation Financial Projection */}
            <div className="lg:col-span-8 space-y-4">
              {simResult && (
                <div className="bg-slate-900 border border-slate-800 p-5 space-y-5">
                  {/* Verdict Banner */}
                  <div className="flex items-center justify-between pb-4 border-b border-slate-800">
                    <div>
                      <div className="mono text-[10px] text-slate-500 uppercase tracking-widest">
                        Model Output & Verdict
                      </div>
                      <div className="text-base font-bold text-slate-100 mt-0.5">
                        {simResult.strategic_summary}
                      </div>
                    </div>

                    <span
                      className={`mono text-xs px-3 py-1 font-black uppercase tracking-wider border ${
                        simResult.verdict === "HIGH_ROI_GREENLIGHT"
                          ? "bg-emerald-950 text-emerald-300 border-emerald-600"
                          : simResult.verdict === "MARGIN_CAUTION"
                          ? "bg-amber-950 text-amber-300 border-amber-600"
                          : "bg-red-950 text-red-300 border-red-600"
                      }`}
                    >
                      {simResult.verdict.replace("_", " ")}
                    </span>
                  </div>

                  {/* Projected Financial Metrics */}
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    <div className="p-3 bg-slate-950 border border-slate-800">
                      <div className="mono text-[9px] text-slate-500 uppercase">Projected Orders</div>
                      <div className="mono text-xl font-black text-slate-100 mt-1">
                        {simResult.projected_orders}
                      </div>
                      <div className="mono text-[9px] text-emerald-400 mt-0.5">
                        +{simResult.conversion_uplift_percent}% Conv Uplift
                      </div>
                    </div>

                    <div className="p-3 bg-slate-950 border border-slate-800">
                      <div className="mono text-[9px] text-slate-500 uppercase">Gross Revenue</div>
                      <div className="mono text-xl font-black text-blue-400 mt-1">
                        {fmt(simResult.projected_gross_revenue_inr)}
                      </div>
                      <div className="mono text-[9px] text-slate-400 mt-0.5">
                        {pct(simResult.projected_conversion_rate_percent)} Conversion Rate
                      </div>
                    </div>

                    <div className="p-3 bg-slate-950 border border-slate-800">
                      <div className="mono text-[9px] text-slate-500 uppercase">Incentive Cost</div>
                      <div className="mono text-xl font-black text-amber-400 mt-1">
                        {fmt(simResult.projected_incentive_cost_inr)}
                      </div>
                      <div className="mono text-[9px] text-slate-400 mt-0.5">
                        {simResult.budget_utilized_percent}% Budget Used
                      </div>
                    </div>

                    <div className="p-3 bg-slate-950 border border-slate-800">
                      <div className="mono text-[9px] text-slate-500 uppercase">Net Incremental Profit</div>
                      <div className="mono text-xl font-black text-emerald-400 mt-1">
                        {fmt(simResult.incremental_profit_inr)}
                      </div>
                      <div className="mono text-[9px] text-emerald-300 mt-0.5">
                        ROI: +{simResult.campaign_roi_percent}%
                      </div>
                    </div>
                  </div>

                  {/* Breakeven Analysis */}
                  <div className="p-4 bg-slate-950 border border-slate-800 flex items-center justify-between">
                    <div>
                      <div className="mono text-xs font-bold text-slate-200 uppercase tracking-wider">
                        Breakeven Requirement
                      </div>
                      <p className="text-xs text-slate-400 mt-0.5">
                        Minimum converted orders required to cover promotional incentive costs:
                      </p>
                    </div>
                    <div className="mono text-lg font-black text-blue-400">
                      {simResult.breakeven_orders_required} Orders
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ══════════════════════════════════════════════════════════════════════
          TAB 5: AUTONOMOUS GROWTH TRIGGERS
      ══════════════════════════════════════════════════════════════════════ */}
      {activeTab === "triggers" && (
        <div className="space-y-4">
          <div className="flex items-center justify-between pb-2 border-b border-slate-800">
            <div>
              <div className="mono text-xs font-bold uppercase tracking-wider text-slate-200">
                Proactive Commercial Growth Triggers ({triggersList.length})
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                Surfaces high-margin cross-sells, slow-mover liquidation bundles, and margin preservation intercepts.
              </p>
            </div>
            <button
              onClick={async () => {
                const res = await detectGrowthTriggers();
                setTriggersList(res.data.triggers || []);
              }}
              className="px-3 py-1.5 mono text-[10px] uppercase bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-bold"
            >
              Scan Triggers
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {triggersList.map((trig, tIdx) => (
              <div key={tIdx} className="p-4 bg-slate-900 border border-slate-800 space-y-3">
                <div className="flex items-center justify-between">
                  <span
                    className={`mono text-[9px] px-2 py-0.5 uppercase tracking-wider font-semibold border ${
                      trig.trigger_type === "POST_PURCHASE_CROSS_SELL"
                        ? "bg-blue-950 text-blue-300 border-blue-800"
                        : trig.trigger_type === "MARGIN_PRESERVATION"
                        ? "bg-slate-800 text-slate-300 border-slate-700"
                        : trig.trigger_type === "INVENTORY_LIQUIDATION"
                        ? "bg-amber-950 text-amber-300 border-amber-800"
                        : "bg-purple-950 text-purple-300 border-purple-800"
                    }`}
                  >
                    {trig.trigger_type.replace("_", " ")}
                  </span>

                  <span className="mono text-xs font-bold text-slate-300">
                    Est. Margin: <strong className="text-emerald-400">{fmt(trig.projected_margin_inr)}</strong>
                  </span>
                </div>

                <div>
                  <h3 className="text-sm font-semibold text-slate-100">{trig.title}</h3>
                  <p className="text-xs text-slate-400 mt-1">{trig.description}</p>
                </div>

                <div className="flex items-center justify-between pt-2 border-t border-slate-800/80 mono text-[10px]">
                  <span className="text-slate-500">Customer: {trig.customer_name}</span>
                  <span className="text-blue-400 font-semibold">{trig.recommended_action}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
