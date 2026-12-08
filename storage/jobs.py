"""Persistent SQLite-backed job tracking for scrub, verify, repair, backup, and restore."""

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


class JobStore:
    """Stores durable job records with IDs, progress, timestamps, results, and errors."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    job_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress REAL NOT NULL DEFAULT 0.0,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    result_json TEXT,
                    error TEXT
                )
                """
            )
            conn.commit()

    def create_job(self, job_type: str) -> str:
        job_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO jobs (job_id, job_type, status, progress, started_at) VALUES (?, ?, ?, ?, ?)",
                (job_id, job_type, "running", 0.0, now),
            )
            conn.commit()
        return job_id

    def update_progress(self, job_id: str, progress: float) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET progress = ? WHERE job_id = ?",
                (max(0.0, min(100.0, progress)), job_id),
            )
            conn.commit()

    def complete_job(self, job_id: str, result: Dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET status = ?, progress = 100.0, finished_at = ?, result_json = ? WHERE job_id = ?",
                ("completed", now, json.dumps(result), job_id),
            )
            conn.commit()

    def fail_job(self, job_id: str, error: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET status = ?, finished_at = ?, error = ? WHERE job_id = ?",
                ("failed", now, error, job_id),
            )
            conn.commit()

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT job_id, job_type, status, progress, started_at, finished_at, result_json, error FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
        if not row:
            return None
        return {
            "job_id": row[0],
            "job_type": row[1],
            "status": row[2],
            "progress": row[3],
            "started_at": row[4],
            "finished_at": row[5],
            "result": json.loads(row[6]) if row[6] else None,
            "error": row[7],
        }

    def list_jobs(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT job_id, job_type, status, progress, started_at, finished_at, result_json, error FROM jobs ORDER BY started_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "job_id": r[0],
                "job_type": r[1],
                "status": r[2],
                "progress": r[3],
                "started_at": r[4],
                "finished_at": r[5],
                "result": json.loads(r[6]) if r[6] else None,
                "error": r[7],
            }
            for r in rows
        ]
