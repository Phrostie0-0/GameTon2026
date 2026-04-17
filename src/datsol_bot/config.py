from __future__ import annotations

import os
from dataclasses import dataclass


def _load_dotenv(path: str = ".env") -> None:
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as file:
        for raw_line in file:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


@dataclass(slots=True)
class Settings:
    base_url: str
    token: str
    poll_interval_sec: float


def load_settings() -> Settings:
    _load_dotenv()
    return Settings(
        base_url=os.environ.get("DATSOL_BASE_URL", "https://games-test.datsteam.dev"),
        token=os.environ.get("DATSOL_TOKEN", ""),
        poll_interval_sec=float(os.environ.get("DATSOL_POLL_INTERVAL_SEC", "0.25")),
    )
