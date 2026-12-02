"""Shared PostgreSQL pool and schema initialization."""

from psycopg_pool import ConnectionPool

from app.infrastructure.persistence.migration_runner import apply_schema_migrations


class PostgresStorage:
    storage_name = "postgres"

    def __init__(self, database_url: str, *, pool_size: int = 4, connect_timeout: float = 10) -> None:
        self.pool = ConnectionPool(
            database_url, min_size=1, max_size=max(1, pool_size),
            check=ConnectionPool.check_connection, open=False,
        )
        try:
            self.pool.open(wait=True, timeout=connect_timeout)
            with self.pool.connection() as connection:
                apply_schema_migrations(connection)
        except Exception:
            self.pool.close()
            raise

    def close(self) -> None:
        self.pool.close()
