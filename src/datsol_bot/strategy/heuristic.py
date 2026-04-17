from __future__ import annotations

from collections import deque
from typing import Iterable

from ..models import ArenaState, Coord, Plantation, TurnDecision, UpgradeTier


UPGRADE_PRIORITY = [
    "repair_power",
    "signal_range",
    "max_hp",
    "vision_range",
    "settlement_limit",
    "decay_mitigation",
    "earthquake_mitigation",
    "beaver_damage_mitigation",
]


def chebyshev(a: Coord, b: Coord) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def in_map(size: Coord, p: Coord) -> bool:
    return 0 <= p[0] < size[0] and 0 <= p[1] < size[1]


def manhattan(a: Coord, b: Coord) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def neighbors4(pos: Coord) -> list[Coord]:
    x, y = pos
    return [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]]


def pick_upgrade(tiers: Iterable[UpgradeTier]) -> str:
    by_name = {tier.name: tier for tier in tiers}
    for name in UPGRADE_PRIORITY:
        tier = by_name.get(name)
        if tier and tier.current < tier.max:
            return name
    return ""


def connected_positions(state: ArenaState) -> set[tuple[int, int]]:
    main = next((p for p in state.plantations if p.is_main), None)
    if main is None:
        return set()
    own = {tuple(p.position) for p in state.plantations}
    visited: set[tuple[int, int]] = set()
    queue: deque[tuple[int, int]] = deque([tuple(main.position)])
    while queue:
        pos = queue.popleft()
        if pos in visited:
            continue
        visited.add(pos)
        for nxt in neighbors4(list(pos)):
            t = (nxt[0], nxt[1])
            if t in own and t not in visited:
                queue.append(t)
    return visited


def choose_relocate_main(state: ArenaState, connected: set[tuple[int, int]]) -> list[Coord]:
    main = next((p for p in state.plantations if p.is_main), None)
    if main is None:
        return []

    progress_by_pos = {
        tuple(cell.get("position", [])): int(cell.get("terraformationProgress", 0))
        for cell in state.cells
    }
    main_progress = progress_by_pos.get(tuple(main.position), 0)
    beaver_near_main = any(chebyshev(main.position, b["position"]) <= 2 for b in state.beavers)

    # Emergency relocate if main is fragile or close to cell disappearance.
    if main_progress >= 85 or main.hp <= 20 or beaver_near_main:
        for n in neighbors4(main.position):
            t = tuple(n)
            if t not in connected:
                continue
            target = next((p for p in state.plantations if p.position == n), None)
            if target is None:
                continue
            target_progress = progress_by_pos.get(t, 0)
            if target_progress < 80 and target.hp > 20:
                return [main.position, n]

    # Relocate from almost finished cell to adjacent frontier plantation.
    frontier: list[Plantation] = []
    connected_pos = {tuple(p.position): p for p in state.plantations if tuple(p.position) in connected}
    for p in connected_pos.values():
        if p.is_main:
            continue
        for n in neighbors4(p.position):
            if in_map(state.size, n) and tuple(n) not in connected:
                frontier.append(p)
                break
    if not frontier:
        return []
    best = min(
        frontier,
        key=lambda p: (
            progress_by_pos.get(tuple(p.position), 0),
            manhattan(p.position, main.position),
            -p.hp,
        ),
    )
    if manhattan(best.position, main.position) == 1:
        return [main.position, best.position]
    return []


def should_buy_upgrade(state: ArenaState, planned_actions: int, emergency: bool) -> bool:
    if state.upgrades.points <= 0:
        return False
    if emergency:
        return False
    # Early game: prioritize survival and expansion, not upgrades.
    if state.turn_no < 90:
        return False
    if len(state.plantations) < 8:
        return False
    # If we are already busy executing many actions this turn, skip upgrade.
    if planned_actions >= 3:
        return False
    return True


def emergency_anchor_target(state: ArenaState, connected: set[tuple[int, int]]) -> Coord | None:
    main = next((p for p in state.plantations if p.is_main), None)
    if main is None:
        return None
    progress_by_pos = {
        tuple(cell.get("position", [])): int(cell.get("terraformationProgress", 0))
        for cell in state.cells
    }
    main_progress = progress_by_pos.get(tuple(main.position), 0)
    main_risky = main_progress >= 75 or main.hp <= 25
    if not main_risky:
        return None

    occupied = {tuple(p.position) for p in state.plantations}
    occupied.update(tuple(item.get("position", [])) for item in state.construction)
    blocked = occupied | {tuple(m) for m in state.mountains}
    existing_construction = {tuple(c.get("position", [])): int(c.get("progress", 0)) for c in state.construction}
    candidates: list[Coord] = []
    for n in neighbors4(main.position):
        t = tuple(n)
        if not in_map(state.size, n):
            continue
        if t in blocked and t not in existing_construction:
            continue
        candidates.append(n)
    if not candidates:
        return None
    return max(candidates, key=lambda pos: existing_construction.get(tuple(pos), 0))


def best_construction_target_near_network(
    state: ArenaState, connected: set[tuple[int, int]], builder: Plantation
) -> Coord | None:
    # If there is active construction near network, prefer finishing it instead of opening new sites.
    viable = []
    for c in state.construction:
        pos = list(c.get("position", []))
        if chebyshev(builder.position, pos) > state.action_range:
            continue
        if any(tuple(n) in connected for n in neighbors4(pos)):
            viable.append((int(c.get("progress", 0)), pos))
    if not viable:
        return None
    viable.sort(reverse=True)
    return viable[0][1]


def best_build_target(state: ArenaState, builder: Plantation, connected: set[tuple[int, int]]) -> Coord | None:
    occupied = {tuple(p.position) for p in state.plantations}
    occupied.update(tuple(item.get("position", [])) for item in state.construction)
    blocked = occupied | {tuple(m) for m in state.mountains}

    candidates: list[Coord] = []
    ar = state.action_range
    bx, by = builder.position
    for dx in range(-ar, ar + 1):
        for dy in range(-ar, ar + 1):
            target = [bx + dx, by + dy]
            if not in_map(state.size, target):
                continue
            if tuple(target) in blocked:
                continue
            # Strictly forbid disconnected growth: only orthogonally adjacent to connected chain.
            if not any(tuple(n) in connected for n in neighbors4(target)):
                continue
            candidates.append(target)

    if not candidates:
        return None

    def score(pos: Coord) -> tuple[int, int]:
        bonus = 1 if pos[0] % 7 == 0 and pos[1] % 7 == 0 else 0
        dist_enemy = min((chebyshev(pos, e["position"]) for e in state.enemy), default=999)
        return bonus, dist_enemy

    return max(candidates, key=score)


def decide_turn(state: ArenaState) -> TurnDecision:
    decision = TurnDecision()
    connected = connected_positions(state)
    own = [p for p in state.plantations if tuple(p.position) in connected]

    if not own:
        own = state.plantations[:]

    emergency_target = emergency_anchor_target(state, connected)
    emergency_mode = emergency_target is not None
    if own:
        weakest = sorted(own, key=lambda p: p.hp)
        workers = sorted(own, key=lambda p: p.hp, reverse=True)
        used_worker_ids: set[str] = set()
        # Multi-action: repair low HP plantations first.
        for target in weakest:
            if target.hp >= 35:
                break
            for worker in workers:
                if worker.id == target.id or worker.id in used_worker_ids:
                    continue
                if chebyshev(worker.position, target.position) <= state.action_range:
                    decision.command.append({"path": [worker.position, worker.position, target.position]})
                    used_worker_ids.add(worker.id)
                    break

        # Use remaining plantations for expansion.
        for worker in workers:
            if worker.id in used_worker_ids:
                continue
            target = emergency_target
            if target is None and not emergency_mode:
                target = best_construction_target_near_network(state, connected, worker)
            if target is None:
                target = best_build_target(state, worker, connected)
            if target is None:
                continue
            decision.command.append({"path": [worker.position, worker.position, target]})
            used_worker_ids.add(worker.id)
            if len(decision.command) >= 8 or emergency_mode:
                break

    decision.relocate_main = choose_relocate_main(state, connected)

    if should_buy_upgrade(state, planned_actions=len(decision.command), emergency=emergency_mode):
        decision.plantation_upgrade = pick_upgrade(state.upgrades.tiers)

    # Fallback: avoid empty payload when no action generated.
    if not decision.command and not decision.relocate_main and not decision.plantation_upgrade:
        upgrade = pick_upgrade(state.upgrades.tiers)
        if upgrade:
            decision.plantation_upgrade = upgrade
    return decision
