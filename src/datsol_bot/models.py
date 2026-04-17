from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


Coord = list[int]


@dataclass(slots=True)
class Plantation:
    id: str
    position: Coord
    is_main: bool
    is_isolated: bool
    immunity_until_turn: int
    hp: int

    @staticmethod
    def from_dict(payload: dict[str, Any]) -> "Plantation":
        return Plantation(
            id=str(payload["id"]),
            position=list(payload["position"]),
            is_main=bool(payload.get("isMain", False)),
            is_isolated=bool(payload.get("isIsolated", False)),
            immunity_until_turn=int(payload.get("immunityUntilTurn", -1)),
            hp=int(payload.get("hp", 0)),
        )


@dataclass(slots=True)
class UpgradeTier:
    name: str
    current: int
    max: int

    @staticmethod
    def from_dict(payload: dict[str, Any]) -> "UpgradeTier":
        return UpgradeTier(
            name=str(payload["name"]),
            current=int(payload.get("current", 0)),
            max=int(payload.get("max", 0)),
        )


@dataclass(slots=True)
class UpgradeState:
    points: int = 0
    tiers: list[UpgradeTier] = field(default_factory=list)

    @staticmethod
    def from_dict(payload: dict[str, Any]) -> "UpgradeState":
        return UpgradeState(
            points=int(payload.get("points", 0)),
            tiers=[UpgradeTier.from_dict(t) for t in payload.get("tiers", [])],
        )


@dataclass(slots=True)
class ArenaState:
    turn_no: int
    next_turn_in: float
    size: Coord
    action_range: int
    signal_range: int
    plantations: list[Plantation]
    enemy: list[dict[str, Any]]
    mountains: list[Coord]
    cells: list[dict[str, Any]]
    construction: list[dict[str, Any]]
    beavers: list[dict[str, Any]]
    upgrades: UpgradeState
    score: int = 0

    @staticmethod
    def from_dict(payload: dict[str, Any]) -> "ArenaState":
        return ArenaState(
            turn_no=int(payload.get("turnNo", 0)),
            next_turn_in=float(payload.get("nextTurnIn", 1.0)),
            size=list(payload.get("size", [0, 0])),
            action_range=int(payload.get("actionRange", 2)),
            signal_range=int(payload.get("signalRange", 3)),
            plantations=[Plantation.from_dict(p) for p in payload.get("plantations", [])],
            enemy=list(payload.get("enemy", [])),
            mountains=[list(m) for m in payload.get("mountains", [])],
            cells=list(payload.get("cells", [])),
            construction=list(payload.get("construction", [])),
            beavers=list(payload.get("beavers", [])),
            upgrades=UpgradeState.from_dict(payload.get("plantationUpgrades", {})),
            score=int(payload.get("score", 0)),
        )


@dataclass(slots=True)
class TurnDecision:
    command: list[dict[str, Any]] = field(default_factory=list)
    plantation_upgrade: str = ""
    relocate_main: list[Coord] = field(default_factory=list)

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if self.command:
            payload["command"] = self.command
        if self.plantation_upgrade:
            payload["plantationUpgrade"] = self.plantation_upgrade
        if self.relocate_main:
            payload["relocateMain"] = self.relocate_main
        return payload
