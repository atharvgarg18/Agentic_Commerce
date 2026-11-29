import React, { useState, useEffect, useCallback } from "react";
import {
  getOpportunities, detectOpportunities, runAgent, resetDemo,
  getDecisions, getPendingApprovals, approveAction, rejectAction, getAuditLog,
} from "../api/client";
import OpportunityCard from "../components/OpportunityCard";
import DecisionCard    from "../components/DecisionCard";
import ApprovalPanel   from "../components/ApprovalPanel";
import AuditEntry      from "../components/AuditEntry";

const TABS = [
  { id: "opportunities", label: "Opportunities" },
  { id: "decisions",     label: "Decisions"     },
  { id: "approvals",     label: "Approvals"     },
  { id: "audit",         label: "Audit Trail"   },
];

export default function Dashboard() {
  const [tab,        setTab]        = useState("opportunities");
  const [opps,       setOpps]       = useState([]);
  const [decisions,  setDecisions]  = useState([]);
  const [pending,    setPending]    = useState([]);
  const [audit,      setAudit]      = useState([]);
  const [loading,    setLoading]    = useState(false);
  const [resetting,  setResetting]  = useState(false);
  const [running,    setRunning]    = useState({});
  const [error,      setError]      = useState(null);
  const [modal,      setModal]      = useState(null);
  const [auditId,    setAuditId]    = useState("");
  const [auditInput, setAuditInput] = useState("");

  const fetchOpps      = useCallback(async () => { try { setOpps((await getOpportunities()).data); }       catch { setError("Failed to load opportunities"); } }, []);
  const fetchDecisions = useCallback(async () => { try { setDecisions((await getDecisions()).data); }      catch { setError("Failed to load decisions"); } }, []);
  const fetchPending   = useCallback(async () => { try { setPending((await getPendingApprovals()).data); } catch { setError("Failed to load approvals"); } }, []);
  const fetchAudit     = useCallback(async (id) => {
    const n = id ? Number(id) : null;
    if (id && isNaN(n)) return;
    try { setAudit((await getAuditLog(n || "", 100)).data); } catch { setError("Failed to load audit"); }
  }, []);

  useEffect(() => {
    if      (tab === "opportunities") fetchOpps();
    else if (tab === "decisions")     fetchDecisions();
    else if (tab === "approvals")     fetchPending();
    else if (tab === "audit")         fetchAudit(auditId);
  }, [tab, auditId, fetchOpps, fetchDecisions, fetchPending, fetchAudit]);

  // Auto-refresh decisions every 6s while on that tab — picks up payment state changes
  // from the auto-polling done inside DecisionCard without requiring a page reload.
  useEffect(() => {
    if (tab !== "decisions") return;
    const hasExecuted = decisions.some(
      d => d.execution && ["executed"].includes(d.execution.status)
    );
    if (!hasExecuted) return;
    const id = setInterval(fetchDecisions, 6000);
    return () => clearInterval(id);
  }, [tab, decisions, fetchDecisions]);


  const handleDetect = async () => {
    setError(null); setLoading(true);
    try { await detectOpportunities(); await fetchOpps(); }
    catch { setError("Detection failed — is the backend running at :8000?"); }
    setLoading(false);
  };

  const handleReset = async () => {
    if (!window.confirm("Reset all demo data? This will delete all decisions, executions, and audit entries and re-seed 5 fresh opportunities.")) return;
    setError(null); setResetting(true);
    try {
      await resetDemo();
      setOpps([]); setDecisions([]); setPending([]); setAudit([]);
      setModal(null);
      await fetchOpps();
      setTab("opportunities");
    } catch(e) {
      setError("Reset failed: " + (e?.response?.data?.detail || e?.message || ""));
    }
    setResetting(false);
  };

  const handleRun = async (id) => {
    setError(null); setRunning(p => ({ ...p, [id]: true }));
    try { const r = await runAgent(id); setModal(r.data); fetchOpps(); }
    catch(e) { setError("Agent run failed: " + (e?.response?.data?.detail || e?.message || "")); }
    setRunning(p => ({ ...p, [id]: false }));
  };

  const handleApprove = async (id) => {
    setError(null);
    try { await approveAction(id); await fetchPending(); await fetchOpps(); }
    catch(e) { setError("Approval failed: " + (e?.response?.data?.detail || e?.message || "")); }
  };

  const handleReject = async (id) => {
    setError(null);
    try { await rejectAction(id); await fetchPending(); await fetchOpps(); }
    catch(e) { setError("Rejection failed: " + (e?.response?.data?.detail || e?.message || "")); }
  };

  const handleViewAudit = (id) => {
    const s = String(id);
    setAuditId(s); setAuditInput(s); setTab("audit");
  };

  return (
    <div className="max-w-7xl mx-auto">

      {/* Error */}
      {error && (
        <div className="flex items-center justify-between mb-4 px-4 py-2.5 text-xs"
          style={{ background: "#1a0505", border: "1px solid #7f1d1d", color: "#f87171" }}>
          <span>{error}</span>
          <button onClick={() => setError(null)} className="ml-4 opacity-60 hover:opacity-100">&times;</button>
        </div>
      )}

      {/* Decision result modal */}
      {modal && (
        <div className="fixed inset-0 z-50 flex items-start justify-center p-6 overflow-y-auto"
          style={{ backgroundColor: "rgba(7,15,28,0.92)" }}>
          <div className="w-full max-w-2xl mt-8 mb-8">
            <div className="flex items-center justify-between mb-3">
              <span className="mono text-[10px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>Agent Result</span>
              <button onClick={() => setModal(null)}
                className="mono text-[10px] uppercase tracking-widest transition-colors"
                style={{ color: "var(--text-muted)" }}>Close ✕</button>
            </div>
            <DecisionCard decision={modal} onRefresh={() => { fetchDecisions(); fetchOpps(); }} />
          </div>
        </div>
      )}

      {/* Tab bar + Reset */}
      <div className="flex items-center justify-between mb-6" style={{ borderBottom: "1px solid var(--border)" }}>
        <div className="flex items-center">
          {TABS.map(({ id, label }) => (
            <button key={id}
              onClick={() => { setError(null); setTab(id); }}
              className="mono text-[10px] font-bold uppercase tracking-widest px-4 py-2.5 transition-colors"
              style={{
                color: tab === id ? "#60a5fa" : "var(--text-muted)",
                borderBottom: tab === id ? "2px solid #60a5fa" : "2px solid transparent",
                marginBottom: "-1px",
              }}>
              {label}
              {id === "approvals" && pending.length > 0 && (
                <span className="ml-1.5 inline-flex items-center justify-center w-3.5 h-3.5 text-[8px] font-black rounded-full"
                  style={{ background: "#fbbf24", color: "#1a1000" }}>
                  {pending.length}
                </span>
              )}
            </button>
          ))}
        </div>
        {/* Demo Reset — top-right */}
        <button
          onClick={handleReset}
          disabled={resetting}
          className="mono text-[10px] font-bold uppercase tracking-widest px-3 py-1.5 mb-1 transition-colors"
          style={{
            border: "1px solid var(--border)",
            color: resetting ? "var(--text-muted)" : "#f87171",
            borderColor: resetting ? "var(--border)" : "#7f1d1d",
            background: resetting ? "transparent" : "#1a050510",
          }}
          title="Delete all decisions/executions/audit and re-seed 5 fresh opportunities">
          {resetting ? "Resetting..." : "⟳ Reset Demo"}
        </button>
      </div>

      {/* ── Opportunities ──────────────────────────────────────── */}
      {tab === "opportunities" && (
        <div>
          <div className="flex items-center justify-between mb-5">
            <div>
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Active Opportunities</h2>
              <p className="mono text-[10px] mt-0.5 uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
                {opps.length} detected · 3 demo scenarios ready
              </p>
            </div>
            <button onClick={handleDetect} disabled={loading}
              className="mono flex items-center gap-2 px-4 py-2 text-[10px] font-bold uppercase tracking-wider text-white transition-colors"
              style={{ background: loading ? "var(--navy-700)" : "#1d4ed8", cursor: loading ? "not-allowed" : "pointer" }}>
              {loading && (
                <svg className="animate-spin h-3 w-3" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"/>
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/>
                </svg>
              )}
              Detect New Opportunities
            </button>
          </div>
          {opps.length === 0
            ? <div className="text-center py-16 mono text-[11px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
                No opportunities — click Detect or Reset Demo to start
              </div>
            : <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {opps.map(o => (
                  <OpportunityCard key={o.id} opportunity={o}
                    onRunAgent={handleRun} onViewAudit={handleViewAudit} agentRunning={running[o.id]} />
                ))}
              </div>
          }

          {/* Demo scenario legend */}
          {opps.length > 0 && (
            <div className="mt-6 p-4" style={{ background: "var(--navy-800)", border: "1px solid var(--border)" }}>
              <div className="mono text-[9px] font-bold uppercase tracking-widest mb-3" style={{ color: "var(--text-muted)" }}>
                Demo Scenarios — Expected Outcomes
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                {[
                  { label: "Priya Sharma", cart: "₹5,000", expected: "AUTO_APPROVED",    note: "8-10% → auto-executes",         c: "#4ade80", b: "#14532d" },
                  { label: "Rahul Gupta",  cart: "₹8,000", expected: "PENDING_APPROVAL", note: "15% → awaits merchant approval", c: "#fbbf24", b: "#78350f" },
                  { label: "Ananya Patel", cart: "₹12,000",expected: "HARD_BLOCKED",     note: "40% → exceeds 20% ceiling",     c: "#f87171", b: "#7f1d1d" },
                ].map(({ label, cart, expected, note, c, b }) => (
                  <div key={label} className="flex items-start gap-3 px-3 py-2.5" style={{ border: `1px solid ${b}` }}>
                    <div className="w-1.5 h-1.5 rounded-full mt-1.5 shrink-0" style={{ background: c }} />
                    <div>
                      <div className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>{label} · {cart}</div>
                      <div className="mono text-[10px] font-bold uppercase mt-0.5" style={{ color: c }}>{expected}</div>
                      <div className="mono text-[9px] mt-0.5" style={{ color: "var(--text-muted)" }}>{note}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── Decisions ──────────────────────────────────────────── */}
      {tab === "decisions" && (
        <div>
          <h2 className="text-sm font-semibold mb-5" style={{ color: "var(--text-primary)" }}>Agent Decisions</h2>
          {decisions.length === 0
            ? <div className="text-center py-16 mono text-[11px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
                No decisions — run the agent on an opportunity first
              </div>
            : <div className="space-y-3">
                {decisions.map(d => <DecisionCard key={d.id} decision={d} />)}
              </div>
          }
        </div>
      )}

      {/* ── Approvals ──────────────────────────────────────────── */}
      {tab === "approvals" && (
        <div>
          <div className="flex items-center justify-between mb-5">
            <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Pending Approvals</h2>
            {pending.length > 0 && (
              <span className="mono text-[10px] font-bold uppercase tracking-widest px-2 py-1"
                style={{ color: "#fbbf24", border: "1px solid #78350f", background: "#120d00" }}>
                {pending.length} awaiting review
              </span>
            )}
          </div>
          {pending.length === 0
            ? <div className="text-center py-16 mono text-[11px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
                No pending approvals — run agent on Rahul Gupta (₹8,000) to see this flow
              </div>
            : <div className="space-y-3">
                {pending.map(item => (
                  <ApprovalPanel key={item.decision?.id}
                    decision={item.decision} execution={item.execution}
                    onApprove={handleApprove} onReject={handleReject} />
                ))}
              </div>
          }
        </div>
      )}

      {/* ── Audit ──────────────────────────────────────────────── */}
      {tab === "audit" && (
        <div>
          <div className="flex items-center justify-between mb-5">
            <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Audit Trail</h2>
            <div className="flex items-center gap-2">
              <input type="text" placeholder="Filter by opp ID..." value={auditInput}
                onChange={e => setAuditInput(e.target.value)}
                onKeyDown={e => e.key === "Enter" && setAuditId(auditInput.trim())}
                onBlur={() => setAuditId(auditInput.trim())}
                className="mono text-xs px-3 py-1.5 w-40 outline-none"
                style={{ background: "var(--navy-900)", border: "1px solid var(--border)", color: "var(--text-primary)" }} />
              {auditId && (
                <button className="mono text-[10px] uppercase tracking-widest"
                  style={{ color: "var(--text-muted)" }}
                  onClick={() => { setAuditId(""); setAuditInput(""); }}>
                  Clear
                </button>
              )}
            </div>
          </div>
          {audit.length === 0
            ? <div className="text-center py-16 mono text-[11px] uppercase tracking-widest" style={{ color: "var(--text-muted)" }}>
                No audit events — run the agent to generate records
              </div>
            : <div>{audit.map((e, i) => <AuditEntry key={e.id || i} event={e} />)}</div>
          }
        </div>
      )}
    </div>
  );
}
