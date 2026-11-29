from backend.db.database import create_tables
from backend.db.seed import run_seed

if __name__ == "__main__":
    create_tables()
    run_seed()
