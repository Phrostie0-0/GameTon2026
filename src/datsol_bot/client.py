from __future__ import annotations

import threading
import time
from typing import Any

import requests

from .models import ArenaState, TurnDecision


class DatsSolClient:
    def __init__(
        self,
        base_url: str,
        token: str,
        timeout_sec: float = 3.0,
        max_requests_per_sec: float = 3.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_sec = timeout_sec
        self._session = requests.Session()
        self._session.headers.update({"X-Auth-Token": token})
        self._rate_limiter = _RateLimiter(max_requests_per_sec=max_requests_per_sec)

    def get_arena(self) -> ArenaState:
        self._rate_limiter.wait_turn()
        response = self._session.get(f"{self._base_url}/api/arena", timeout=self._timeout_sec)
        response.raise_for_status()
        return ArenaState.from_dict(response.json())

    def post_command(self, decision: TurnDecision) -> dict[str, Any]:
        self._rate_limiter.wait_turn()
        payload = decision.to_payload()
        response = self._session.post(
            f"{self._base_url}/api/command",
            json=payload,
            timeout=self._timeout_sec,
        )
        response.raise_for_status()
        return response.json()

    def get_logs(self) -> Any:
        self._rate_limiter.wait_turn()
        response = self._session.get(f"{self._base_url}/api/logs", timeout=self._timeout_sec)
        response.raise_for_status()
        return response.json()


class _RateLimiter:
    def __init__(self, max_requests_per_sec: float) -> None:
        if max_requests_per_sec <= 0:
            raise ValueError("max_requests_per_sec must be positive")
        self._min_interval_sec = 1.0 / max_requests_per_sec
        self._lock = threading.Lock()
        self._next_allowed_ts = 0.0

    def wait_turn(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                if now >= self._next_allowed_ts:
                    self._next_allowed_ts = now + self._min_interval_sec
                    return
                sleep_sec = self._next_allowed_ts - now
            time.sleep(sleep_sec)
