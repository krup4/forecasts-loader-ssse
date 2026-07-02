"""Database migrations for weather data service."""

from typing import Callable, Coroutine, Any

import asyncpg

# Type alias for a migration body — receives a connection, returns a coroutine.
MigrationFn = Callable[[asyncpg.Connection], Coroutine[Any, Any, None]]


async def _ensure_migrations_table(conn: asyncpg.Connection) -> None:
    """Idempotently create the schema_migrations tracking table."""
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            id          SERIAL PRIMARY KEY,
            name        VARCHAR(255) NOT NULL UNIQUE,
            applied_at  TIMESTAMP NOT NULL DEFAULT NOW()
        )
    """)


async def _apply_migration(
    conn: asyncpg.Connection,
    name: str,
    fn: MigrationFn,
) -> None:
    """
    Check whether migration *name* has already been applied and, if not,
    run *fn* — all inside a single transaction.

    The check-and-mark pattern guarantees idempotency even when the service
    is restarted mid-migration: either the whole migration (DDL + INSERT into
    schema_migrations) commits, or nothing does.
    """
    async with conn.transaction():
        row = await conn.fetchrow(
            "SELECT 1 FROM schema_migrations WHERE name = $1", name
        )
        if row:
            return  # already applied — nothing to do

        await fn(conn)

        await conn.execute(
            "INSERT INTO schema_migrations (name) VALUES ($1)", name
        )
        print(f"[MIGRATION] Applied: {name}", flush=True)


# ---------------------------------------------------------------------------
# Individual migration bodies
# ---------------------------------------------------------------------------

async def _migration_initial_schema(conn: asyncpg.Connection) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stations (
            id        SERIAL PRIMARY KEY,
            wmo_index VARCHAR(5)   NOT NULL UNIQUE,
            name      VARCHAR(255) NOT NULL,
            country   VARCHAR(255)
        )
    """)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS weather_data (
            id               SERIAL PRIMARY KEY,
            station_id       INTEGER      NOT NULL REFERENCES stations(id),
            observation_date DATE         NOT NULL,
            quality_flag     VARCHAR(1),
            avg_temp         DECIMAL(5,1)
        )
    """)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS load_progress (
            id          SERIAL PRIMARY KEY,
            source_name VARCHAR(255) NOT NULL UNIQUE,
            byte_offset BIGINT       NOT NULL DEFAULT 0,
            updated_at  TIMESTAMP    NOT NULL DEFAULT NOW()
        )
    """)


async def _migration_add_loaded_column(conn: asyncpg.Connection) -> None:
    await conn.execute("""
        ALTER TABLE load_progress
        ADD COLUMN IF NOT EXISTS loaded BOOLEAN NOT NULL DEFAULT FALSE
    """)


async def _migration_add_country_column(conn: asyncpg.Connection) -> None:
    await conn.execute("""
        ALTER TABLE stations
        ADD COLUMN IF NOT EXISTS country VARCHAR(255)
    """)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

async def run_migration(pool: asyncpg.Pool) -> None:
    """
    Apply all pending migrations.

    The migrations tracking table is created idempotently before anything
    else; then each migration is applied in its own transaction via
    _apply_migration so that the check-and-apply step is atomic.
    """
    async with pool.acquire() as conn:
        await _ensure_migrations_table(conn)

        await _apply_migration(conn, "initial_schema", _migration_initial_schema)
        await _apply_migration(conn, "add_loaded_column", _migration_add_loaded_column)
        await _apply_migration(conn, "add_country_column", _migration_add_country_column)
