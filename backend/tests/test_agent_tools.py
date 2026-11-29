import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.db.models import Base, Customer, Cart, MerchantPolicy, Product
from backend.agent.tools import get_customer, get_cart, get_merchant_policy, search_products, dispatch_tool
from datetime import datetime, timedelta

@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    
    c = Customer(name="Test", last_active_at=datetime.utcnow() - timedelta(days=2))
    session.add(c)
    
    cart = Cart(customer_id=1, status="abandoned", total_value=100.0, abandoned_at=datetime.utcnow() - timedelta(hours=5))
    session.add(cart)
    
    policy = MerchantPolicy(max_discount_percent=20.0, auto_approval_limit=10.0, campaign_budget=100000.0, max_actions_per_customer=2, approval_required_above=10.0)
    session.add(policy)
    
    p = Product(name="Test Product", category="Electronics", price=100.0, inventory_count=10)
    session.add(p)
    
    session.commit()
    yield session
    session.close()

def test_get_customer_found(db_session):
    res = get_customer(db_session, 1)
    assert res["id"] == 1
    assert res["days_inactive"] == 2

def test_get_customer_not_found(db_session):
    res = get_customer(db_session, 99)
    assert "error" in res

def test_get_cart_calculates_hours(db_session):
    res = get_cart(db_session, 1)
    assert res["id"] == 1
    assert 4.5 <= res["hours_since_abandoned"] <= 5.5

def test_get_merchant_policy_returns_correct_values(db_session):
    res = get_merchant_policy(db_session)
    assert res["max_discount_percent"] == 20.0

def test_search_products_by_category(db_session):
    res = search_products(db_session, category="Electronics")
    assert len(res["products"]) == 1
    assert res["products"][0]["name"] == "Test Product"

def test_dispatch_tool_routes_correctly(db_session):
    res = dispatch_tool(db_session, "get_customer", {"customer_id": 1})
    assert res["id"] == 1
