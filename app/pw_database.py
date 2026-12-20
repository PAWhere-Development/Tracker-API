"""Database connection and schema migration helpers for PAWhere-owned tables."""
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from .config import settings


SCHEMA_RESOURCES = ("devices", "users", "geofences", "positions", "events")


def connect():
    if not settings.database_url:
        raise RuntimeError("PAWHERE_DATABASE_URL is not configured")
    return psycopg.connect(
        settings.database_url,
        connect_timeout=settings.database_connect_timeout,
        row_factory=dict_row,
    )


def migrate() -> None:
    schema = Path(__file__).with_name("pw_schema.sql").read_text(encoding="utf-8")
    with connect() as connection:
        connection.execute(schema)
        for resource in SCHEMA_RESOURCES:
            connection.execute(
                "INSERT INTO pw_sync_state(resource) VALUES (%s) ON CONFLICT (resource) DO NOTHING",
                (resource,),
            )


def ping() -> bool:
    try:
        with connect() as connection:
            connection.execute("SELECT 1").fetchone()
        return True
    except (psycopg.Error, RuntimeError, OSError):
        return False
