"""Alembic entry point. The database address comes from the application's settings."""

from alembic import context

from app.infrastructure.database import get_engine
from app.infrastructure.tables import Base

with get_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
