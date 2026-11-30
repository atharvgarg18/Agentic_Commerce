<div align="center">

# Agentic Commerce Platform

**An autonomous AI commerce engine** — conversational shopping, revenue recovery, agent-to-agent trade, and growth intelligence, all in one stack.

[![Live Demo](https://img.shields.io/badge/Live%20Demo-137.23.41.57-brightgreen?style=for-the-badge)](http://137.23.41.57)
[![API Docs](https://img.shields.io/badge/API%20Docs-%2Fdocs-blue?style=for-the-badge)](http://137.23.41.57/docs)
[![Deploy](https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-orange?style=for-the-badge)](https://github.com/atharvgarg18/Agentic_Commerce/actions)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?style=flat-square&logo=fastapi)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18-61DAFB?style=flat-square&logo=react)](https://react.dev)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker)](https://docker.com)

</div>

---

## What This Is

A full-stack AI commerce platform built on **Google Gemini** with six integrated capability layers:

| Phase | Layer | What it does |
|---|---|---|
| **0** | Revenue Recovery | AI agent detects abandoned carts, proposes discounts, enforces policy, executes via Razorpay |
| **1** | Conversational Commerce | Natural-language shopping — search, cart, checkout, negotiation via chat |
| **2** | Commerce Intelligence Model | 3-tier intent classifier (Rules → TF-IDF/SVC → MiniLM ONNX → LLM) |
| **3** | Agent-to-Agent (A2A) | Autonomous AI buyers negotiate and purchase from AI sellers |
| **4** | Growth Intelligence | Next Best Action, campaign budget optimisation, churn prediction |
| **5** | Experimentation | A/B test discounts, messages, and timing strategies |
| **6** | Autonomy Studio | Fully autonomous merchant agent — sets its own goals and executes |

---

## Live Demo

**http://137.23.41.57**

| URL | What you see |
|---|---|
| `/` | Merchant dashboard + conversational storefront |
| `/docs` | Interactive FastAPI docs (all 60+ endpoints) |
| `/health` | `{"status":"ok","version":"2.0.0"}` |
| `/api/catalog/products` | 22-product catalog (earbuds, laptops, phones, wearables) |

---

## Architecture

```
+------------------------------------------------------------------+
|                    React Frontend (Vite)                          |
|  Dashboard  Shop  Store  A2A Studio  Growth  Experiments  Chat   |
+------------------------------+-----------------------------------+
                               | HTTP /api/*
+------------------------------v-----------------------------------+
|                   FastAPI Backend (Python 3.11)                   |
|                                                                   |
|  +---------------+  +----------------+  +------------------+     |
|  |  Gemini Agent |  |  CIM Pipeline  |  |  Policy Engine   |     |
|  |  (tool-calls) |  | Rules->ML->LLM |  |  (deterministic) |     |
|  +-------+-------+  +----------------+  +--------+---------+     |
|          |                                       |                |
|  +-------v---------------------------------------v-----------+   |
|  |             SQLite  (via SQLAlchemy ORM)                   |   |
|  +------------------------------------------------------------+   |
|                                                                   |
|   Razorpay   Groq LLM   Gemini API   Audit Log                   |
+-------------------------------------------------------------------+
                               |
                  +------------v-----------+
                  |   Oracle VPS           |
                  |   Caddy (port 80/443)  |
                  |   Docker Compose       |
                  +------------------------+
```

---

## Key Features

### Revenue Recovery Agent (Phase 0)
- Detects abandoned carts using time + value heuristics
- Gemini function-calling loop investigates each opportunity with 7 tools
- **Deterministic policy engine** (8 rules) — the agent can NEVER override financial policy
- Trust tiers: `AUTO_APPROVED` → `PENDING_APPROVAL` → `HARD_BLOCKED` → `NO_ACTION` → `DO_NOTHING`
- Full audit trail with reasoning, rules checked, and outcome for every decision
- Razorpay payment link generation on approval

### Conversational Commerce (Phase 1)
- Natural language product search, cart management, checkout, and negotiation
- Session-aware conversation with cart context across messages
- **3-tier Commerce Intelligence Model (CIM):**
  - Tier 1: Deterministic rule parser (~1ms) — obvious intents handled locally
  - Tier 2: TF-IDF + LinearSVC (<1ms) — novel phrasings
  - Tier 3: MiniLM ONNX + LogReg (10–15ms) — semantic understanding
  - Tier 4: Gemini LLM (fallback) — complex reasoning
- Negotiation with bounded discount policy enforcement

### Agent-to-Agent Commerce (Phase 3)
- AI Buyer agents browse and purchase autonomously from the merchant
- Full negotiation protocol between buyer agent and merchant agent
- Webhook callbacks on order state changes

### Growth Intelligence (Phase 4)
- Next Best Action recommender across the product catalog
- Campaign budget allocator with ROI prediction
- Customer segment analysis (REGULAR / VIP / AT_RISK)

### Experimentation (Phase 5)
- A/B test discount levels, message copy, and send timing
- Statistical significance tracking across variants

### Autonomy Studio (Phase 6)
- Fully autonomous merchant agent sets its own revenue goals
- Executes multi-step plans without human prompting

---

## Tech Stack

| Layer | Technology |
|---|---|
| **LLM** | Google Gemini 2.0 Flash (function-calling) |
| **Secondary LLM** | Groq (Llama) for fast inference |
| **Backend** | FastAPI · Python 3.11 · SQLAlchemy · SQLite |
| **Frontend** | React 18 · Vite · TailwindCSS |
| **ML** | scikit-learn (TF-IDF + SVC) · ONNX Runtime (MiniLM L6) |
| **Payments** | Razorpay |
| **Infra** | Docker · Docker Compose · Caddy · Oracle Cloud VPS (Ubuntu 24.04) |
| **CI/CD** | GitHub Actions (SSH deploy on every push to main) |

---

## Product Catalog (22 items, pre-seeded)

| Category | Products |
|---|---|
| Audio | SonicPods Pro, NovaBuds SE, BassWave Speaker, StreamCast Pro |
| Laptops | ProBook Lite, ProBook Max, ProBook Ultra, ThinkStation Pro |
| Accessories | SlimCarry Bag, PowerHub 7-in-1, ErgoFlow Mouse, KeyMaster Keyboard, FlexCable USB-C |
| Smartphones | Pixel XS, NovaMid Phone, Pixel XS Case, SpeedCharge GaN Charger |
| Wearables | FitPulse Smart Watch, FitPulse Lite |
| Displays | DeskRise Monitor 27" |
| Lighting | ArcLight LED Desk Lamp *(out of stock — demo)* |

---

## Demo Scenarios (pre-seeded)

| Customer | Cart | Expected Agent Decision |
|---|---|---|
| Priya Sharma | Rs.4,698 — SonicPods + Case, 31h abandoned | `AUTO_APPROVED` — 10% within limit |
| Rahul Gupta | Rs.6,298 — BassWave + Mouse, 48h abandoned | `PENDING_APPROVAL` — 15% needs sign-off |
| Ananya Patel | Rs.74,999 — ProBook Max, 115h abandoned | `HARD_BLOCKED` — 40% > 20% policy max |
| Vikram Singh | Opted out of marketing | `NO_ACTION` — opt-out is absolute |
| Meera Reddy | Rs.499 — FlexCable, low-value | `DO_NOTHING` — discount ROI is negative |

---

## Local Development

### Prerequisites
- Python 3.11+
- Node.js 20+
- API keys in `.env` (see `.env.example`)

### Backend
```bash
pip install -r backend/requirements.txt
uvicorn backend.main:app --port 8000 --reload
# API docs at http://localhost:8000/docs
```

### Seed database
```bash
python -c "from backend.db.seed import run_seed; run_seed()"
```

### Frontend
```bash
cd frontend
npm install
npm run dev
# App at http://localhost:5173
```

### Environment variables
```bash
cp .env.example .env
# Then fill in:
# GEMINI_API_KEY      — from Google AI Studio (aistudio.google.com)
# GROQ_API_KEY        — from console.groq.com
# RAZORPAY_KEY_ID     — from Razorpay dashboard
# RAZORPAY_KEY_SECRET
```

---

## Self-Hosting (Docker)

### Quick start
```bash
cp .env.example .env   # fill in your keys
docker compose up -d
# Backend  -> http://localhost:8001
# Frontend -> http://localhost:3001
```

### With Caddy (production reverse proxy)
Add to your `/etc/caddy/Caddyfile`:
```caddy
http://your-server-ip {
    handle /api/* {
        reverse_proxy 127.0.0.1:8001
    }
    handle /docs* {
        reverse_proxy 127.0.0.1:8001
    }
    handle /health {
        reverse_proxy 127.0.0.1:8001
    }
    handle {
        reverse_proxy 127.0.0.1:3001
    }
}
```
Then `sudo systemctl reload caddy`.

### Notes for low-RAM VPS (under 1 GB)
The `docker-compose.yml` is pre-tuned for a 954 MB Oracle VPS:
- `ML_INTELLIGENCE=false` in `.env` — disables ONNX model loading (saves ~400MB)
- `--workers 1` — single uvicorn worker
- `start_period: 90s` health check — allows slow cold-boot startup

---

## CI/CD

Every push to `main` automatically deploys to the Oracle VPS via GitHub Actions.

**Required repository secrets** (Settings → Secrets and variables → Actions):

| Secret | Value |
|---|---|
| `VPS_HOST` | Your VPS IP address |
| `VPS_USER` | SSH username (e.g. `ubuntu`) |
| `VPS_SSH_KEY` | Private SSH key (RSA or ED25519) |
| `VPS_PORT` | `22` |

**What the workflow does:**
1. SSH into VPS
2. `git pull` latest code
3. `docker compose build` (uses layer cache — typically under 2 min)
4. Start backend → poll `/health` every 5s until healthy
5. Start frontend
6. Run `run_seed()` (idempotent — skips if already seeded)
7. `docker image prune` to free disk

---

## Project Structure

```
AI_Agentic_Commerce/
+-- backend/
|   +-- agent/              # Gemini function-calling loop, tools, prompts
|   +-- api/                # FastAPI routers:
|   |                       #   opportunities, catalog, conversation, approvals,
|   |                       #   executions, audit, analytics, a2a, growth,
|   |                       #   experiments, autonomy, webhooks, admin
|   +-- db/
|   |   +-- models.py       # SQLAlchemy ORM models
|   |   +-- database.py     # Engine, session, create_tables()
|   |   +-- seed.py         # 22-product catalog + 5 demo scenarios
|   +-- execution/
|   |   +-- razorpay_client.py   # Payment link generation
|   +-- intelligence/       # CIM pipeline: parser, intent, entities, retrieval,
|   |                       #   ml_classifier, semantic_classifier, cim_pipeline
|   +-- policy/
|   |   +-- engine.py       # Deterministic policy enforcement
|   +-- config.py           # Settings from .env
|   +-- main.py             # FastAPI app + startup
+-- frontend/
|   +-- src/
|   |   +-- pages/          # Dashboard, Shop, Store, A2AStudio, GrowthStudio,
|   |   |                   #   ExperimentStudio, AutonomyStudio, Analytics
|   |   +-- components/     # OpportunityCard, DecisionCard, PolicyRuleCard,
|   |   |                   #   ApprovalPanel, AuditEntry, Navbar
|   |   +-- api/client.js   # Axios base client (reads VITE_API_URL)
|   +-- vite.config.js
+-- models/                 # ML artifacts (tier2_cim.pkl, minilm_l6_int8.onnx)
+-- data/                   # Static data assets
+-- Dockerfile.backend      # Multi-stage Python build with gosu entrypoint
+-- Dockerfile.frontend     # Node 20 build -> nginx:alpine serve
+-- entrypoint.sh           # Fixes /app/db ownership then drops to appuser
+-- docker-compose.yml      # Backend :8001, Frontend :3001
+-- nginx.frontend.conf     # SPA fallback config
+-- .env.example            # Template — copy to .env and fill in keys
+-- .github/workflows/
    +-- deploy.yml          # GitHub Actions CI/CD pipeline
```

---

## Sacred Files

> **Warning:** The following files must never be modified. They are the trust, compliance, and financial safety layer of the system.

| File | Why it is sacred |
|---|---|
| `backend/policy/engine.py` | Deterministic policy enforcement — the AI agent cannot override this |
| `backend/execution/razorpay_client.py` | Financial execution — wrong changes mean real money mistakes |
| `backend/api/recovery.py` | Recovery audit trail integrity |
| `backend/db/seed.py` | Product IDs 1–15 are hardcoded in cart/opportunity foreign keys |

---

## API Reference

Full interactive docs at **http://137.23.41.57/docs**

Key endpoints:

```
GET  /health                             {"status":"ok","version":"2.0.0"}
GET  /api/catalog/products               Paginated product list
GET  /api/catalog/products/{id}          Single product detail
POST /api/conversation/start             Start a shopping session
POST /api/conversation/{id}/message      Send a message to the commerce agent
GET  /api/opportunities                  List abandoned-cart opportunities
POST /api/opportunities/{id}/run         Run AI agent on an opportunity
POST /api/approvals/{id}/approve         Merchant approves a pending action
GET  /api/audit                          Full audit trail with reasoning
GET  /api/analytics/summary              Revenue recovery metrics
POST /api/a2a/negotiate                  AI buyer negotiation endpoint
GET  /api/growth/next-best-action        NBA recommendations
POST /api/experiments                    Create an A/B experiment
GET  /api/autonomy/status                Autonomous agent status
```

---

## License

MIT

---

<div align="center">
Built with Google Gemini &middot; Deployed on Oracle Cloud &middot; Open Source
</div>
