import google.generativeai as genai
from sqlalchemy.orm import Session
from datetime import datetime
from backend.db.models import Customer, Cart, CartItem, PurchaseHistory, Product, MerchantPolicy, PreviousAction

def get_customer(db: Session, customer_id: int) -> dict:
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        return {"error": "Customer not found"}
    days_inactive = (datetime.utcnow() - c.last_active_at).days
    return {
        "id": c.id, "name": c.name, "email": c.email, "phone": c.phone,
        "opted_out": c.opted_out, "segment": c.segment,
        "last_active_at": c.last_active_at.isoformat(), "days_inactive": days_inactive
    }

def get_cart(db: Session, cart_id: int) -> dict:
    c = db.query(Cart).filter(Cart.id == cart_id).first()
    if not c:
        return {"error": "Cart not found"}
    hours_since_abandoned = 0.0
    if c.abandoned_at:
        hours_since_abandoned = (datetime.utcnow() - c.abandoned_at).total_seconds() / 3600.0
    items = []
    for i in db.query(CartItem).filter(CartItem.cart_id == c.id).all():
        p = db.query(Product).filter(Product.id == i.product_id).first()
        items.append({"product_id": i.product_id, "name": p.name if p else "Unknown", "quantity": i.quantity, "unit_price": i.unit_price})
    
    return {
        "id": c.id, "customer_id": c.customer_id, "status": c.status,
        "total_value": c.total_value, "created_at": c.created_at.isoformat(),
        "abandoned_at": c.abandoned_at.isoformat() if c.abandoned_at else None,
        "hours_since_abandoned": hours_since_abandoned, "items": items
    }

def get_purchase_history(db: Session, customer_id: int, limit: int = 10) -> dict:
    history = db.query(PurchaseHistory).filter(PurchaseHistory.customer_id == customer_id).limit(limit).all()
    purchases = []
    total_spent = 0.0
    for h in history:
        p = db.query(Product).filter(Product.id == h.product_id).first()
        purchases.append({
            "product_id": h.product_id, "name": p.name if p else "Unknown",
            "category": p.category if p else "Unknown", "amount": h.amount,
            "purchased_at": h.purchased_at.isoformat()
        })
        total_spent += h.amount
    return {"customer_id": customer_id, "total_purchases": len(history), "total_spent": total_spent, "purchases": purchases}

def search_products(db: Session, category: str = None, query: str = None, limit: int = 10) -> dict:
    q = db.query(Product)
    if category:
        q = q.filter(Product.category.ilike(f"%{category}%"))
    if query:
        q = q.filter(Product.name.ilike(f"%{query}%"))
    products = q.limit(limit).all()
    return {"products": [{"id": p.id, "name": p.name, "category": p.category, "price": p.price, "inventory_count": p.inventory_count} for p in products]}

def check_inventory(db: Session, product_id: int) -> dict:
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        return {"error": "Product not found"}
    return {"product_id": p.id, "name": p.name, "inventory_count": p.inventory_count, "in_stock": p.inventory_count > 0}

def get_merchant_policy(db: Session) -> dict:
    policy = db.query(MerchantPolicy).first()
    if not policy:
        return {"error": "Policy not found"}
    return {
        "max_discount_percent": policy.max_discount_percent,
        "auto_approval_limit": policy.auto_approval_limit,
        "campaign_budget": policy.campaign_budget,
        "max_actions_per_customer": policy.max_actions_per_customer,
        "approval_required_above": policy.approval_required_above
    }

def get_previous_actions(db: Session, customer_id: int) -> dict:
    actions = db.query(PreviousAction).filter(PreviousAction.customer_id == customer_id).all()
    res = []
    for a in actions:
        res.append({
            "action_type": a.action_type, "executed_at": a.executed_at.isoformat(),
            "outcome": a.outcome, "cart_id": a.cart_id
        })
    return {"customer_id": customer_id, "total_actions": len(actions), "actions": res}

TOOL_DECLARATIONS = [
    genai.protos.Tool(function_declarations=[
        genai.protos.FunctionDeclaration(
            name="get_customer", description="Get customer details.",
            parameters=genai.protos.Schema(type=genai.protos.Type.OBJECT, properties={"customer_id": genai.protos.Schema(type=genai.protos.Type.INTEGER)})
        ),
        genai.protos.FunctionDeclaration(
            name="get_cart", description="Get cart details.",
            parameters=genai.protos.Schema(type=genai.protos.Type.OBJECT, properties={"cart_id": genai.protos.Schema(type=genai.protos.Type.INTEGER)})
        ),
        genai.protos.FunctionDeclaration(
            name="get_purchase_history", description="Get purchase history.",
            parameters=genai.protos.Schema(type=genai.protos.Type.OBJECT, properties={"customer_id": genai.protos.Schema(type=genai.protos.Type.INTEGER), "limit": genai.protos.Schema(type=genai.protos.Type.INTEGER)})
        ),
        genai.protos.FunctionDeclaration(
            name="search_products", description="Search products.",
            parameters=genai.protos.Schema(type=genai.protos.Type.OBJECT, properties={"category": genai.protos.Schema(type=genai.protos.Type.STRING), "query": genai.protos.Schema(type=genai.protos.Type.STRING), "limit": genai.protos.Schema(type=genai.protos.Type.INTEGER)})
        ),
        genai.protos.FunctionDeclaration(
            name="check_inventory", description="Check inventory.",
            parameters=genai.protos.Schema(type=genai.protos.Type.OBJECT, properties={"product_id": genai.protos.Schema(type=genai.protos.Type.INTEGER)})
        ),
        genai.protos.FunctionDeclaration(
            name="get_merchant_policy", description="Get merchant policy.",
            parameters=genai.protos.Schema(type=genai.protos.Type.OBJECT, properties={})
        ),
        genai.protos.FunctionDeclaration(
            name="get_previous_actions", description="Get previous actions.",
            parameters=genai.protos.Schema(type=genai.protos.Type.OBJECT, properties={"customer_id": genai.protos.Schema(type=genai.protos.Type.INTEGER)})
        )
    ])
]

def dispatch_tool(db: Session, tool_name: str, args: dict) -> dict:
    if tool_name == "get_customer": return get_customer(db, args.get("customer_id"))
    elif tool_name == "get_cart": return get_cart(db, args.get("cart_id"))
    elif tool_name == "get_purchase_history": return get_purchase_history(db, args.get("customer_id"), args.get("limit", 10))
    elif tool_name == "search_products": return search_products(db, args.get("category"), args.get("query"), args.get("limit", 10))
    elif tool_name == "check_inventory": return check_inventory(db, args.get("product_id"))
    elif tool_name == "get_merchant_policy": return get_merchant_policy(db)
    elif tool_name == "get_previous_actions": return get_previous_actions(db, args.get("customer_id"))
    return {"error": "Unknown tool"}
