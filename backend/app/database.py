"""SQLite database configuration and SQLAlchemy session management."""

import os
from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BACKEND_DIR / "journeypulse.db"
DATABASE_URL = os.getenv("JOURNEYPULSE_DB_URL", f"sqlite:///{DEFAULT_DB_PATH.as_posix()}")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    """Yield a database session and ensure closure after request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_sqlite_columns() -> None:
    """Add any newly introduced columns to existing SQLite tables without data loss."""
    if not DATABASE_URL.startswith("sqlite"):
        return
    migrations = {
        "friction_findings": {
            "causal_hypotheses_json": "TEXT DEFAULT '[]'",
            "prefix_predictions_json": "TEXT DEFAULT '[]'",
        },
        "recovery_actions": {
            "estimated_incentive_cost": "FLOAT DEFAULT 0.0",
            "estimated_net_margin_protected": "FLOAT DEFAULT 0.0",
            "recommended_alternatives_json": "TEXT DEFAULT '[]'",
        },
    }
    with engine.begin() as conn:
        for table, cols in migrations.items():
            existing = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
            }
            for col_name, col_def in cols.items():
                if col_name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}"))


def init_db() -> None:
    """Create all database tables and apply lightweight SQLite column migrations."""
    from . import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _ensure_sqlite_columns()
