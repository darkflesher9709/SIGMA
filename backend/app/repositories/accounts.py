"""Idempotent PostgreSQL account storage for hosted deployments."""

import certifi
import psycopg

from app.core.config import get_settings


def connect():
    url = get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL no está configurada")
    if not url.startswith(("postgresql://", "postgres://")):
        raise ValueError("DATABASE_URL debe apuntar a PostgreSQL")
    return psycopg.connect(url, sslmode="verify-full", sslrootcert=certifi.where(), connect_timeout=10)


def migrate() -> None:
    """Safe to repeat; preserves every existing account and row."""
    with connect() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS sigma_users (
                username VARCHAR(30) PRIMARY KEY,
                display_name VARCHAR(100) NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)


def find_account(username: str) -> tuple[str, str] | None:
    with connect() as connection:
        row = connection.execute(
            "SELECT password_hash, display_name FROM sigma_users WHERE username = %s",
            (username,),
        ).fetchone()
    return (row[0], row[1]) if row else None
