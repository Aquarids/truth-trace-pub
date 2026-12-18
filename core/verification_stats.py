from contextlib import contextmanager
from threading import Lock
from time import perf_counter


TOKEN_FIELDS = ("prompt_tokens", "completion_tokens", "total_tokens", "request_count")


class VerificationStats:
    def __init__(self, previous=None):
        previous = previous or {}
        self._started = perf_counter()
        self._prior_elapsed = previous.get("elapsed_ms", 0)
        self._stages = {name: dict(values) for name, values in previous.get("stages", {}).items()}
        self._lock = Lock()

    @contextmanager
    def measure(self, stage, llm=None):
        before = llm.usage_snapshot() if llm is not None else {}
        started = perf_counter()
        try:
            yield
        finally:
            elapsed = (perf_counter() - started) * 1000
            after = llm.usage_snapshot() if llm is not None else {}
            with self._lock:
                row = self._stages.setdefault(stage, {"duration_ms": 0, **dict.fromkeys(TOKEN_FIELDS, 0)})
                row["duration_ms"] += elapsed
                for field in TOKEN_FIELDS:
                    row[field] += after.get(field, 0) - before.get(field, 0)

    def snapshot(self):
        with self._lock:
            return {
                "elapsed_ms": round(self._prior_elapsed + (perf_counter() - self._started) * 1000, 2),
                "stages": {
                    name: {**row, "duration_ms": round(row["duration_ms"], 2)}
                    for name, row in self._stages.items()
                },
            }
