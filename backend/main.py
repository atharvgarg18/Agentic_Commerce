from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.config import settings
from backend.db.database import create_tables
from backend.api import opportunities, agent_api, approvals, executions, audit, analytics
from backend.api.admin import router as admin_router
from backend.api.webhooks import router as webhook_router
from backend.api.catalog import router as catalog_router
from backend.api.conversation import router as conversation_router
from backend.api.a2a import router as a2a_router
from backend.api.growth import router as growth_router

app = FastAPI(
    title="Autonomous Merchant Growth & Agentic Commerce Engine",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"]
)

# Phase 0 — Revenue Recovery (trust layer)
app.include_router(opportunities.router)
app.include_router(agent_api.router)
app.include_router(approvals.router)
app.include_router(executions.router)
app.include_router(audit.router)
app.include_router(analytics.router)
app.include_router(admin_router)
app.include_router(webhook_router)

# Phase 1 — Conversational Commerce
app.include_router(catalog_router)
app.include_router(conversation_router)

# Phase 3 — Agent-to-Agent (A2A) Autonomous Commerce
app.include_router(a2a_router)

# Phase 4 — Growth Intelligence
app.include_router(growth_router)

# Phase 5 — Measurement & Experimentation
from backend.api.experiments import router as experiments_router
app.include_router(experiments_router)

# Phase 6 — Autonomy
from backend.api.autonomy import router as autonomy_router
app.include_router(autonomy_router)


@app.on_event("startup")
def on_startup():
    create_tables()


@app.get("/health")
def health():
    return {"status": "ok", "version": "2.0.0"}
