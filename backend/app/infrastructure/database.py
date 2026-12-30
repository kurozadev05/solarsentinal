from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """Create the engine lazily, so the API can start while the database is down."""
    url = get_settings().database_url
    # SQLite is supported for a quick start without PostgreSQL.
    options = {"timeout": 15} if url.startswith("sqlite") else {"connect_timeout": 2}
    return create_engine(url, pool_pre_ping=True, connect_args=options)


def check_database() -> str:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return "unavailable"
    return "ok"
