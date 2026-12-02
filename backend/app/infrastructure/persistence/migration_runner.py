"""Versioned PostgreSQL migrations for the shared application database.

Keeping migrations here makes schema ownership explicit without introducing a
second application just to run one table. Each migration is applied once and
its checksum is retained so an already-applied migration cannot be edited
silently.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from psycopg import Connection

__all__ = ["apply_schema_migrations"]

_MIGRATIONS = Path(__file__).with_name("migrations")
# Preserve the original ledger and lock names so existing databases upgrade in place.
_LOCK_NAME = "ai_interviewer:interview_migrations"


def apply_schema_migrations(connection: Connection) -> None:
    """Apply pending interview schema migrations in filename order."""
    migration_files = sorted(_MIGRATIONS.glob("*.sql"))
    if not migration_files:
        raise RuntimeError(f"No interview migrations found in {_MIGRATIONS}")

    with connection.transaction():
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS interview_schema_migrations (
                version     text PRIMARY KEY,
                checksum    text NOT NULL,
                applied_at  timestamptz NOT NULL DEFAULT now()
            )
            """
        )
        # Multiple backend workers may start together. A transaction-scoped
        # advisory lock makes the check/apply/record sequence single-writer.
        connection.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (_LOCK_NAME,))

        applied = dict(
            connection.execute(
                "SELECT version, checksum FROM interview_schema_migrations"
            ).fetchall()
        )
        for migration in migration_files:
            version = migration.name.split("_", 1)[0]
            sql = migration.read_text(encoding="utf-8")
            checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()
            recorded_checksum = applied.get(version)
            if recorded_checksum:
                if recorded_checksum != checksum:
                    raise RuntimeError(
                        f"Interview migration {version} changed after it was applied. "
                        "Create a new migration instead of editing an existing one."
                    )
                continue

            connection.execute(sql)
            connection.execute(
                "INSERT INTO interview_schema_migrations (version, checksum) VALUES (%s, %s)",
                (version, checksum),
            )
