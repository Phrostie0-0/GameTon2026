from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any


@dataclass(slots=True)
class SimState:
    turn_no: int = 1
    size: list[int] = field(default_factory=lambda: [50, 50])
    action_range: int = 2
    signal_range: int = 3
    terraform_speed: int = 5
    build_speed: int = 5
    beaver_attack_range: int = 2
    beaver_damage: int = 15
    beaver_regen: int = 5
    points: int = 0
    player_name: str = "local-bot"
    plantations: list[dict[str, Any]] = field(
        default_factory=lambda: [
            {
                "id": "p0",
                "position": [10, 10],
                "isMain": True,
                "isIsolated": False,
                "immunityUntilTurn": 0,
                "hp": 50,
            }
        ]
    )
    enemy: list[dict[str, Any]] = field(default_factory=list)
    mountains: list[list[int]] = field(
        default_factory=lambda: [[15, 15], [15, 16], [16, 15], [16, 16], [32, 24], [4, 37]]
    )
    construction: list[dict[str, Any]] = field(default_factory=list)
    beavers: list[dict[str, Any]] = field(
        default_factory=lambda: [
            {"id": "b0", "position": [20, 20], "hp": 100},
            {"id": "b1", "position": [33, 11], "hp": 100},
        ]
    )
    cells: list[dict[str, Any]] = field(default_factory=list)
    logs: list[dict[str, Any]] = field(default_factory=list)
    _id_counter: int = 1
    upgrades: dict[str, Any] = field(
        default_factory=lambda: {
            "points": 0,
            "intervalTurns": 30,
            "turnsUntilPoints": 30,
            "maxPoints": 15,
            "tiers": [
                {"name": "repair_power", "current": 0, "max": 3},
                {"name": "max_hp", "current": 0, "max": 5},
                {"name": "settlement_limit", "current": 0, "max": 10},
                {"name": "signal_range", "current": 0, "max": 10},
                {"name": "vision_range", "current": 0, "max": 5},
                {"name": "decay_mitigation", "current": 0, "max": 3},
                {"name": "earthquake_mitigation", "current": 0, "max": 3},
                {"name": "beaver_damage_mitigation", "current": 0, "max": 5},
            ],
        }
    )

    def __post_init__(self) -> None:
        self._ensure_cells()

    def _ensure_cells(self) -> None:
        known = {tuple(c["position"]) for c in self.cells}
        for p in self.plantations:
            pos = tuple(p["position"])
            if pos not in known:
                self.cells.append(
                    {
                        "position": list(pos),
                        "terraformationProgress": 0,
                        "turnsUntilDegradation": 80,
                        "terraformedAtTurn": None,
                    }
                )
                known.add(pos)

    def _cell_ref(self, pos: list[int]) -> dict[str, Any]:
        for cell in self.cells:
            if cell["position"] == pos:
                return cell
        cell = {
            "position": list(pos),
            "terraformationProgress": 0,
            "turnsUntilDegradation": 80,
            "terraformedAtTurn": None,
        }
        self.cells.append(cell)
        return cell

    @staticmethod
    def _in_map(size: list[int], pos: list[int]) -> bool:
        return 0 <= pos[0] < size[0] and 0 <= pos[1] < size[1]

    @staticmethod
    def _chebyshev(a: list[int], b: list[int]) -> int:
        return max(abs(a[0] - b[0]), abs(a[1] - b[1]))

    def _is_occupied(self, pos: list[int]) -> bool:
        if pos in self.mountains:
            return True
        # Completed oasis cannot be immediately rebuilt on.
        cell = self._cell_ref(pos)
        if cell["terraformationProgress"] >= 100:
            return True
        for p in self.plantations:
            if p["position"] == pos:
                return True
        for c in self.construction:
            if c["position"] == pos:
                return True
        return False

    def _connected_positions(self) -> set[tuple[int, int]]:
        main = next((p for p in self.plantations if p["isMain"]), None)
        if main is None:
            return set()
        own = {tuple(p["position"]) for p in self.plantations}
        visited: set[tuple[int, int]] = set()
        queue: list[tuple[int, int]] = [tuple(main["position"])]
        while queue:
            x, y = queue.pop(0)
            if (x, y) in visited:
                continue
            visited.add((x, y))
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if (nx, ny) in own and (nx, ny) not in visited:
                    queue.append((nx, ny))
        return visited

    def _sync_isolation(self) -> set[tuple[int, int]]:
        connected = self._connected_positions()
        for p in self.plantations:
            p["isIsolated"] = tuple(p["position"]) not in connected
        return connected

    def _respawn_after_main_loss(self) -> None:
        # Match rule intent: losing main destroys entire network and applies score penalty.
        if any(p["isMain"] for p in self.plantations):
            return
        if self.points > 0:
            penalty = max(1, self.points // 20)  # 5%
            self.points = max(0, self.points - penalty)
            self.logs.append({"time": self.turn_no, "message": f"main lost: score penalty {penalty}"})
        spawn_x = 1 if random.random() < 0.5 else self.size[0] - 2
        spawn_y = 1 if random.random() < 0.5 else self.size[1] - 2
        self.plantations = [
            {
                "id": f"p{self._id_counter}",
                "position": [spawn_x, spawn_y],
                "isMain": True,
                "isIsolated": False,
                "immunityUntilTurn": self.turn_no + 3,
                "hp": 50,
            }
        ]
        self._id_counter += 1
        self.construction = []
        self.logs.append({"time": self.turn_no, "message": "respawned after main destruction"})

    def _apply_upgrade(self, upgrade_name: str) -> None:
        if not upgrade_name:
            return
        if self.upgrades["points"] <= 0:
            return
        for tier in self.upgrades["tiers"]:
            if tier["name"] != upgrade_name:
                continue
            if tier["current"] >= tier["max"]:
                return
            tier["current"] += 1
            self.upgrades["points"] -= 1
            self.logs.append({"time": self.turn_no, "message": f"upgrade applied: {upgrade_name}"})
            return

    def _apply_relocate(self, payload: dict[str, Any], connected: set[tuple[int, int]]) -> None:
        route = payload.get("relocateMain", [])
        if len(route) < 2:
            return
        src, dst = [list(route[0]), list(route[1])]
        main = next((p for p in self.plantations if p["isMain"]), None)
        target = next((p for p in self.plantations if p["position"] == dst), None)
        if main is None or target is None:
            return
        if main["position"] != src:
            return
        if self._chebyshev(src, dst) > 1:
            return
        if tuple(dst) not in connected:
            return
        main["isMain"] = False
        target["isMain"] = True
        self.logs.append({"time": self.turn_no, "message": f"main relocated to {dst}"})

    def _apply_commands(self, payload: dict[str, Any], connected: set[tuple[int, int]]) -> None:
        for action in payload.get("command", []):
            path = action.get("path", [])
            if len(path) < 3:
                continue
            actor, exit_point, target = [list(x) for x in path[:3]]
            actor_ref = next((p for p in self.plantations if p["position"] == actor), None)
            if actor_ref is None:
                continue
            if tuple(actor) not in connected:
                continue
            if tuple(exit_point) not in connected:
                continue
            if self._chebyshev(actor, exit_point) > self.signal_range:
                continue
            if self._chebyshev(exit_point, target) > self.action_range:
                continue
            # Repair own plantation.
            own_target = next((p for p in self.plantations if p["position"] == target), None)
            if own_target:
                if own_target["id"] != actor_ref["id"]:
                    own_target["hp"] = min(50, own_target["hp"] + self.build_speed)
                continue
            # Attack beaver.
            beaver = next((b for b in self.beavers if b["position"] == target), None)
            if beaver:
                beaver["hp"] -= self.build_speed
                if beaver["hp"] <= 0:
                    self.points += 10000
                    self.logs.append({"time": self.turn_no, "message": f"beaver lair destroyed at {target}"})
                    self.beavers = [b for b in self.beavers if b["id"] != beaver["id"]]
                continue
            # Build on empty tile.
            if not self._in_map(self.size, target):
                continue
            if self._is_occupied(target):
                continue
            construction = next((c for c in self.construction if c["position"] == target), None)
            if construction is None:
                construction = {"position": target, "progress": 0}
                self.construction.append(construction)
            construction["progress"] += self.build_speed

    def _process_construction(self) -> None:
        remained: list[dict[str, Any]] = []
        for c in self.construction:
            if c["progress"] >= 50:
                pid = f"p{self._id_counter}"
                self._id_counter += 1
                self.plantations.append(
                    {
                        "id": pid,
                        "position": list(c["position"]),
                        "isMain": False,
                        "isIsolated": False,
                        "immunityUntilTurn": self.turn_no + 3,
                        "hp": 50,
                    }
                )
                self.logs.append({"time": self.turn_no, "message": f"plantation built at {c['position']}"})
            else:
                remained.append(c)
        self.construction = remained

    def _process_terraform(self) -> None:
        vanished_ids: set[str] = set()
        for p in self.plantations:
            cell = self._cell_ref(p["position"])
            old = cell["terraformationProgress"]
            if old >= 100:
                continue
            cell["terraformationProgress"] = min(100, old + self.terraform_speed)
            delta = cell["terraformationProgress"] - old
            mult = 15 if (p["position"][0] % 7 == 0 and p["position"][1] % 7 == 0) else 10
            self.points += delta * mult
            if cell["terraformationProgress"] >= 100:
                cell["terraformedAtTurn"] = self.turn_no
                cell["turnsUntilDegradation"] = 80
                vanished_ids.add(p["id"])
        if vanished_ids:
            self.plantations = [p for p in self.plantations if p["id"] not in vanished_ids]
            for pid in vanished_ids:
                self.logs.append({"time": self.turn_no, "message": f"plantation {pid} disappeared after full terraformation"})

    def _process_cell_degradation(self) -> None:
        for cell in self.cells:
            if cell["terraformationProgress"] < 100:
                cell["terraformedAtTurn"] = None
                continue
            if cell["terraformedAtTurn"] is None:
                cell["terraformedAtTurn"] = self.turn_no
                cell["turnsUntilDegradation"] = 80
            elapsed = self.turn_no - cell["terraformedAtTurn"]
            if elapsed < 80:
                cell["turnsUntilDegradation"] = 80 - elapsed
                continue
            cell["terraformationProgress"] = max(0, cell["terraformationProgress"] - 10)
            cell["turnsUntilDegradation"] = 0
            if cell["terraformationProgress"] == 0:
                cell["terraformedAtTurn"] = None

    def _process_beavers(self) -> None:
        for beaver in self.beavers:
            beaver["hp"] = min(100, beaver["hp"] + self.beaver_regen)
        for p in self.plantations:
            incoming = 0
            for b in self.beavers:
                if self._chebyshev(p["position"], b["position"]) <= self.beaver_attack_range:
                    incoming += self.beaver_damage
            p["hp"] -= incoming
        destroyed = [p for p in self.plantations if p["hp"] <= 0]
        self.plantations = [p for p in self.plantations if p["hp"] > 0]
        for p in destroyed:
            self.logs.append({"time": self.turn_no, "message": f"plantation destroyed at {p['position']}"})

    def step(self, payload: dict[str, Any]) -> None:
        self._respawn_after_main_loss()
        connected = self._sync_isolation()
        self._apply_upgrade(payload.get("plantationUpgrade", ""))
        self._apply_relocate(payload, connected)
        connected = self._sync_isolation()
        self._apply_commands(payload, connected)
        self._process_construction()
        self._process_beavers()
        self._process_terraform()
        self._process_cell_degradation()
        self._ensure_cells()
        self._respawn_after_main_loss()
        self._sync_isolation()

        self.turn_no += 1
        self.upgrades["turnsUntilPoints"] -= 1
        if self.upgrades["turnsUntilPoints"] <= 0:
            self.upgrades["turnsUntilPoints"] = self.upgrades["intervalTurns"]
            self.upgrades["points"] = min(self.upgrades["maxPoints"], self.upgrades["points"] + 1)

        # Add a tiny random enemy movement for visualization dynamics.
        if not self.enemy:
            self.enemy = [{"id": "e0", "position": [40, 40], "hp": 50}]
        else:
            for e in self.enemy:
                e["position"][0] = max(0, min(self.size[0] - 1, e["position"][0] + random.choice([-1, 0, 1])))
                e["position"][1] = max(0, min(self.size[1] - 1, e["position"][1] + random.choice([-1, 0, 1])))

    def to_arena(self) -> dict[str, Any]:
        return {
            "turnNo": self.turn_no,
            "nextTurnIn": 1,
            "size": self.size,
            "actionRange": self.action_range,
            "signalRange": self.signal_range,
            "plantations": self.plantations,
            "enemy": self.enemy,
            "mountains": self.mountains,
            "cells": self.cells,
            "construction": self.construction,
            "beavers": self.beavers,
            "plantationUpgrades": self.upgrades,
            "meteoForecasts": [],
            "score": self.points,
        }


SIM = SimState()


class Handler(BaseHTTPRequestHandler):
    def _json(self, payload: Any, code: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format_: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/api/arena":
            self._json(SIM.to_arena())
            return
        if self.path == "/api/logs":
            self._json(SIM.logs[-200:])
            return
        self._json({"code": 404, "errors": ["not found"]}, code=404)

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/api/command":
            self._json({"code": 404, "errors": ["not found"]}, code=404)
            return
        content_length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
        payload = json.loads(raw)

        if not payload.get("command") and not payload.get("plantationUpgrade") and not payload.get("relocateMain"):
            self._json(
                {"code": 0, "errors": ["empty command: no plantation actions, no relocateMain, and no plantationUpgrade provided"]}
            )
            return

        SIM.step(payload)
        self._json({"code": 0, "errors": []})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run local DatsSol simulator server.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host")
    parser.add_argument("--port", type=int, default=18080, help="Bind port")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    host, port = args.host, args.port
    server = HTTPServer((host, port), Handler)
    print(f"Local DatsSol simulator started at http://{host}:{port}")
    print("Endpoints: GET /api/arena, GET /api/logs, POST /api/command")
    server.serve_forever()


if __name__ == "__main__":
    main()
