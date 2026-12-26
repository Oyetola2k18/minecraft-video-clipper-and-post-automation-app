"""SQLite persistence and backwards-compatible job loading."""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from minecraft_studio.core.models import Job


class Store:
    """Each checkpoint uses its own short SQLite transaction, including from the worker."""

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(exist_ok=True, parents=True)
        with closing(self.connect()) as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS queue (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL, payload TEXT NOT NULL, updated INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)
            conn.commit()

    def connect(self):
        return sqlite3.connect(self.path, timeout=8)

    def save(self, job: Job):
        data = json.dumps(asdict(job), ensure_ascii=False)
        with closing(self.connect()) as conn, conn:
            conn.execute(
                """INSERT INTO queue(id,source,payload,updated) VALUES(?,?,?,?)
              ON CONFLICT(id) DO UPDATE SET payload=excluded.payload, updated=excluded.updated""",
                (job.id, job.source, data, int(time.time())),
            )

    def load(self, history=False) -> list[Job]:
        with closing(self.connect()) as conn:
            jobs = [
                Job(**json.loads(row[0]))
                for row in conn.execute("SELECT payload FROM queue ORDER BY seq")
            ]
        for job in jobs:
            if job.status == "Working":
                job.status = "Paused"
        return [j for j in jobs if history or not j.archived]

    def get(self, key: str, default: str = "") -> str:
        with closing(self.connect()) as conn:
            row = conn.execute(
                "SELECT value FROM settings WHERE name=?", (key,)
            ).fetchone()
            return row[0] if row else default

    def set(self, key: str, value: str):
        with closing(self.connect()) as conn, conn:
            conn.execute(
                "INSERT OR REPLACE INTO settings(name,value) VALUES(?,?)", (key, value)
            )
