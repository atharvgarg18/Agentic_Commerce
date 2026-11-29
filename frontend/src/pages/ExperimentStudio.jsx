import React, { useState, useEffect } from "react";
import {
  getExperiments,
  getExperiment,
  getExperimentMetrics,
  createExperiment,
  updateExperimentAction,
  simulateExperimentTraffic,
  calculateSampleSize,
} from "../api/client";

const fmt = (v) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(v || 0);

const pct = (v) => `${(v || 0).toFixed(1)}%`;

export default function ExperimentStudio() {
  const [activeTab, setActiveTab] = useState("live"); // live | causal | bandit | calculator
  const [loading, setLoading] = useState(true);

  // Experiments List & Selected Detail
  const [experiments, setExperiments] = useState([]);
  const [selectedExpId, setSelectedExpId] = useState(null);
  const [currentExp, setCurrentExp] = useState(null);
  const [summaryMetrics, setSummaryMetrics] = useState(null);

  // Simulation & Action Feedback
  const [simulating, setSimulating] = useState(false);
  const [actionFeedback, setActionFeedback] = useState(null);

  // Sample Size Calculator State
  const [calcInputs, setCalcInputs] = useState({
    baseline_cr_percent: 22.0,
    mde_relative_percent: 15.0,
    confidence_level_percent: 95.0,
    statistical_power_percent: 80.0,
    daily_traffic_volume: 120,
  });
  const [calcResult, setCalcResult] = useState(null);

  // Initial Load
  const fetchAll = async () => {
    setLoading(true);
    try {
      const [listRes, sumRes] = await Promise.all([
        getExperiments(),
        getExperimentMetrics(),
      ]);
      const exps = listRes.data.experiments || [];
      setExperiments(exps);
      setSummaryMetrics(sumRes.data);

      if (exps.length > 0) {
        const firstId = selectedExpId || exps[0].id;
        setSelectedExpId(firstId);
        const detailRes = await getExperiment(firstId);
        setCurrentExp(detailRes.data);
      }

      // Run sample size calculation
      const cRes = await calculateSampleSize(calcInputs);
      setCalcResult(cRes.data);
    } catch (err) {
      console.error("Failed to load experimentation data:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAll();
  }, []);

  // Handle Experiment Selection
  const handleSelectExp = async (id) => {
    setSelectedExpId(id);
    setActionFeedback(null);
    try {
      const res = await getExperiment(id);
      setCurrentExp(res.data);
    } catch (err) {
      console.error("Failed to load experiment detail:", err);
    }
  };

  // Handle Action (pause, resume, promote_winner)
  const handleAction = async (action, winnerVariantId = null) => {
    if (!currentExp) return;
    try {
      const res = await updateExperimentAction(currentExp.id, {
        action,
        winner_variant_id: winnerVariantId,
      });
      setActionFeedback({
        type: "success",
        text: `Experiment updated: Status is now ${res.data.experiment_status}!`,
      });
      // Refresh detail
      const updated = await getExperiment(currentExp.id);
      setCurrentExp(updated.data);
      // Refresh list
      const listRes = await getExperiments();
      setExperiments(listRes.data.experiments || []);
    } catch (err) {
      setActionFeedback({
        type: "error",
        text: err.response?.data?.detail || "Action failed.",
      });
    }
  };

  // Handle Traffic Simulation
  const handleSimulateTraffic = async (batchSize = 50) => {
    if (!currentExp) return;
    setSimulating(true);
    setActionFeedback(null);
    try {
      const res = await simulateExperimentTraffic(currentExp.id, { batch_size: batchSize });
      setActionFeedback({
        type: "success",
        text: `Simulated +${res.data.batch_size} sessions! Recorded ${res.data.simulated_conversions} conversions (${fmt(res.data.simulated_revenue_inr)}). Posteriors updated.`,
      });
      // Refresh
      const updated = await getExperiment(currentExp.id);
      setCurrentExp(updated.data);
      const sumRes = await getExperimentMetrics();
      setSummaryMetrics(sumRes.data);
    } catch (err) {
      console.error("Traffic simulation error:", err);
    } finally {
      setSimulating(false);
    }
  };

  // Handle Calculator Input Change
  const handleCalcChange = async (field, val) => {
    const updated = { ...calcInputs, [field]: val };
    setCalcInputs(updated);
    try {
      const res = await calculateSampleSize(updated);
      setCalcResult(res.data);
    } catch (err) {
      console.error("Calculator error:", err);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-80">
        <div className="text-center space-y-3">
          <div className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto" />
          <div className="mono text-xs text-slate-400 uppercase tracking-widest">
            Loading Experimentation Engine & Bayesian Telemetry...
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-[1400px] mx-auto space-y-6 pb-12">
      {/* ── Header & KPI Snapshot ─────────────────────────────────────────── */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold text-slate-100 tracking-tight">
              Measurement & Experimentation Studio
            </h1>
            <span
              className="mono text-[9px] px-2 py-0.5 uppercase tracking-widest font-semibold border"
              style={{
                background: "rgba(99, 102, 241, 0.12)",
                color: "#818cf8",
                borderColor: "rgba(99, 102, 241, 0.3)",
              }}
            >
              Phase 5 · Multi-Armed Bandit
            </span>
          </div>
          <p className="mono text-xs text-slate-400 mt-1">
            Bayesian Thompson Sampling · Two-Proportion Z-Test · Causal Holdout Lift · Margin Circuit Breakers
          </p>
        </div>

        {/* Top KPI Snapshot */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="bg-slate-900 border border-slate-800 px-3 py-2">
            <div className="mono text-[9px] text-slate-500 uppercase tracking-wider">Active Experiments</div>
            <div className="mono text-sm font-black text-indigo-400">
              {summaryMetrics?.active_experiments || 0} Running
            </div>
          </div>
          <div className="bg-slate-900 border border-slate-800 px-3 py-2">
            <div className="mono text-[9px] text-slate-500 uppercase tracking-wider">Cumulative Profit Lift</div>
            <div className="mono text-sm font-black text-emerald-400">
              +{fmt(summaryMetrics?.cumulative_incremental_profit_inr || 0)}
            </div>
          </div>
          <div className="bg-slate-900 border border-slate-800 px-3 py-2">
            <div className="mono text-[9px] text-slate-500 uppercase tracking-wider">Sessions Tested</div>
            <div className="mono text-sm font-black text-blue-400">
              {summaryMetrics?.total_impressions || 0}
            </div>
          </div>
          <div className="bg-slate-900 border border-slate-800 px-3 py-2">
            <div className="mono text-[9px] text-slate-500 uppercase tracking-wider">Blended CR</div>
            <div className="mono text-sm font-black text-amber-400">
              {pct(summaryMetrics?.blended_conversion_rate)}
            </div>
          </div>
        </div>
      </div>

      {/* ── Main Tab Navigation ───────────────────────────────────────────── */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-2">
        {[
          { id: "live", label: "Live Experiments & Variant Splits", count: experiments.length },
          { id: "causal", label: "Causal Lift & Holdout Analytics", badge: "Incremental" },
          { id: "bandit", label: "Multi-Armed Bandit & Bayesian Posteriors", badge: "Thompson" },
          { id: "calculator", label: "Experiment Designer & Power Calculator", badge: "MDE" },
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

      {/* Action / Simulation Feedback */}
      {actionFeedback && (
        <div
          className={`p-3 border mono text-xs flex items-center justify-between ${
            actionFeedback.type === "success"
              ? "bg-emerald-950/50 text-emerald-300 border-emerald-800"
              : "bg-red-950/50 text-red-300 border-red-800"
          }`}
        >
          <span>{actionFeedback.text}</span>
          <button onClick={() => setActionFeedback(null)} className="text-slate-400 hover:text-slate-200">
            ✕
          </button>
        </div>
      )}

      {/* ══════════════════════════════════════════════════════════════════════
          TAB 1: LIVE EXPERIMENTS & VARIANT SPLITS
      ══════════════════════════════════════════════════════════════════════ */}
      {activeTab === "live" && currentExp && (
        <div className="space-y-6">
          {/* Experiment Selector Strip */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {experiments.map((e) => {
              const isSelected = e.id === currentExp.id;
              const isRunning = e.status === "RUNNING";
              const isPromoted = e.status === "PROMOTED";

              return (
                <div
                  key={e.id}
                  onClick={() => handleSelectExp(e.id)}
                  className={`p-4 border cursor-pointer transition-all ${
                    isSelected
                      ? "bg-slate-900 border-indigo-500 shadow-md ring-1 ring-indigo-500"
                      : "bg-slate-900/40 border-slate-800 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="mono text-[10px] text-slate-400 uppercase">{e.key}</span>
                    <span
                      className={`mono text-[9px] px-1.5 py-0.5 uppercase font-bold border ${
                        isRunning
                          ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                          : isPromoted
                          ? "bg-purple-950 text-purple-300 border-purple-800"
                          : "bg-slate-800 text-slate-400 border-slate-700"
                      }`}
                    >
                      {e.status}
                    </span>
                  </div>
                  <h3 className="text-sm font-semibold text-slate-100 mt-1">{e.name}</h3>
                  <div className="flex items-center justify-between text-xs mono text-slate-400 mt-2 pt-2 border-t border-slate-800/80">
                    <span>{e.allocation_strategy.replace("_", " ")}</span>
                    <span className="text-emerald-400 font-bold">{fmt(e.total_profit_inr)} Profit</span>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Current Experiment Management Bar */}
          <div className="p-4 bg-slate-900 border border-slate-800 flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base font-bold text-slate-100">{currentExp.name}</h2>
                <span className="mono text-[10px] px-2 py-0.5 bg-slate-950 text-slate-300 border border-slate-800">
                  Target: {currentExp.target_metric.replace("_", " ")}
                </span>
                <span className="mono text-[10px] px-2 py-0.5 bg-slate-950 text-indigo-300 border border-indigo-900">
                  {currentExp.allocation_strategy}
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-1">{currentExp.description}</p>
            </div>

            {/* Actions: Simulate Traffic & State Controls */}
            <div className="flex items-center gap-2 shrink-0">
              <button
                disabled={simulating || currentExp.status !== "RUNNING"}
                onClick={() => handleSimulateTraffic(50)}
                className="px-3 py-1.5 mono text-[10px] uppercase tracking-wider font-bold bg-indigo-600 hover:bg-indigo-500 text-slate-950 border border-indigo-400 disabled:opacity-50"
              >
                {simulating ? "Simulating..." : "⚡ Simulate +50 Sessions"}
              </button>

              {currentExp.status === "RUNNING" ? (
                <button
                  onClick={() => handleAction("pause")}
                  className="px-3 py-1.5 mono text-[10px] uppercase tracking-wider bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
                >
                  Pause
                </button>
              ) : currentExp.status === "PAUSED" ? (
                <button
                  onClick={() => handleAction("resume")}
                  className="px-3 py-1.5 mono text-[10px] uppercase tracking-wider bg-emerald-700 hover:bg-emerald-600 text-slate-950 font-bold border border-emerald-500"
                >
                  Resume
                </button>
              ) : null}

              {currentExp.status !== "PROMOTED" && (
                <button
                  onClick={() => handleAction("promote_winner")}
                  className="px-3 py-1.5 mono text-[10px] uppercase tracking-wider bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-bold border border-emerald-400"
                >
                  🏆 Promote Winner
                </button>
              )}
            </div>
          </div>

          {/* Variants Side-by-Side Cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            {currentExp.variants?.map((v) => {
              const stats = v.statistical_test;
              const cb = v.circuit_breaker;
              const isCtrl = v.is_control;
              const isHoldout = v.is_holdout;
              const isWinner = stats?.verdict === "WINNER" || currentExp.winner_variant_id === v.id;

              return (
                <div
                  key={v.id}
                  className={`p-4 bg-slate-900 border space-y-3 relative ${
                    isWinner
                      ? "border-emerald-500 ring-1 ring-emerald-500"
                      : isHoldout
                      ? "border-slate-800 bg-slate-950/60 opacity-80"
                      : "border-slate-800"
                  }`}
                >
                  {/* Badge */}
                  <div className="flex items-center justify-between">
                    <span
                      className={`mono text-[9px] px-2 py-0.5 uppercase tracking-wide font-bold border ${
                        isCtrl
                          ? "bg-blue-950 text-blue-300 border-blue-800"
                          : isHoldout
                          ? "bg-slate-800 text-slate-400 border-slate-700"
                          : "bg-indigo-950 text-indigo-300 border-indigo-800"
                      }`}
                    >
                      {isCtrl ? "Control (Baseline)" : isHoldout ? "Holdout (10%)" : "Treatment Arm"}
                    </span>

                    {stats?.is_statistically_significant && (
                      <span className="mono text-[8px] px-1.5 py-0.5 bg-emerald-950 text-emerald-300 border border-emerald-700 font-black rounded">
                        SIGNIFICANT (p &lt; 0.05)
                      </span>
                    )}
                  </div>

                  <div>
                    <h4 className="text-sm font-semibold text-slate-100">{v.name}</h4>
                    <p className="text-[11px] text-slate-400 mt-0.5 line-clamp-2">{v.description}</p>
                  </div>

                  {/* Core Metrics */}
                  <div className="space-y-1.5 pt-2 border-t border-slate-800/80">
                    <div className="flex justify-between mono text-xs">
                      <span className="text-slate-400">Conversion Rate:</span>
                      <strong className="text-slate-100 text-sm font-black">
                        {pct(v.conversion_rate_percent)}
                      </strong>
                    </div>

                    <div className="flex justify-between mono text-xs">
                      <span className="text-slate-400">Conversions / Impr:</span>
                      <span className="text-slate-300">
                        {v.conversions} / {v.impressions}
                      </span>
                    </div>

                    <div className="flex justify-between mono text-xs">
                      <span className="text-slate-400">Total Profit:</span>
                      <strong className="text-emerald-400 font-bold">{fmt(v.total_profit_inr)}</strong>
                    </div>

                    <div className="flex justify-between mono text-xs">
                      <span className="text-slate-400">Profit / Session:</span>
                      <span className="text-slate-200 font-semibold">{fmt(v.profit_per_session_inr)}</span>
                    </div>
                  </div>

                  {/* Statistical Test Result vs Control */}
                  {stats && (
                    <div className="p-2.5 bg-slate-950 border border-slate-800 rounded space-y-1 mono text-[10px]">
                      <div className="flex justify-between">
                        <span className="text-slate-400">Relative Lift:</span>
                        <strong
                          className={
                            stats.relative_lift_percent > 0 ? "text-emerald-400" : "text-red-400"
                          }
                        >
                          {stats.relative_lift_percent > 0 ? "+" : ""}
                          {stats.relative_lift_percent}%
                        </strong>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-400">Z-Score | p-value:</span>
                        <span className="text-slate-300">
                          {stats.z_score} | {stats.p_value}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-400">95% CI:</span>
                        <span className="text-slate-400">
                          [{stats.ci_lower_percent}%, {stats.ci_upper_percent}%]
                        </span>
                      </div>
                    </div>
                  )}

                  {/* Bayesian Probability Best Gauge */}
                  <div className="pt-2 border-t border-slate-800/80 space-y-1">
                    <div className="flex justify-between mono text-[10px]">
                      <span className="text-slate-400">Bayesian P(Optimal):</span>
                      <strong className="text-indigo-400 font-bold">
                        {pct(v.bayesian_probability_best)}
                      </strong>
                    </div>
                    <div className="w-full h-1.5 bg-slate-800 rounded overflow-hidden">
                      <div
                        className="h-full bg-indigo-500 transition-all duration-500"
                        style={{ width: `${v.bayesian_probability_best || 5}%` }}
                      />
                    </div>
                  </div>

                  {/* Circuit Breaker Badge */}
                  {cb && cb.tripped && (
                    <div className="p-2 bg-red-950/70 border border-red-800 mono text-[9px] text-red-300">
                      🚨 {cb.message}
                    </div>
                  )}

                  {/* Action Button */}
                  {!isCtrl && !isHoldout && (
                    <button
                      onClick={() => handleAction("promote_winner", v.id)}
                      className="w-full py-1.5 mono text-[10px] uppercase font-bold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition-colors mt-2"
                    >
                      Make Active Policy
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* ══════════════════════════════════════════════════════════════════════
          TAB 2: CAUSAL LIFT & HOLDOUT ANALYTICS
      ══════════════════════════════════════════════════════════════════════ */}
      {activeTab === "causal" && currentExp && (
        <div className="space-y-6">
          {currentExp.causal_holdout_lift ? (
            <div className="bg-slate-900 border border-slate-800 p-5 space-y-5">
              <div className="flex items-center justify-between pb-3 border-b border-slate-800">
                <div>
                  <h3 className="text-base font-bold text-slate-100">
                    Causal Incrementality vs. Untreated Holdout Group
                  </h3>
                  <p className="text-xs text-slate-400 mt-0.5">
                    Evaluates the true counterfactual: What would customers have bought unassisted without any agent incentives?
                  </p>
                </div>

                <span
                  className={`mono text-xs px-2.5 py-1 uppercase font-black border ${
                    currentExp.causal_holdout_lift.is_margin_cannibalizing
                      ? "bg-red-950 text-red-300 border-red-600"
                      : "bg-emerald-950 text-emerald-300 border-emerald-600"
                  }`}
                >
                  {currentExp.causal_holdout_lift.causal_verdict.replace("_", " ")}
                </span>
              </div>

              {/* Causal Lift Metrics */}
              <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
                <div className="p-4 bg-slate-950 border border-slate-800">
                  <div className="mono text-[9px] text-slate-500 uppercase">Incremental Conversion Rate</div>
                  <div className="mono text-2xl font-black text-emerald-400 mt-1">
                    +{pct(currentExp.causal_holdout_lift.incremental_cr_percent)}
                  </div>
                  <div className="mono text-[9px] text-slate-400 mt-1">
                    Treatment: {pct(currentExp.causal_holdout_lift.treatment_cr_percent)} vs Holdout:{" "}
                    {pct(currentExp.causal_holdout_lift.holdout_cr_percent)}
                  </div>
                </div>

                <div className="p-4 bg-slate-950 border border-slate-800">
                  <div className="mono text-[9px] text-slate-500 uppercase">Incremental Rev / Session</div>
                  <div className="mono text-2xl font-black text-blue-400 mt-1">
                    +{fmt(currentExp.causal_holdout_lift.incremental_revenue_per_session_inr)}
                  </div>
                  <div className="mono text-[9px] text-slate-400 mt-1">
                    RPS Lift above unassisted baseline
                  </div>
                </div>

                <div className="p-4 bg-slate-950 border border-slate-800">
                  <div className="mono text-[9px] text-slate-500 uppercase">Incremental Profit / Session</div>
                  <div className="mono text-2xl font-black text-emerald-400 mt-1">
                    +{fmt(currentExp.causal_holdout_lift.incremental_profit_per_session_inr)}
                  </div>
                  <div className="mono text-[9px] text-slate-400 mt-1">
                    Net margin lift after subtracting incentives
                  </div>
                </div>

                <div className="p-4 bg-slate-950 border border-slate-800">
                  <div className="mono text-[9px] text-slate-500 uppercase">Total Incremental Profit Earned</div>
                  <div className="mono text-2xl font-black text-purple-400 mt-1">
                    +{fmt(currentExp.causal_holdout_lift.total_incremental_profit_inr)}
                  </div>
                  <div className="mono text-[9px] text-slate-400 mt-1">
                    Verified net economic contribution
                  </div>
                </div>
              </div>

              {/* Cannibalization Warning (if any) */}
              {currentExp.causal_holdout_lift.is_margin_cannibalizing && (
                <div className="p-4 bg-red-950/50 border border-red-800 rounded space-y-1">
                  <div className="mono text-xs font-bold text-red-300 uppercase">
                    ⚠️ Margin Cannibalization Alert:
                  </div>
                  <p className="text-xs text-red-200">
                    While conversion rate increased, gross profit per session dropped below the unassisted holdout. The promotional discounts given cost more than the incremental volume generated. Recommend tightening discount ceilings or shifting to loyalty perks.
                  </p>
                </div>
              )}
            </div>
          ) : (
            <div className="p-8 bg-slate-900 border border-slate-800 text-center space-y-2">
              <div className="mono text-sm font-semibold text-slate-300">
                No Untreated Holdout Group Defined for This Experiment
              </div>
              <p className="text-xs text-slate-500">
                To measure causal incrementality, configure a Holdout Group (10%) when creating an experiment.
              </p>
            </div>
          )}
        </div>
      )}

      {/* ══════════════════════════════════════════════════════════════════════
          TAB 3: MULTI-ARMED BANDIT & BAYESIAN POSTERIORS
      ══════════════════════════════════════════════════════════════════════ */}
      {activeTab === "bandit" && currentExp && (
        <div className="space-y-6">
          <div className="bg-slate-900 border border-slate-800 p-5 space-y-5">
            <div>
              <h3 className="text-base font-bold text-slate-100">
                Thompson Sampling & Adaptive Traffic Allocation
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">
                The Bayesian Beta-Bernoulli bandit continuously shifts traffic toward the arm maximizing expected profit, avoiding regret from inferior variants.
              </p>
            </div>

            {/* Arm Distribution Bars */}
            <div className="space-y-4">
              {currentExp.variants?.map((v) => (
                <div key={v.id} className="p-3.5 bg-slate-950 border border-slate-800 space-y-2">
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="font-semibold text-slate-200 text-sm">{v.name}</span>
                      <span className="mono text-[10px] text-slate-500 ml-2">
                        Beta(α={v.beta_alpha}, β={v.beta_beta})
                      </span>
                    </div>
                    <div className="mono text-xs text-slate-300">
                      Recommended Traffic:{" "}
                      <strong className="text-indigo-400 font-black">
                        {v.recommended_traffic_share}%
                      </strong>
                    </div>
                  </div>

                  {/* Progress Bar */}
                  <div className="w-full h-2.5 bg-slate-800 rounded overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-indigo-500 to-emerald-400 transition-all duration-700"
                      style={{ width: `${v.recommended_traffic_share || 5}%` }}
                    />
                  </div>

                  <div className="flex justify-between text-[10px] mono text-slate-400">
                    <span>Observed CR: {pct(v.conversion_rate_percent)}</span>
                    <span>Expected Profit / Session: {fmt(v.profit_per_session_inr)}</span>
                    <span>P(Arm is Optimal): {pct(v.bayesian_probability_best)}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ══════════════════════════════════════════════════════════════════════
          TAB 4: EXPERIMENT DESIGNER & POWER CALCULATOR
      ══════════════════════════════════════════════════════════════════════ */}
      {activeTab === "calculator" && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Left: Input Controls */}
            <div className="lg:col-span-5 bg-slate-900 border border-slate-800 p-5 space-y-4">
              <div className="mono text-xs font-bold uppercase tracking-wider text-slate-200">
                Statistical Sample Size & Power Calculator
              </div>

              {/* Baseline Conversion Rate */}
              <div className="space-y-1.5">
                <div className="flex justify-between mono text-[10px] text-slate-400">
                  <span>Baseline Conversion Rate (p0)</span>
                  <span className="text-indigo-400 font-bold">{calcInputs.baseline_cr_percent}%</span>
                </div>
                <input
                  type="range"
                  min="5"
                  max="50"
                  step="1"
                  value={calcInputs.baseline_cr_percent}
                  onChange={(e) => handleCalcChange("baseline_cr_percent", parseFloat(e.target.value))}
                  className="w-full accent-indigo-500"
                />
              </div>

              {/* Minimum Detectable Effect (MDE) */}
              <div className="space-y-1.5">
                <div className="flex justify-between mono text-[10px] text-slate-400">
                  <span>Minimum Detectable Relative Lift (MDE)</span>
                  <span className="text-emerald-400 font-bold">+{calcInputs.mde_relative_percent}%</span>
                </div>
                <input
                  type="range"
                  min="5"
                  max="40"
                  step="1"
                  value={calcInputs.mde_relative_percent}
                  onChange={(e) => handleCalcChange("mde_relative_percent", parseFloat(e.target.value))}
                  className="w-full accent-emerald-500"
                />
              </div>

              {/* Daily Traffic Volume */}
              <div className="space-y-1.5">
                <div className="flex justify-between mono text-[10px] text-slate-400">
                  <span>Daily Traffic Volume (Sessions / Day)</span>
                  <span className="text-blue-400 font-bold">{calcInputs.daily_traffic_volume} sessions</span>
                </div>
                <input
                  type="range"
                  min="30"
                  max="500"
                  step="10"
                  value={calcInputs.daily_traffic_volume}
                  onChange={(e) => handleCalcChange("daily_traffic_volume", parseInt(e.target.value))}
                  className="w-full accent-blue-500"
                />
              </div>

              <div className="mono text-[10px] text-slate-500 pt-2 border-t border-slate-800">
                Parameters: Confidence Level = 95% (α = 0.05) · Statistical Power = 80% (β = 0.20)
              </div>
            </div>

            {/* Right: Calculated Requirements */}
            <div className="lg:col-span-7 space-y-4">
              {calcResult && (
                <div className="bg-slate-900 border border-slate-800 p-5 space-y-5">
                  <div className="mono text-xs font-bold uppercase tracking-wider text-slate-200">
                    Required Sample Size & Timeline Projection
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <div className="p-4 bg-slate-950 border border-slate-800">
                      <div className="mono text-[9px] text-slate-500 uppercase">Per Arm Required</div>
                      <div className="mono text-2xl font-black text-indigo-400 mt-1">
                        {calcResult.required_sample_size_per_arm.toLocaleString()}
                      </div>
                      <div className="mono text-[9px] text-slate-400 mt-1">Sessions per variant</div>
                    </div>

                    <div className="p-4 bg-slate-950 border border-slate-800">
                      <div className="mono text-[9px] text-slate-500 uppercase">Total Sample Size</div>
                      <div className="mono text-2xl font-black text-blue-400 mt-1">
                        {calcResult.total_required_sample_size.toLocaleString()}
                      </div>
                      <div className="mono text-[9px] text-slate-400 mt-1">Across 2 arms (Control + Treatment)</div>
                    </div>

                    <div className="p-4 bg-slate-950 border border-slate-800">
                      <div className="mono text-[9px] text-slate-500 uppercase">Estimated Duration</div>
                      <div className="mono text-2xl font-black text-emerald-400 mt-1">
                        {calcResult.estimated_duration_days} Days
                      </div>
                      <div className="mono text-[9px] text-slate-400 mt-1">
                        At {calcResult.daily_traffic_volume} sessions / day
                      </div>
                    </div>
                  </div>

                  <div className="p-3.5 bg-slate-950 border border-slate-800 rounded text-xs text-slate-300 leading-relaxed">
                    To reliably detect an uplift of at least <strong>+{calcResult.mde_relative_percent}%</strong> (lifting conversion from {calcResult.baseline_cr_percent}% to {(calcResult.baseline_cr_percent * (1 + calcResult.mde_relative_percent / 100)).toFixed(1)}%) with 95% statistical confidence, run the test for approximately <strong>{calcResult.estimated_duration_days} days</strong>.
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
