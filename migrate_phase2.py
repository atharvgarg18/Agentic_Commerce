"""Phase 2 database migration — adds new columns to existing SQLite database."""
from backend.db.database import SessionLocal
from backend.db.seed import _update_product_fields
from sqlalchemy import text

db = SessionLocal()

# ── Add Phase 2 columns to product table (idempotent) ─────────────────────────
phase2_product_cols = [
    ("subcategory",         "VARCHAR"),
    ("use_cases_json",      "TEXT"),
    ("substitute_ids_json", "TEXT"),
    ("warranty_months",     "INTEGER"),
    ("return_days",         "INTEGER"),
    ("delivery_days",       "INTEGER"),
    ("sku",                 "VARCHAR"),
]

for col_name, col_type in phase2_product_cols:
    try:
        db.execute(text(f"ALTER TABLE product ADD COLUMN {col_name} {col_type}"))
        db.commit()
        print(f"  + Added column: product.{col_name}")
    except Exception as e:
        if "duplicate column" in str(e).lower():
            print(f"  = Exists already: product.{col_name}")
        else:
            print(f"  ! Error {col_name}: {e}")

# ── Add source column to session_cart ─────────────────────────────────────────
try:
    db.execute(text("ALTER TABLE session_cart ADD COLUMN source VARCHAR"))
    db.commit()
    print("  + Added column: session_cart.source")
except Exception as e:
    if "duplicate column" in str(e).lower():
        print("  = Exists already: session_cart.source")
    else:
        print(f"  ! Error session_cart.source: {e}")

db.close()

# ── Enrich products (inserts IDs 16-22, updates Phase 2 fields on 1-15) ────────
print("\nRunning _update_product_fields to enrich all 22 products...")
db2 = SessionLocal()
try:
    _update_product_fields(db2)
    from backend.db.models import Product
    count = db2.query(Product).count()
    print(f"  = Products in DB: {count}")
finally:
    db2.close()

print("\nMigration complete.")
