import json
import logging
import os
import sqlite3
from concurrent.futures import CancelledError, ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from uuid import uuid4


LOGGER = logging.getLogger(__name__)
RETRYABLE = {"failed", "interrupted", "cancelled"}
TERMINAL = {"done", "rejected", *RETRYABLE}


class JobStore:
    def __init__(self, workers, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = Lock()
        self._executor = ThreadPoolExecutor(max_workers=workers)
        with self._db:
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    attempt INTEGER NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS events_job_attempt ON events (job_id, attempt, seq);
            """)
            self._interrupt_active()

    def submit(self, claim, claim_id, worker):
        job_id = str(uuid4())
        job = {
            "job_id": job_id, "claim": claim, "claim_id": claim_id or job_id, "attempt": 1,
            "status": "queued", "result": None, "error": None, "checkpoint": None,
        }
        with self._lock:
            with self._db:
                self._save(job)
            self._executor.submit(self._run, job_id, 1, worker)
            return self._public(job)

    def get(self, job_id):
        with self._lock:
            job = self._load(job_id)
            return self._public(job) if job else None

    def recent(self, limit):
        with self._lock:
            rows = self._db.execute(
                "SELECT data FROM jobs ORDER BY rowid DESC LIMIT ?", (limit,),
            )
            return [
                {field: job[field] for field in ("job_id", "claim", "status", "attempt")}
                for (data,) in rows for job in (json.loads(data),)
            ]

    def retry(self, job_id, worker):
        with self._lock:
            job = self._load(job_id)
            if not job or job["status"] not in RETRYABLE:
                return self._public(job) if job else None
            attempt = job["attempt"] + 1
            job.update(attempt=attempt, status="queued", result=None, error=None)
            with self._db:
                self._save(job)
            self._executor.submit(self._run, job_id, attempt, worker)
            return self._public(job)

    def cancel(self, job_id):
        with self._lock, self._db:
            job = self._load(job_id)
            if job and job["status"] not in TERMINAL:
                self._finish(job, "cancelled")
            return self._public(job) if job else None

    def events(self, job_id, attempt, offset):
        with self._lock:
            job = self._load(job_id)
            if job["attempt"] != attempt:
                return [], True
            rows = self._db.execute(
                "SELECT seq, payload FROM events WHERE job_id=? AND attempt=? AND seq>? ORDER BY seq",
                (job_id, attempt, offset),
            )
            return [(seq, data) for seq, data in rows], job["status"] in TERMINAL

    def close(self):
        with self._lock, self._db:
            self._interrupt_active()
        self._executor.shutdown(cancel_futures=True)
        self._db.close()

    def _public(self, job):
        checkpoint = job["checkpoint"] or {}
        result = {key: value for key, value in job.items() if key != "checkpoint"}
        result["can_retry"] = job["status"] in RETRYABLE
        result["checkpoint_stage"] = checkpoint.get("stage")
        result["checkpoint_graph"] = checkpoint.get("graph")
        result["checkpoint_statistics"] = checkpoint.get("statistics")
        return result

    def _load(self, job_id):
        row = self._db.execute("SELECT data FROM jobs WHERE id=?", (job_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def _save(self, job):
        self._db.execute(
            "INSERT INTO jobs (id, data) VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
            (job["job_id"], json.dumps(job, ensure_ascii=False)),
        )

    def _event(self, job, kind, payload):
        self._db.execute(
            "INSERT INTO events (job_id, attempt, payload) VALUES (?, ?, ?)",
            (job["job_id"], job["attempt"], json.dumps({"type": kind, "data": payload}, ensure_ascii=False)),
        )

    def _active(self, job_id, attempt):
        job = self._load(job_id)
        if job["attempt"] != attempt or job["status"] != "running":
            raise CancelledError
        return job

    def _emit(self, job_id, attempt, kind, payload):
        with self._lock, self._db:
            self._event(self._active(job_id, attempt), kind, payload)

    def _checkpoint(self, job_id, attempt, checkpoint):
        with self._lock, self._db:
            job = self._active(job_id, attempt)
            job["checkpoint"] = checkpoint
            self._save(job)

    def _finish(self, job, status, **fields):
        job.update(status=status, **fields)
        if status in {"done", "rejected"}:
            job["checkpoint"] = None
        self._save(job)
        self._event(job, "finished", {"status": status})

    def _interrupt_active(self):
        rows = list(self._db.execute(
            "SELECT data FROM jobs WHERE json_extract(data, '$.status') IN ('queued', 'running')"
        ))
        for (data,) in rows:
            self._finish(json.loads(data), "interrupted", error="Verification stopped when the service restarted.")

    def _run(self, job_id, attempt, worker):
        with self._lock, self._db:
            job = self._load(job_id)
            if job["attempt"] != attempt or job["status"] != "queued":
                return
            job["status"] = "running"
            self._save(job)
        try:
            result = worker(
                job["claim"],
                claim_id=job["claim_id"],
                event_sink=lambda kind, data: self._emit(job_id, attempt, kind, data),
                checkpoint=job["checkpoint"],
                checkpoint_sink=lambda checkpoint: self._checkpoint(job_id, attempt, checkpoint),
            )
        except CancelledError:
            return
        except Exception as error:
            LOGGER.exception("Verification failed for %s", job_id)
            status, fields = "failed", {"error": str(error)}
        else:
            status = "rejected" if result.get("verifiable") is False else "done"
            fields = {"result": result}
        with self._lock, self._db:
            try:
                self._finish(self._active(job_id, attempt), status, **fields)
            except CancelledError:
                return
