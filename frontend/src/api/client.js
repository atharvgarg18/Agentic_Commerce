// Conversation API client functions — used by AI Shop and Storefront

import axios from "axios";

// In production, VITE_API_URL is "" (empty) so all /api/ calls go to the
// same origin and nginx reverse-proxies them to the backend container.
// In local dev it falls back to localhost:8000.
const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

// ── Existing recovery-agent API (unchanged) ───────────────────────────────────
export const getOpportunities    = ()     => axios.get(`${BASE}/api/opportunities/`);
export const detectOpportunities = ()     => axios.post(`${BASE}/api/opportunities/detect`);
export const runAgent            = (id)   => axios.post(`${BASE}/api/agent/run/${id}`);
export const getDecisions        = ()     => axios.get(`${BASE}/api/agent/decisions`);
export const getPendingApprovals = ()     => axios.get(`${BASE}/api/approvals/pending`);
export const approveAction       = (id)   => axios.post(`${BASE}/api/approvals/${id}/approve`);
export const rejectAction        = (id)   => axios.post(`${BASE}/api/approvals/${id}/reject`);
export const getAuditLog         = (oppId, limit = 100) =>
  axios.get(`${BASE}/api/audit/`, { params: { opportunity_id: oppId || undefined, limit } });
export const getAnalytics        = ()     => axios.get(`${BASE}/api/analytics/`);
export const getPolicyRules      = ()     => axios.get(`${BASE}/api/analytics/policy`);
export const getPolicy           = getPolicyRules;  // alias for backward compat
export const resetDemo           = ()     => axios.post(`${BASE}/api/admin/reset`);
export const verifyPayment       = (execId) => axios.post(`${BASE}/api/webhooks/verify/${execId}`);
export const simulateFailure     = (execId) => axios.post(`${BASE}/api/webhooks/simulate-failure/${execId}`);

// ── Phase 1 — Catalog API ─────────────────────────────────────────────────────
export const getCatalogProducts   = (params = {}) => axios.get(`${BASE}/api/catalog/products`, { params });
export const getCatalogProduct    = (id)           => axios.get(`${BASE}/api/catalog/products/${id}`);
export const getCatalogCategories = ()             => axios.get(`${BASE}/api/catalog/categories`);
export const getCrossSells        = (id)           => axios.get(`${BASE}/api/catalog/cross-sells/${id}`);
export const searchCatalog        = (body)         => axios.post(`${BASE}/api/catalog/search`, body);

// ── Phase 2 — New catalog API ─────────────────────────────────────────────────
export const getProductAlternatives = (id)  => axios.get(`${BASE}/api/catalog/products/${id}/alternatives`);
export const getProductBundle       = (id)  => axios.get(`${BASE}/api/catalog/products/${id}/bundle`);
export const checkInventory         = (ids) => axios.post(`${BASE}/api/catalog/check-inventory`, { product_ids: ids });
export const getAgentCatalog        = ()    => axios.get(`${BASE}/api/catalog/agent`);

// ── Phase 1 — Conversation API ────────────────────────────────────────────────
export const startConversation   = (info = {}) => axios.post(`${BASE}/api/conversation/start`, info);
export const sendMessage         = (key, content) =>
  // 90s timeout — the backend uses 45s per Groq call with Gemini fallback
  axios.post(`${BASE}/api/conversation/${key}/message`, { content }, { timeout: 90000 });
export const getConversationCart = (key)   => axios.get(`${BASE}/api/conversation/${key}/cart`);
export const getCheckoutOrder    = (key)   => axios.post(`${BASE}/api/conversation/${key}/checkout`, {});
export const verifyConvPayment   = (key, body) =>
  axios.post(`${BASE}/api/conversation/${key}/verify-payment`, body);
export const getConversationHistory = (key) => axios.get(`${BASE}/api/conversation/${key}/history`);
export const getConversationStatus  = (key) => axios.get(`${BASE}/api/conversation/${key}/status`);

// ── Phase 2 — Direct cart (storefront) ───────────────────────────────────────
export const addToCartDirect = (key, product_id, quantity = 1) =>
  axios.post(`${BASE}/api/conversation/${key}/cart/add`, { product_id, quantity });
export const removeFromCartDirect = (key, product_id) =>
  axios.delete(`${BASE}/api/conversation/${key}/cart/${product_id}`);

// ── Order Confirmation ────────────────────────────────────────────────────────
export const getOrderDetails = (orderId) =>
  axios.get(`${BASE}/api/conversation/orders/${orderId}`);

// ── Phase 3 — AI Buyer / A2A Commerce ─────────────────────────────────────────
export const startA2ASession = (body = {}) =>
  axios.post(`${BASE}/api/a2a/session`, body);
export const proposeA2ADeal = (body) =>
  axios.post(`${BASE}/api/a2a/propose`, body);
export const executeA2ADeal = (body) =>
  axios.post(`${BASE}/api/a2a/execute`, body);
export const simulateA2A = (body) =>
  axios.post(`${BASE}/api/a2a/simulate`, body);
export const sendA2AChatMessage = (body) =>
  axios.post(`${BASE}/api/a2a/chat`, body);

// ── Phase 4 — Growth Intelligence ──────────────────────────────────────────
export const getNBA               = ()     => axios.get(`${BASE}/api/growth/nba`);
export const evaluateNBA          = (body) => axios.post(`${BASE}/api/growth/nba/evaluate`, body);
export const executeNBA           = (body) => axios.post(`${BASE}/api/growth/nba/execute`, body);
export const getCohorts           = ()     => axios.get(`${BASE}/api/growth/cohorts`);
export const getInventoryYield    = ()     => axios.get(`${BASE}/api/growth/inventory-yield`);
export const getGrowthTriggers    = ()     => axios.get(`${BASE}/api/growth/triggers`);
export const detectGrowthTriggers = ()     => axios.post(`${BASE}/api/growth/triggers/detect`);
export const simulateCampaign     = (body) => axios.post(`${BASE}/api/growth/simulate-campaign`, body);

// ── Phase 5 — Measurement & Experimentation ────────────────────────────────
export const getExperiments            = ()         => axios.get(`${BASE}/api/experiments/`);
export const getExperiment             = (id)       => axios.get(`${BASE}/api/experiments/${id}`);
export const getExperimentMetrics      = ()         => axios.get(`${BASE}/api/experiments/metrics/summary`);
export const createExperiment          = (body)     => axios.post(`${BASE}/api/experiments/`, body);
export const assignExperiment          = (id, body) => axios.post(`${BASE}/api/experiments/${id}/assign`, body);
export const trackExperiment           = (id, body) => axios.post(`${BASE}/api/experiments/${id}/track`, body);
export const updateExperimentAction    = (id, body) => axios.post(`${BASE}/api/experiments/${id}/action`, body);
export const simulateExperimentTraffic = (id, body) => axios.post(`${BASE}/api/experiments/${id}/simulate`, body);
export const calculateSampleSize       = (body)     => axios.post(`${BASE}/api/experiments/calculator/sample-size`, body);

// ── Phase 6 — Autonomy & Closed-Loop Operations ─────────────────────────────
export const getAutonomyStatus        = ()         => axios.get(`${BASE}/api/autonomy/status`);
export const configureAutonomy        = (body)     => axios.post(`${BASE}/api/autonomy/configure`, body);
export const toggleKillSwitch         = (body)     => axios.post(`${BASE}/api/autonomy/kill-switch`, body);
export const triggerAutonomyCycle     = ()         => axios.post(`${BASE}/api/autonomy/cycle`);
export const getAutonomousExecutions  = (limit = 50) => axios.get(`${BASE}/api/autonomy/executions?limit=${limit}`);
export const getSentinelReport        = ()         => axios.get(`${BASE}/api/autonomy/sentinel`);
export const reconcileSentinel        = ()         => axios.post(`${BASE}/api/autonomy/sentinel/reconcile`);
