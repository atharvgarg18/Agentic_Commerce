from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from backend.db.database import get_db
from backend.db.models import ActionExecution
from backend.execution.executor import execute_action
from backend.api.agent_api import serialize_execution

router = APIRouter(prefix="/api/executions", tags=["executions"])


@router.get("/")
def list_executions(db: Session = Depends(get_db)):
    execs = db.query(ActionExecution).order_by(ActionExecution.id.desc()).all()
    return [serialize_execution(e) for e in execs]


@router.get("/{id}")
def get_execution(id: int, db: Session = Depends(get_db)):
    ex = db.query(ActionExecution).filter(ActionExecution.id == id).first()
    return serialize_execution(ex) if ex else {"error": "Not found"}


@router.post("/execute/{decision_id}")
def execute_decision_manual(decision_id: int, db: Session = Depends(get_db)):
    res = execute_action(db, decision_id)
    return res.model_dump()
