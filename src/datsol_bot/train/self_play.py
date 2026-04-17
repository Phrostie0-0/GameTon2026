from __future__ import annotations

from dataclasses import dataclass

from ..models import ArenaState
from ..strategy.heuristic import decide_turn


@dataclass(slots=True)
class TrainingSample:
    turn_no: int
    actions_count: int
    used_upgrade: bool


def collect_sample(arena_payload: dict) -> TrainingSample:
    arena = ArenaState.from_dict(arena_payload)
    decision = decide_turn(arena)
    return TrainingSample(
        turn_no=arena.turn_no,
        actions_count=len(decision.command),
        used_upgrade=bool(decision.plantation_upgrade),
    )
