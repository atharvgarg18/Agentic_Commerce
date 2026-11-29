import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.db.models import Base, MerchantPolicy, Customer, Opportunity, AgentDecision
from backend.agent.schemas import AgentProposal
from backend.policy.engine import evaluate_policy

@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    
    policy = MerchantPolicy(
        max_discount_percent=20.0,
        auto_approval_limit=10.0,
        campaign_budget=100000.0,
        max_actions_per_customer=2,
        approval_required_above=10.0
    )
    session.add(policy)
    
    customer1 = Customer(name="Test1", opted_out=False)
    customer2 = Customer(name="Test2", opted_out=True)
    session.add_all([customer1, customer2])
    
    opp1 = Opportunity(type="ABANDONED_CART", customer_id=1)
    opp2 = Opportunity(type="ABANDONED_CART", customer_id=2)
    session.add_all([opp1, opp2])
    
    session.commit()
    yield session
    session.close()

def test_auto_approve(db_session):
    opp = db_session.query(Opportunity).filter(Opportunity.customer_id == 1).first()
    proposal = AgentProposal(status="SUCCESS", action="ABANDONED_CART_RECOVERY", discount_percent=10.0)
    res = evaluate_policy(db_session, proposal, opp)
    assert res.final_status == "AUTO_APPROVED"

def test_pending_approval(db_session):
    opp = db_session.query(Opportunity).filter(Opportunity.customer_id == 1).first()
    proposal = AgentProposal(status="SUCCESS", action="ABANDONED_CART_RECOVERY", discount_percent=20.0)
    res = evaluate_policy(db_session, proposal, opp)
    assert res.final_status == "PENDING_APPROVAL"

def test_hard_block_discount(db_session):
    opp = db_session.query(Opportunity).filter(Opportunity.customer_id == 1).first()
    proposal = AgentProposal(status="SUCCESS", action="ABANDONED_CART_RECOVERY", discount_percent=40.0)
    res = evaluate_policy(db_session, proposal, opp)
    assert res.final_status == "HARD_BLOCKED"
    assert res.blocking_rule == "MAX_DISCOUNT"

def test_hard_block_optout(db_session):
    opp = db_session.query(Opportunity).filter(Opportunity.customer_id == 2).first()
    proposal = AgentProposal(status="SUCCESS", action="ABANDONED_CART_RECOVERY", discount_percent=10.0)
    res = evaluate_policy(db_session, proposal, opp)
    assert res.final_status == "HARD_BLOCKED"
    assert res.blocking_rule == "CUSTOMER_OPT_OUT"

def test_hard_block_idempotency(db_session):
    opp = db_session.query(Opportunity).filter(Opportunity.customer_id == 1).first()
    # Create a decision AND a matching executed ActionExecution (what the engine checks)
    decision = AgentDecision(opportunity_id=opp.id, proposed_action="NONE", policy_status="AUTO_APPROVED", reasoning_json="[]", tools_called_json="[]", confidence=0.9)
    db_session.add(decision)
    db_session.commit()
    from backend.db.models import ActionExecution
    execution = ActionExecution(decision_id=decision.id, status="executed", amount_paise=450000)
    db_session.add(execution)
    db_session.commit()

    proposal = AgentProposal(status="SUCCESS", action="ABANDONED_CART_RECOVERY", discount_percent=10.0)
    res = evaluate_policy(db_session, proposal, opp)
    assert res.final_status == "HARD_BLOCKED"
    assert res.blocking_rule == "IDEMPOTENCY"


def test_fail_closed_no_policy():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    opp = Opportunity(type="ABANDONED_CART", customer_id=1)
    session.add(opp)
    session.commit()
    
    proposal = AgentProposal(status="SUCCESS", action="ABANDONED_CART_RECOVERY", discount_percent=10.0)
    res = evaluate_policy(session, proposal, opp)
    assert res.final_status == "HARD_BLOCKED"
    assert res.blocking_rule == "POLICY_LOAD"
