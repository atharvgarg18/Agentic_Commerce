"""
Commerce Intelligence Layer — Catalog Retriever
backend/intelligence/retrieval.py

Structured retrieval layer that builds SQL queries from extracted entities,
bypassing the LLM for the retrieval path entirely.

The LLM currently calls search_catalog() because it doesn't know what the
user wants without reasoning first. This layer does the same call directly
using structured entity data — no LLM round-trip.

Reuses existing commerce_tools.search_catalog() so there is zero duplication
of query logic, catalog logic, or data access.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional

from sqlalchemy.orm import Session
from backend.intelligence.entities import Entities
from backend.db.models import Product

logger = logging.getLogger(__name__)

# Max products to return from any retrieval (keeps LLM context small if needed)
DEFAULT_LIMIT = 6
MAX_LIMIT = 12


@dataclass
class RetrievalResult:
    """Outcome of a structured catalog retrieval."""
    products: list[dict]                 # public product summaries (no internal fields)
    total_found: int
    query_used: dict                     # the actual query params sent to search_catalog
    method: str = "structured"           # "structured" | "fuzzy_name" | "empty"
    warning: Optional[str] = None


class CatalogRetriever:
    """
    Structured retrieval over the product catalog.

    Accepts Entities and translates them into a direct search_catalog() call,
    completely bypassing LLM involvement in the retrieval path.

    Security: only returns public product fields — never margin, discount_ceiling,
    or any internal merchant data. Mirrors _serialize_product_public() from catalog.py.
    """

    def retrieve(self, db: Session, entities: Entities, limit: int = DEFAULT_LIMIT) -> RetrievalResult:
        """
        Main retrieval entry point.

        Priority:
        1. If product_id is known (fuzzy matched) → fetch that product directly
        2. If product_name is known but no ID → try name search
        3. Otherwise → structured search from entities
        """
        limit = min(limit, MAX_LIMIT)

        # Case 1: direct product ID lookup
        if entities.product_id:
            product = db.query(Product).filter(Product.id == entities.product_id).first()
            if product:
                return RetrievalResult(
                    products=[self._serialize(product)],
                    total_found=1,
                    query_used={"product_id": entities.product_id},
                    method="direct_id",
                )

        # Case 2: product name mention but no ID → do a name search
        if entities.product_name:
            products = self._name_search(db, entities.product_name, limit)
            if products:
                return RetrievalResult(
                    products=[self._serialize(p) for p in products],
                    total_found=len(products),
                    query_used={"name_search": entities.product_name},
                    method="name_search",
                )

        # Case 3: structured query from entities
        return self._structured_search(db, entities, limit)

    def retrieve_alternatives(self, db: Session, product_id: int) -> list[dict]:
        """Return substitute products for a given product (public fields only)."""
        p = db.query(Product).filter(Product.id == product_id).first()
        if not p:
            return []
        sub_ids = json.loads(p.substitute_ids_json or "[]")
        if not sub_ids:
            return []
        subs = db.query(Product).filter(
            Product.id.in_(sub_ids),
            Product.inventory_count > 0,
        ).all()
        return [self._serialize(s) for s in subs]

    def retrieve_bundle(self, db: Session, product_id: int) -> list[dict]:
        """Return compatible accessories for a given product (public fields only)."""
        p = db.query(Product).filter(Product.id == product_id).first()
        if not p:
            return []
        compat_ids = json.loads(p.compatible_with_json or "[]")
        if not compat_ids:
            return []
        companions = db.query(Product).filter(
            Product.id.in_(compat_ids),
            Product.inventory_count > 0,
        ).all()
        return [self._serialize(c) for c in companions]

    def check_inventory(self, db: Session, product_id: int) -> dict:
        """Check stock for a product. Returns public info only."""
        p = db.query(Product).filter(Product.id == product_id).first()
        if not p:
            return {"error": f"Product {product_id} not found", "in_stock": False}
        return {
            "product_id": p.id,
            "product_name": p.name,
            "in_stock": (p.inventory_count or 0) > 0,
            "inventory_count": p.inventory_count or 0,
        }

    # ── Internal helpers ───────────────────────────────────────────────────────

    def _structured_search(self, db: Session, entities: Entities, limit: int) -> RetrievalResult:
        """Build and run a structured query from extracted entities."""
        # Import here to avoid circular imports
        from backend.agent.commerce_tools import search_catalog

        query_params: dict = {}
        if entities.category:
            query_params["category"] = entities.category
        if entities.price_max:
            query_params["max_price"] = entities.price_max
        if entities.price_min:
            query_params["min_price"] = entities.price_min
        if entities.brand:
            query_params["query"] = entities.brand
        elif entities.use_cases:
            query_params["query"] = " ".join(entities.use_cases)
        query_params["limit"] = limit

        if not query_params or query_params == {"limit": limit}:
            # No useful constraints — return empty to signal LLM fallback needed
            return RetrievalResult(
                products=[],
                total_found=0,
                query_used=query_params,
                method="empty",
                warning="No extractable constraints — recommend LLM fallback for open-ended query",
            )

        result = search_catalog(db, **query_params)
        products = result.get("products", [])

        return RetrievalResult(
            products=products,
            total_found=len(products),
            query_used=query_params,
            method="structured",
        )

    def _name_search(self, db: Session, name: str, limit: int) -> list[Product]:
        """Fuzzy name search against product catalog."""
        products = db.query(Product).filter(
            Product.inventory_count > 0
        ).all()
        scored = []
        for p in products:
            score = SequenceMatcher(None, name.lower(), p.name.lower()).ratio()
            if score >= 0.60:
                scored.append((score, p))
        scored.sort(key=lambda x: -x[0])
        return [p for _, p in scored[:limit]]

    def _serialize(self, p: Product) -> dict:
        """
        Public-only serialization — NEVER exposes margin, discount_ceiling,
        or any other internal merchant field.
        Mirrors _serialize_product_public() in catalog.py.
        """
        attrs = {}
        try:
            attrs = json.loads(p.attributes_json or "{}")
        except Exception:
            pass

        tags = []
        try:
            tags = json.loads(p.tags_json or "[]")
        except Exception:
            pass

        use_cases = []
        try:
            use_cases = json.loads(p.use_cases_json or "[]")
        except Exception:
            pass

        return {
            "id": p.id,
            "name": p.name,
            "brand": p.brand,
            "category": p.category,
            "subcategory": p.subcategory,
            "price": p.price,
            "in_stock": (p.inventory_count or 0) > 0,
            "inventory_count": p.inventory_count or 0,
            "description": p.description,
            "attributes": attrs,
            "tags": tags,
            "use_cases": use_cases,
            "warranty_months": p.warranty_months,
            "return_days": p.return_days,
            "delivery_days": p.delivery_days,
            "sku": p.sku,
            "image_url": p.image_url,
        }
