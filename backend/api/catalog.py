"""
Catalog API — Phase 2.

Security model:
  _serialize_product_public()   → customer-visible fields only. NO margin, NO discount_ceiling.
  _serialize_product_internal() → extends public, adds merchant-internal fields.
                                   Used only by /api/catalog/agent (Phase 3 AI Buyer).

All existing endpoints (/products, /products/{id}, /categories, /cross-sells, /search)
use the PUBLIC serializer. Internal fields are never returned to unauthenticated callers.

# TODO: Add bearer token auth to /api/catalog/agent before production.
"""
import json
from fastapi import APIRouter, Depends, Query, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from backend.db.database import get_db
from backend.db.models import Product, MerchantPolicy

router = APIRouter(prefix='/api/catalog', tags=['catalog'])


# ── Serializers ────────────────────────────────────────────────────────────────

def _serialize_product_public(p) -> dict:
    """
    Customer-safe product representation.
    NEVER includes: margin_percent, discount_ceiling, or any internal signals.
    """
    attrs = json.loads(p.attributes_json or '{}')
    return {
        'id':               p.id,
        'sku':              p.sku,
        'name':             p.name,
        'brand':            p.brand,
        'category':         p.category,
        'subcategory':      p.subcategory,
        'price':            p.price,
        'currency':         'INR',
        'inventory_count':  p.inventory_count,
        'in_stock':         (p.inventory_count or 0) > 0,
        'description':      p.description,
        'specifications':   attrs,                                         # renamed from 'attributes' for clarity
        'compatible_with':  json.loads(p.compatible_with_json or '[]'),
        'substitute_ids':   json.loads(p.substitute_ids_json or '[]'),
        'tags':             json.loads(p.tags_json or '[]'),
        'use_cases':        json.loads(p.use_cases_json or '[]'),
        'warranty_months':  p.warranty_months,
        'return_days':      p.return_days,
        'delivery_days':    p.delivery_days,
        'image_url':        p.image_url,
    }


def _serialize_product_internal(p) -> dict:
    """
    Merchant/agent-internal representation — extends public with commercial signals.
    Used ONLY by /api/catalog/agent (Phase 3 AI Buyer endpoint).
    NEVER return this to customer-facing endpoints.
    """
    pub = _serialize_product_public(p)
    pub.update({
        # Internal commercial metadata
        'margin_percent':         p.margin_percent,
        'discount_ceiling':       p.discount_ceiling,
        'inventory_pressure':     _inventory_pressure(p.inventory_count),
        'merchant_priority':      _merchant_priority(p),
    })
    return pub


def _inventory_pressure(inventory_count: int) -> str:
    """Qualitative inventory signal for agent reasoning."""
    if inventory_count is None or inventory_count == 0:
        return "out_of_stock"
    if inventory_count <= 5:
        return "critical"
    if inventory_count <= 15:
        return "low"
    if inventory_count <= 40:
        return "normal"
    return "high"


def _merchant_priority(p) -> str:
    """
    Rough merchant priority signal. Higher margin + low inventory pressure = push to sell.
    This is a simple heuristic. Phase 4 will replace this with proper expected-profit calc.
    """
    margin = p.margin_percent or 0
    inv = p.inventory_count or 0
    if inv == 0:
        return "unavailable"
    if margin >= 50 and inv > 20:
        return "high"       # High-margin, well-stocked — merchant wants to sell this
    if margin >= 35:
        return "medium"
    return "standard"


# ── List products ──────────────────────────────────────────────────────────────

@router.get('/products')
def list_products(
    category:      Optional[str]   = Query(None),
    max_price:     Optional[float] = Query(None),
    min_price:     Optional[float] = Query(None),
    query:         Optional[str]   = Query(None),
    in_stock_only: bool            = Query(False),   # Changed: show OOS items on storefront
    limit:         int             = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    q = db.query(Product)
    if category:
        q = q.filter(Product.category.ilike(f'%{category}%'))
    if query:
        q = q.filter(
            Product.name.ilike(f'%{query}%') |
            Product.description.ilike(f'%{query}%') |
            Product.brand.ilike(f'%{query}%')
        )
    if max_price is not None:
        q = q.filter(Product.price <= max_price)
    if min_price is not None:
        q = q.filter(Product.price >= min_price)
    if in_stock_only:
        q = q.filter(Product.inventory_count > 0)
    products = q.order_by(Product.category, Product.price).limit(limit).all()
    return {'count': len(products), 'products': [_serialize_product_public(p) for p in products]}


# ── Single product ─────────────────────────────────────────────────────────────

@router.get('/products/{product_id}')
def get_product(product_id: int, db: Session = Depends(get_db)):
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail=f'Product {product_id} not found')
    return _serialize_product_public(p)


# ── Categories ─────────────────────────────────────────────────────────────────

@router.get('/categories')
def list_categories(db: Session = Depends(get_db)):
    products = db.query(Product).all()
    category_map: Dict[str, dict] = {}
    for p in products:
        cat = p.category or 'Uncategorised'
        if cat not in category_map:
            category_map[cat] = {'category': cat, 'total': 0, 'in_stock': 0}
        category_map[cat]['total'] += 1
        if (p.inventory_count or 0) > 0:
            category_map[cat]['in_stock'] += 1
    categories = sorted(category_map.values(), key=lambda c: c['total'], reverse=True)
    return {'count': len(categories), 'categories': categories}


# ── Cross-sells ────────────────────────────────────────────────────────────────

@router.get('/cross-sells/{product_id}')
def get_cross_sells(product_id: int, db: Session = Depends(get_db)):
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail=f'Product {product_id} not found')
    compat_ids = json.loads(p.compatible_with_json or '[]')
    if not compat_ids:
        return {'product_id': product_id, 'product_name': p.name, 'cross_sells': []}
    related = db.query(Product).filter(Product.id.in_(compat_ids)).all()
    return {
        'product_id':   product_id,
        'product_name': p.name,
        'cross_sells':  [_serialize_product_public(r) for r in related],
    }


# ── Product alternatives ───────────────────────────────────────────────────────

@router.get('/products/{product_id}/alternatives')
def get_alternatives(product_id: int, db: Session = Depends(get_db)):
    """
    Returns substitute products for a given product.
    If the product is out of stock, automatically surfaces substitutes.
    Includes price delta and key tradeoffs for agent reasoning.
    """
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail=f'Product {product_id} not found')

    sub_ids = json.loads(p.substitute_ids_json or '[]')
    if not sub_ids:
        return {
            'product_id':     product_id,
            'product_name':   p.name,
            'out_of_stock':   (p.inventory_count or 0) == 0,
            'alternatives':   [],
            'message':        'No alternatives configured for this product.',
        }

    subs = db.query(Product).filter(Product.id.in_(sub_ids)).all()

    alternatives = []
    for s in subs:
        price_delta = round(s.price - p.price, 2)
        tradeoffs = _compute_tradeoffs(p, s)
        alternatives.append({
            **_serialize_product_public(s),
            'price_delta':     price_delta,                    # negative = cheaper
            'price_delta_pct': round((price_delta / p.price) * 100, 1) if p.price else 0,
            'direction':       'cheaper' if price_delta < 0 else 'premium',
            'key_tradeoffs':   tradeoffs,
        })

    # Sort: cheaper alternatives first
    alternatives.sort(key=lambda a: a['price_delta'])

    return {
        'product_id':   product_id,
        'product_name': p.name,
        'out_of_stock': (p.inventory_count or 0) == 0,
        'alternatives': alternatives,
    }


def _compute_tradeoffs(original: Product, substitute: Product) -> list:
    """Generate human+agent-readable tradeoff summary between two products."""
    tradeoffs = []
    orig_attrs = json.loads(original.attributes_json or '{}')
    sub_attrs  = json.loads(substitute.attributes_json or '{}')

    price_delta = substitute.price - original.price
    if price_delta < 0:
        tradeoffs.append(f"₹{abs(price_delta):,.0f} cheaper")
    elif price_delta > 0:
        tradeoffs.append(f"₹{price_delta:,.0f} more expensive")

    # Compare key specs if same category
    spec_comparisons = [
        ('ram_gb',       'RAM',       'GB',  True),
        ('storage_gb',   'Storage',   'GB',  True),
        ('battery_h',    'Battery',   'h',   True),
        ('battery_days', 'Battery',   'd',   True),
        ('weight_kg',    'Weight',    'kg',  False),   # lower is better
        ('camera_main_mp', 'Camera',  'MP',  True),
    ]
    for key, label, unit, higher_is_better in spec_comparisons:
        ov = orig_attrs.get(key)
        sv = sub_attrs.get(key)
        if ov is not None and sv is not None and ov != sv:
            if higher_is_better:
                better = substitute if sv > ov else original
                desc = f"Better {label}" if better is substitute else f"Lower {label}"
            else:
                better = substitute if sv < ov else original
                desc = f"Lighter" if better is substitute and key == 'weight_kg' else f"Lower {label}"
            tradeoffs.append(f"{desc} ({sv}{unit} vs {ov}{unit})")

    # ANC comparison
    if 'anc' in orig_attrs and 'anc' in sub_attrs:
        if orig_attrs['anc'] and not sub_attrs['anc']:
            tradeoffs.append("No Active Noise Cancellation")
        elif not orig_attrs['anc'] and sub_attrs['anc']:
            tradeoffs.append("Has Active Noise Cancellation")

    return tradeoffs[:4]  # cap at 4 tradeoffs for readability


# ── Product bundle ─────────────────────────────────────────────────────────────

@router.get('/products/{product_id}/bundle')
def get_bundle(product_id: int, db: Session = Depends(get_db)):
    """
    Returns the product + all compatible/complementary items as a suggested bundle.
    Provides bundle total and per-item breakdown.
    The agent uses this to suggest a complete setup.
    """
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail=f'Product {product_id} not found')

    compat_ids = json.loads(p.compatible_with_json or '[]')
    compat_products = []
    bundle_total = p.price

    if compat_ids:
        companions = db.query(Product).filter(
            Product.id.in_(compat_ids),
            Product.inventory_count > 0,
        ).all()
        for c in companions:
            compat_products.append(_serialize_product_public(c))
            bundle_total += c.price

    return {
        'anchor_product':      _serialize_product_public(p),
        'bundle_items':        compat_products,
        'bundle_item_count':   len(compat_products),
        'bundle_total':        round(bundle_total, 2),
        'anchor_price':        p.price,
        'accessories_total':   round(bundle_total - p.price, 2),
        'note':                'Bundle price is sum of individual items — no automatic bundle discount.',
    }


# ── Batch inventory check ─────────────────────────────────────────────────────

class InventoryCheckRequest(BaseModel):
    product_ids: List[int]


@router.post('/check-inventory')
def check_inventory(body: InventoryCheckRequest, db: Session = Depends(get_db)):
    """
    Batch inventory check for a list of product IDs.
    Returns per-product availability. Used by Phase 3 AI Buyer before placing an order.
    """
    results = []
    for pid in body.product_ids:
        p = db.query(Product).filter(Product.id == pid).first()
        if not p:
            results.append({'product_id': pid, 'found': False, 'in_stock': False, 'inventory_count': 0})
        else:
            results.append({
                'product_id':     pid,
                'found':          True,
                'name':           p.name,
                'in_stock':       (p.inventory_count or 0) > 0,
                'inventory_count': p.inventory_count or 0,
                'inventory_pressure': _inventory_pressure(p.inventory_count),
            })
    all_available = all(r['in_stock'] for r in results if r['found'])
    return {
        'checked': len(results),
        'all_available': all_available,
        'results': results,
    }


# ── Structured search ──────────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    query:      Optional[str]            = None
    category:   Optional[str]            = None
    max_price:  Optional[float]          = None
    min_price:  Optional[float]          = None
    in_stock_only: bool                  = False
    attributes: Optional[Dict[str, Any]] = None


@router.post('/search')
def search_catalog(body: SearchRequest, db: Session = Depends(get_db)):
    q = db.query(Product)
    if body.in_stock_only:
        q = q.filter(Product.inventory_count > 0)
    if body.category:
        q = q.filter(Product.category.ilike(f'%{body.category}%'))
    if body.query:
        q = q.filter(
            Product.name.ilike(f'%{body.query}%') |
            Product.description.ilike(f'%{body.query}%') |
            Product.brand.ilike(f'%{body.query}%') |
            Product.tags_json.ilike(f'%{body.query}%')
        )
    if body.max_price is not None:
        q = q.filter(Product.price <= body.max_price)
    if body.min_price is not None:
        q = q.filter(Product.price >= body.min_price)
    products = q.order_by(Product.price).limit(50).all()
    if body.attributes:
        filtered = []
        for p in products:
            attrs = json.loads(p.attributes_json or '{}')
            match = all(
                str(attrs.get(k, '')).lower() == str(v).lower()
                for k, v in body.attributes.items()
            )
            if match:
                filtered.append(p)
        products = filtered
    serialised = [_serialize_product_public(p) for p in products]
    # Attach relevance hints
    for item in serialised:
        hints = []
        if body.query:
            kw = body.query.lower()
            if kw in (item['name'] or '').lower():
                hints.append('name_match')
            if kw in (item['description'] or '').lower():
                hints.append('description_match')
            if any(kw in t.lower() for t in item.get('tags', [])):
                hints.append('tag_match')
            if any(kw in u.lower() for u in item.get('use_cases', [])):
                hints.append('use_case_match')
        item['_relevance_hints'] = hints
    return {'query': body.model_dump(exclude_none=True), 'count': len(serialised), 'products': serialised}


# ── Machine-readable agent catalog (Phase 3 AI Buyer) ─────────────────────────
# TODO: Add bearer token auth before production — this endpoint exposes internal fields.

@router.get('/agent')
def get_agent_catalog(db: Session = Depends(get_db)):
    """
    Complete machine-readable catalog for Phase 3 AI Buyer.

    Returns all products with internal fields (margin, discount_ceiling, inventory_pressure).
    Designed to be deterministic, unambiguous, and parseable without HTML.

    An AI Buyer consumes this endpoint to:
    - Discover what the merchant sells
    - Understand pricing, availability, compatibility
    - Identify substitutes and bundles
    - Reason about which products to recommend or purchase

    Schema version is bumped when breaking changes are made to the response structure.
    """
    products     = db.query(Product).order_by(Product.category, Product.price).all()
    policy       = db.query(MerchantPolicy).first()

    policy_summary = None
    if policy:
        policy_summary = {
            'max_discount_percent':    policy.max_discount_percent,
            'auto_approval_limit':     policy.auto_approval_limit,
            'approval_required_above': policy.approval_required_above,
            'campaign_budget_inr':     policy.campaign_budget,
        }

    categories = sorted(set(p.category for p in products if p.category))
    in_stock   = [p for p in products if (p.inventory_count or 0) > 0]

    return {
        'schema_version': '2.0',
        'generated_at':   __import__('datetime').datetime.utcnow().isoformat() + 'Z',
        'merchant': {
            'name':     'AI Agentic Commerce Demo Store',
            'currency': 'INR',
            'locale':   'en-IN',
        },
        'catalog_summary': {
            'total_products': len(products),
            'in_stock':       len(in_stock),
            'out_of_stock':   len(products) - len(in_stock),
            'categories':     categories,
        },
        'products': [_serialize_product_internal(p) for p in products],
        'field_schema': {
            # Public fields
            'id':              {'type': 'integer', 'description': 'Unique product ID — stable across reseeds'},
            'sku':             {'type': 'string',  'description': 'Stock-keeping unit identifier'},
            'name':            {'type': 'string',  'description': 'Product display name'},
            'brand':           {'type': 'string',  'description': 'Manufacturer brand'},
            'category':        {'type': 'string',  'description': 'Top-level category', 'known_values': categories},
            'subcategory':     {'type': 'string',  'description': 'Subcategory for narrower classification'},
            'price':           {'type': 'number',  'description': 'List price in INR (number, not string)'},
            'currency':        {'type': 'string',  'description': 'Always "INR"'},
            'inventory_count': {'type': 'integer', 'description': 'Units in stock (0 = out of stock)'},
            'in_stock':        {'type': 'boolean', 'description': 'True if inventory_count > 0'},
            'description':     {'type': 'string',  'description': 'Full product description'},
            'specifications':  {'type': 'object',  'description': 'Key-value product specs'},
            'compatible_with': {'type': 'array', 'items': 'integer', 'description': 'IDs of complementary/compatible products'},
            'substitute_ids':  {'type': 'array', 'items': 'integer', 'description': 'IDs of direct substitute/alternative products'},
            'tags':            {'type': 'array', 'items': 'string',  'description': 'Search and classification tags'},
            'use_cases':       {'type': 'array', 'items': 'string',  'description': 'Specific use-case scenarios'},
            'warranty_months': {'type': 'integer', 'description': 'Manufacturer warranty in months'},
            'return_days':     {'type': 'integer', 'description': 'Return window in days (0 = no returns)'},
            'delivery_days':   {'type': 'integer', 'description': 'Estimated delivery in business days (0 = unavailable)'},
            # Internal-only fields
            'margin_percent':       {'type': 'number',  'description': '[INTERNAL] Gross margin % — for profit-aware agent reasoning'},
            'discount_ceiling':     {'type': 'number',  'description': '[INTERNAL] Max discount % for this product — enforced by policy engine'},
            'inventory_pressure':   {'type': 'string',  'description': '[INTERNAL] Qualitative inventory signal: out_of_stock|critical|low|normal|high'},
            'merchant_priority':    {'type': 'string',  'description': '[INTERNAL] Merchant push priority: unavailable|standard|medium|high'},
        },
        'commerce_endpoints': {
            'GET  /api/catalog/products':                 'List all products (public fields only)',
            'GET  /api/catalog/products/{id}':            'Single product detail (public)',
            'GET  /api/catalog/products/{id}/alternatives': 'Substitute products with price deltas',
            'GET  /api/catalog/products/{id}/bundle':     'Product + all compatible items as bundle',
            'GET  /api/catalog/categories':               'Categories with counts',
            'GET  /api/catalog/cross-sells/{id}':         'Compatible/complementary products',
            'POST /api/catalog/search':                   'Structured search with filters',
            'POST /api/catalog/check-inventory':          'Batch inventory check by product IDs',
            'GET  /api/catalog/agent':                    'This endpoint — full catalog with internal fields',
            'POST /api/conversation/start':               'Create a shopping session',
            'POST /api/conversation/{key}/cart/add':      'Add product to cart directly (no agent needed)',
            'GET  /api/conversation/{key}/cart':          'Get session cart',
            'POST /api/conversation/{key}/checkout':      'Create Razorpay order from cart',
            'POST /api/conversation/{key}/verify-payment':'Verify Razorpay HMAC signature — marks order paid',
        },
        'merchant_policy': policy_summary,
        'agent_notes': [
            'All prices are numbers in INR — never strings.',
            'inventory_count=0 means out of stock. Check in_stock before recommending.',
            'substitute_ids lists direct alternatives — call GET /alternatives for comparison data.',
            'compatible_with lists complementary products for bundling and cross-sell.',
            'discount_ceiling is enforced server-side — the policy engine rejects violations.',
            'An agent must never quote discount_ceiling or margin_percent to a customer.',
            'Trust layer: LLM → Policy Engine → Authorization → Razorpay → Verification → Audit.',
            'The LLM must NEVER directly call Razorpay. Use the conversation/checkout/verify-payment chain.',
        ],
    }


# ── Legacy agent-schema endpoint (kept for backward compat) ───────────────────

@router.get('/agent-schema')
def get_agent_schema(db: Session = Depends(get_db)):
    """
    Deprecated in Phase 2. Redirects to /agent with a schema_version pointer.
    Kept for backward compatibility with any Phase 1 consumers.
    """
    return {
        'schema_version': '1.0',
        'deprecated':     True,
        'successor':      'GET /api/catalog/agent (schema_version 2.0)',
        'note':           'This endpoint is frozen. Use /api/catalog/agent for Phase 2+ data.',
    }
