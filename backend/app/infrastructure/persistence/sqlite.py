"""Connection lifetime owned by composition, independent of any module."""

import sqlite3
import threading
from pathlib import Path


class SQLiteStorage:
    storage_name = "sqlite"

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path).expanduser().resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.connection = sqlite3.connect(self.database_path, check_same_thread=False, timeout=10)
        self.connection.row_factory = sqlite3.Row
        self._closed = False
        with self.lock, self.connection:
            self.connection.execute("PRAGMA journal_mode=WAL")
            self.connection.execute("PRAGMA foreign_keys=ON")

    def close(self) -> None:
        with self.lock:
            if not self._closed:
                self.connection.close()
                self._closed = True
