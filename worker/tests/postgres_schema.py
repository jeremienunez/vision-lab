"""Shared PostgreSQL setup for worker integration tests."""

import os
from pathlib import Path

import psycopg
import pytest

MIGRATIONS_ROOT = Path(__file__).parents[2] / "api" / "migrations"


def required_test_database_url() -> str:
    value = os.environ.get("PERCEPTIONLAB_DATABASE_URL")
    if not value:
        pytest.skip("PERCEPTIONLAB_DATABASE_URL is required for PostgreSQL worker tests")
    ensure_schema(value)
    return value


def ensure_schema(database_url: str) -> None:
    """Apply every API migration when the test database is still empty."""
    with psycopg.connect(database_url, autocommit=True) as connection:
        exists_row = connection.execute(
            "SELECT to_regclass('public.training_jobs') IS NOT NULL"
        ).fetchone()
        assert exists_row is not None
        if exists_row[0]:
            return

        for migration_path in sorted(MIGRATIONS_ROOT.glob("*.sql")):
            connection.execute(migration_path.read_text(encoding="utf-8"))
