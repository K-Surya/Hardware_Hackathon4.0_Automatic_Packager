import asyncio, json, sqlite3
from pathlib import Path
from typing import Any

class Database:
    def __init__(self, path: Path):
        self.path = path
        self._lock = asyncio.Lock()
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn
    async def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        async with self._lock:
            await asyncio.to_thread(self._initialize)
    def _initialize(self) -> None:
        with self._connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript('''CREATE TABLE IF NOT EXISTS classifications (
              id INTEGER PRIMARY KEY, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
              event TEXT, sensor TEXT, component TEXT, category TEXT, condition TEXT, sku TEXT, cmd TEXT, confidence REAL, reason TEXT, decision TEXT,
              http_status INTEGER, latency_ms REAL, capture_ms REAL, inference_ms REAL, snapshot_file TEXT, error TEXT);
              CREATE TABLE IF NOT EXISTS commands (id INTEGER PRIMARY KEY, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
              action TEXT, duration_ms INTEGER, source TEXT, http_status INTEGER, response_json TEXT, error TEXT);
              CREATE TABLE IF NOT EXISTS alerts (id INTEGER PRIMARY KEY, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
              type TEXT, ultrasonic_cm REAL, message TEXT);''')
            columns = {row[1] for row in c.execute("PRAGMA table_info(classifications)")}
            for name in ("condition", "sku", "cmd"):
                if name not in columns:
                    c.execute(f"ALTER TABLE classifications ADD COLUMN {name} TEXT")
    async def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        async with self._lock:
            return await asyncio.to_thread(self._execute, sql, params)
    def _execute(self, sql: str, params: tuple[Any, ...]) -> int:
        with self._connect() as c:
            cur = c.execute(sql, params); return int(cur.lastrowid or 0)
    async def fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        async with self._lock:
            return await asyncio.to_thread(self._fetchall, sql, params)
    def _fetchall(self, sql: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
        with self._connect() as c: return [dict(r) for r in c.execute(sql, params).fetchall()]
    async def fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        rows = await self.fetchall(sql, params); return rows[0] if rows else None
