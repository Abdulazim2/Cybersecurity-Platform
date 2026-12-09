"""In-memory brute-force protection for the login endpoint.

Failed logins are counted per (client IP, login name) pair. After
``max_attempts`` failures inside ``window_seconds`` that pair is locked
until the window expires. A successful login clears the counter.

State lives in process memory: it is reset on restart and is not shared
between worker processes. For multi-worker deployments, replace this
with a shared store (for example Redis) behind the same interface.
"""

import threading
import time
from dataclasses import dataclass, field


@dataclass
class _AttemptRecord:
    failures: list[float] = field(default_factory=list)
    locked_until: float = 0.0


class LoginAttemptLimiter:
    # Hard cap on tracked keys so a flood of random names cannot
    # exhaust memory; expired entries are pruned first.
    MAX_TRACKED_KEYS = 10_000

    def __init__(self, max_attempts: int, window_seconds: int):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._records: dict[tuple[str, str], _AttemptRecord] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(client_ip: str, login_name: str) -> tuple[str, str]:
        return (client_ip or "unknown", login_name.strip().lower())

    def _prune(self, now: float) -> None:
        expired = [
            key for key, record in self._records.items()
            if record.locked_until <= now
            and all(now - t >= self.window_seconds for t in record.failures)
        ]

        for key in expired:
            del self._records[key]

    def retry_after(self, client_ip: str, login_name: str) -> int:
        """Seconds until the pair may try again; 0 when not locked."""
        now = time.monotonic()

        with self._lock:
            record = self._records.get(self._key(client_ip, login_name))

            if record is None or record.locked_until <= now:
                return 0

            return max(1, int(record.locked_until - now + 0.999))

    def register_failure(self, client_ip: str, login_name: str) -> None:
        now = time.monotonic()
        key = self._key(client_ip, login_name)

        with self._lock:
            if key not in self._records:
                if len(self._records) >= self.MAX_TRACKED_KEYS:
                    self._prune(now)

                if len(self._records) >= self.MAX_TRACKED_KEYS:
                    # Still full: drop the oldest entry.
                    self._records.pop(next(iter(self._records)))

                self._records[key] = _AttemptRecord()

            record = self._records[key]
            record.failures = [
                t for t in record.failures
                if now - t < self.window_seconds
            ]
            record.failures.append(now)

            if len(record.failures) >= self.max_attempts:
                record.locked_until = now + self.window_seconds
                record.failures.clear()

    def register_success(self, client_ip: str, login_name: str) -> None:
        with self._lock:
            self._records.pop(self._key(client_ip, login_name), None)

    def reset(self) -> None:
        with self._lock:
            self._records.clear()
