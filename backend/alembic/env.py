
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.database.connection import Base, DATABASE_URL, engine
import app.database.init_db  # Import all models into Base.metadata


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


target_metadata = Base.metadata

# Allow using a separate database for migration generation/testing.
# Fall back to the application's database URL if the variable is unset or empty.
ALEMBIC_DATABASE_URL = (
    os.getenv("ALEMBIC_DATABASE_URL") or DATABASE_URL
)


# Created by migration e5f3b8d1a624 only; it is not part of the models.
MIGRATION_ONLY_INDEXES = {"uq_companies_single_row"}


def include_object(obj, name, type_, reflected, compare_to):
    return not (type_ == "index" and name in MIGRATION_ONLY_INDEXES)


def run_migrations_offline() -> None:
    """Run migrations without creating a database connection."""

    context.configure(
        url=ALEMBIC_DATABASE_URL,
        target_metadata=target_metadata,
        include_object=include_object,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations using the selected database."""

    custom_database_url = os.getenv("ALEMBIC_DATABASE_URL")

    migration_engine = (
        create_engine(
            custom_database_url,
            poolclass=pool.NullPool
        )
        if custom_database_url
        else engine
    )

    try:
        with migration_engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                include_object=include_object,
                compare_type=True,
            )

            with context.begin_transaction():
                context.run_migrations()

    finally:
        if custom_database_url:
            migration_engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
