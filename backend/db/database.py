from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from typing import Generator
from backend.config import settings
from backend.db.models import Base

engine = create_engine(settings.DATABASE_URL, connect_args={"check_same_thread": False})

# SQLite performance pragmas — applied once per new connection.
# synchronous=NORMAL: skip per-commit fsync (still safe; durability loss
#   only in the event of an OS crash mid-write, acceptable for SQLite dev/demo).
# journal_mode=WAL: write-ahead log allows concurrent readers during writes,
#   reduces lock contention and commit latency on Windows significantly.
# cache_size=-64000: 64 MB page cache reduces repeated page reads.
if settings.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA cache_size=-64000")
        cur.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def create_tables():
    Base.metadata.create_all(bind=engine)
