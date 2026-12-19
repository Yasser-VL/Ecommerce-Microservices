import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/notification_db.db")

_is_sqlite = SQLALCHEMY_DATABASE_URL.startswith("sqlite")
if _is_sqlite:
    # Create the folder for the database file if it does not exist yet.
    Path(SQLALCHEMY_DATABASE_URL.split("///", 1)[1]).parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()
