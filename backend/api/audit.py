from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from backend.db.database import get_db
from backend.db.models import AuditLog

router = APIRouter(prefix="/api/audit", tags=["audit"])


def serialize_audit(log: AuditLog) -> dict:
    return {
        "id": log.id,
        "opportunity_id": log.opportunity_id,
        "event_type": log.event_type,
        "payload_json": log.payload_json,
        "timestamp": log.timestamp.isoformat() if log.timestamp else None,
    }


@router.get("/")
def list_audit(opportunity_id: int = None, limit: int = 50, db: Session = Depends(get_db)):
    q = db.query(AuditLog)
    if opportunity_id:
        q = q.filter(AuditLog.opportunity_id == opportunity_id)
    logs = q.order_by(AuditLog.timestamp.desc()).limit(limit).all()
    return [serialize_audit(l) for l in logs]


@router.get("/{opportunity_id}")
def get_audit_for_opp(opportunity_id: int, db: Session = Depends(get_db)):
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.opportunity_id == opportunity_id)
        .order_by(AuditLog.timestamp.asc())
        .all()
    )
    return [serialize_audit(l) for l in logs]
