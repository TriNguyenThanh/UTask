"""Tạo pool PostgreSQL và session factory cho kho kế hoạch hội thoại."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from config import Settings


def build_sessions(settings: Settings):
    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=3,
        connect_args={"connect_timeout": 3},
    )
    return sessionmaker(engine, expire_on_commit=False), engine
