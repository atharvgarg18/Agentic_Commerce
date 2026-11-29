# Autonomous Merchant Revenue Recovery & Growth Agent

An AI agent that autonomously detects merchant revenue opportunities, investigates them using tool-calling, proposes bounded actions, validates against a deterministic policy engine, and executes via Razorpay — with full audit trail and explainability dashboard.

## Architecture

```
Opportunity Detector ? AI Agent (Gemini) ? Policy Engine ? Execution (Razorpay) ? Audit ? Dashboard
```

## Quick Start

### Prerequisites
- Python 3.11+
- Node.js 18+

### 1. Install Backend
```powershell
cd d:\AI_Agentic_Commerce
pip install -r backend/requirements.txt
pip install setuptools
```

### 2. Seed Database
```powershell
python -m backend.db.init_db
```

### 3. Start Backend
```powershell
uvicorn backend.main:app --port 8000
```
API docs: http://localhost:8000/docs

### 4. Install and Start Frontend
```powershell
cd frontend
npm install
npm run dev
```
Dashboard: http://localhost:5173

## Demo Scenarios (pre-seeded)

| # | Customer | Scenario | Expected Result |
|---|----------|----------|----------------|
| 1 | Priya Sharma | Cart: Rs.5000 abandoned 31h ago | AUTO_APPROVED -> Razorpay link created |
| 2 | Rahul Gupta | Cart: Rs.8000 abandoned 48h ago | PENDING_APPROVAL -> merchant approves |
| 3 | Ananya Patel | Cart: Rs.12000 abandoned 72h ago | HARD_BLOCKED (40% > 20% max) |
| 4 | Vikram Singh | opted_out=True | HARD_BLOCKED (opt-out rule) |
| 5 | Meera Reddy | Purchase history in Electronics | UPSELL opportunity |

## Demo Flow

1. Open http://localhost:5173
2. Click "Detect New Opportunities" -> 5 scenarios appear
3. Click "Run Agent" on each opportunity card
4. Watch the policy engine evaluate rules in real-time
5. For PENDING_APPROVAL -> go to Approvals tab -> click Approve
6. Check Audit Trail for complete event history
7. Check Analytics page for revenue metrics

## Merchant Policy (enforced by deterministic engine)

```json
{
  "max_discount_percent": 20,
  "auto_approval_limit": 10,
  "campaign_budget": 100000,
  "max_actions_per_customer": 2,
  "approval_required_above": 10
}
```
The agent can READ but NEVER MODIFY this policy.

## Key Principles

- Agent has autonomy over: investigation, tool selection, decision-making
- Agent has NO autonomy over: financial policy (enforced deterministically)
- Fail-closed: any failure -> NO ACTION -> ERROR LOG -> AUDIT TRAIL
- Every decision logged with reasoning, rules checked, and outcome

## Running Tests
```powershell
pytest backend/tests/ -v
```

## Project Structure

```
AI_Agentic_Commerce/
   backend/
      agent/          # Gemini function-calling loop + 7 tools
      api/            # FastAPI route handlers
      db/             # SQLAlchemy models + seed data
      execution/      # Razorpay client + mock executor
      policy/         # Deterministic policy engine (8 rules)
      tests/          # pytest test suite
   frontend/
      src/
         pages/       # Dashboard + Analytics
         components/  # PolicyRuleCard, DecisionCard, ApprovalPanel, AuditEntry
         api/         # Axios API client
   .env               # API keys (already populated)
   merchant.db        # SQLite database (created by init_db)
```
