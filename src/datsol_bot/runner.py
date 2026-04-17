from __future__ import annotations

import time

from .client import DatsSolClient
from .config import load_settings
from .strategy.heuristic import decide_turn


def main() -> None:
    settings = load_settings()
    if not settings.token:
        raise RuntimeError("DATSOL_TOKEN is empty. Set token in .env or environment.")

    client = DatsSolClient(base_url=settings.base_url, token=settings.token)
    seen_turn = -1

    print("Bot started. Waiting for turns...")
    while True:
        try:
            arena = client.get_arena()
            if arena.turn_no == seen_turn:
                sleep_sec = min(settings.poll_interval_sec, max(0.05, arena.next_turn_in / 3))
                time.sleep(sleep_sec)
                continue
            seen_turn = arena.turn_no

            decision = decide_turn(arena)
            payload = decision.to_payload()
            if not payload:
                print(f"[turn={arena.turn_no}] skip: no legal action found")
                time.sleep(settings.poll_interval_sec)
                continue

            result = client.post_command(decision)
            print(f"[turn={arena.turn_no}] sent={payload} result={result}")
            # After sending action we can sleep close to the next turn boundary.
            time.sleep(max(settings.poll_interval_sec, arena.next_turn_in * 0.85))
        except Exception as exc:  # pylint: disable=broad-except
            print(f"Loop error: {exc}")
            time.sleep(1.0)


if __name__ == "__main__":
    main()
