"""Library adapters share the active storage connection and its lifetime."""

from datetime import datetime, timezone

from app.modules.materials.domain.library import MaterialKind, SavedMaterial
from app.infrastructure.persistence.sqlite import SQLiteStorage

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS saved_materials (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('resume', 'jd')),
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    source_filename TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS saved_materials_kind_updated_idx
    ON saved_materials (kind, updated_at DESC, id DESC);
CREATE TABLE IF NOT EXISTS saved_material_sources (
    material_id TEXT PRIMARY KEY REFERENCES saved_materials(id) ON DELETE CASCADE,
    data BLOB NOT NULL
);
"""

_COLUMNS = "id, kind, title, content, source_filename, created_at, updated_at"
_READ_COLUMNS = _COLUMNS + ", EXISTS (SELECT 1 FROM saved_material_sources WHERE material_id = saved_materials.id)"


class _Library:
    def _execute(self, sql, parameters):
        raise NotImplementedError

    def _execute_many(self, statements):
        raise NotImplementedError

    @staticmethod
    def _material(row) -> SavedMaterial:
        return SavedMaterial(**dict(zip(
            ("id", "kind", "title", "text", "source_filename", "created_at", "updated_at", "has_source_file"), row
        )))

    def add(self, material: SavedMaterial, source_file: bytes | None = None) -> None:
        statements = [(
            f"INSERT INTO saved_materials ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (material.id, material.kind, material.title, material.text, material.source_filename,
             material.created_at.isoformat(), material.updated_at.isoformat()),
        )]
        if source_file is not None:
            statements.append(("INSERT INTO saved_material_sources (material_id, data) VALUES (?, ?)", (material.id, source_file)))
        self._execute_many(statements)

    def get_source(self, material_id: str) -> bytes | None:
        rows, _ = self._execute("SELECT data FROM saved_material_sources WHERE material_id = ?", (material_id,))
        return bytes(rows[0][0]) if rows else None

    def get(self, material_id: str) -> SavedMaterial | None:
        rows, _ = self._execute(f"SELECT {_READ_COLUMNS} FROM saved_materials WHERE id = ?", (material_id,))
        return self._material(rows[0]) if rows else None

    def list_recent(self, kind: MaterialKind, *, limit: int, offset: int) -> list[SavedMaterial]:
        rows, _ = self._execute(
            f"SELECT {_READ_COLUMNS} FROM saved_materials WHERE kind = ? ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?",
            (kind, limit, offset),
        )
        return [self._material(row) for row in rows]

    def rename(self, material_id: str, title: str) -> bool:
        _, count = self._execute(
            "UPDATE saved_materials SET title = ?, updated_at = ? WHERE id = ?",
            (title, datetime.now(timezone.utc).isoformat(), material_id),
        )
        return count > 0

    def delete(self, material_id: str) -> bool:
        _, count = self._execute("DELETE FROM saved_materials WHERE id = ?", (material_id,))
        return count > 0


class SQLiteMaterialLibrary(_Library):
    def __init__(self, storage: SQLiteStorage):
        self._connection = storage.connection
        self._lock = storage.lock
        with self._lock, self._connection:
            self._connection.executescript(SCHEMA_SQL)

    def _execute(self, sql, parameters):
        with self._lock, self._connection:
            cursor = self._connection.execute(sql, parameters)
            rows = [tuple(row) for row in cursor.fetchall()] if cursor.description else []
            return rows, cursor.rowcount

    def _execute_many(self, statements):
        with self._lock, self._connection:
            for sql, parameters in statements:
                self._connection.execute(sql, parameters)


class PostgresMaterialLibrary(_Library):
    def __init__(self, storage):
        self._pool = storage.pool

    def _execute(self, sql, parameters):
        with self._pool.connection() as connection:
            cursor = connection.execute(sql.replace("?", "%s"), parameters)
            rows = cursor.fetchall() if cursor.description else []
            return rows, cursor.rowcount

    def _execute_many(self, statements):
        with self._pool.connection() as connection:
            for sql, parameters in statements:
                connection.execute(sql.replace("?", "%s"), parameters)
