import json
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from app.db.models import RunRow
from app.models.schemas import Run


def make_engine(url: str):
    if url.startswith("postgresql"):
        # PgBouncer transaction mode: no server-side prepared statements
        return create_async_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5,
                                   connect_args={"statement_cache_size": 0, "prepared_statement_cache_size": 0})
    return create_async_engine(url)


def make_sessionmaker(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


class PgStore:
    def __init__(self, sm, redis):
        self.sm, self.redis = sm, redis

