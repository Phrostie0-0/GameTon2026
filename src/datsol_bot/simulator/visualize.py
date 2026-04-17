from __future__ import annotations

import argparse
from collections import deque

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.patches import Rectangle

from ..client import DatsSolClient


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Live visualization for DatsSol arena.")
    parser.add_argument("--url", default="http://127.0.0.1:18080", help="Base URL for arena API")
    parser.add_argument("--token", default="local", help="Auth token")
    parser.add_argument("--interval-ms", type=int, default=500, help="Refresh interval in milliseconds")
    return parser.parse_args()


def connected_positions(arena) -> set[tuple[int, int]]:
    own = {tuple(p.position) for p in arena.plantations}
    main = next((p for p in arena.plantations if p.is_main), None)
    if main is None:
        return set()
    queue = deque([tuple(main.position)])
    visited: set[tuple[int, int]] = set()
    while queue:
        x, y = queue.popleft()
        if (x, y) in visited:
            continue
        visited.add((x, y))
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) in own and (nx, ny) not in visited:
                queue.append((nx, ny))
    return visited


def reachable_cells(arena, connected: set[tuple[int, int]]) -> set[tuple[int, int]]:
    blocked = {tuple(m) for m in arena.mountains}
    blocked.update(tuple(p.position) for p in arena.plantations)
    blocked.update(tuple(c["position"]) for c in arena.construction)
    reachable: set[tuple[int, int]] = set()
    for x, y in connected:
        for dx in range(-arena.action_range, arena.action_range + 1):
            for dy in range(-arena.action_range, arena.action_range + 1):
                tx, ty = x + dx, y + dy
                if tx < 0 or ty < 0 or tx >= arena.size[0] or ty >= arena.size[1]:
                    continue
                if (tx, ty) in blocked:
                    continue
                reachable.add((tx, ty))
    return reachable


def main() -> None:
    args = parse_args()
    client = DatsSolClient(base_url=args.url, token=args.token, max_requests_per_sec=3.0)

    fig, ax = plt.subplots(figsize=(8, 8))

    def frame(_: int) -> None:
        ax.clear()
        arena = client.get_arena()
        width, height = arena.size
        ax.set_xlim(0, width)
        ax.set_ylim(0, height)
        ax.set_aspect("equal")
        ax.set_title(f"turn={arena.turn_no} score={arena.score}")
        ax.set_xticks(range(0, width + 1))
        ax.set_yticks(range(0, height + 1))
        ax.grid(alpha=0.15, linewidth=0.4)
        ax.tick_params(labelbottom=False, labelleft=False, length=0)

        connected = connected_positions(arena)
        reachable = reachable_cells(arena, connected)
        for x, y in reachable:
            ax.add_patch(Rectangle((x, y), 1, 1, facecolor="#d8f5d0", edgecolor="none", alpha=0.35))

        if arena.mountains:
            xs, ys = zip(*arena.mountains)
            ax.scatter([x + 0.5 for x in xs], [y + 0.5 for y in ys], marker="s", s=25, color="gray", label="mountains")
        if arena.beavers:
            xs, ys = zip(*[b["position"] for b in arena.beavers])
            ax.scatter([x + 0.5 for x in xs], [y + 0.5 for y in ys], marker="X", s=90, color="brown", label="beavers")
        if arena.construction:
            xs, ys = zip(*[c["position"] for c in arena.construction])
            ax.scatter([x + 0.5 for x in xs], [y + 0.5 for y in ys], marker="D", s=40, color="orange", label="construction")
        if arena.enemy:
            xs, ys = zip(*[e["position"] for e in arena.enemy])
            ax.scatter([x + 0.5 for x in xs], [y + 0.5 for y in ys], marker="^", s=50, color="red", label="enemy")
        if arena.plantations:
            xs, ys = zip(*[p.position for p in arena.plantations])
            hp = [p.hp for p in arena.plantations]
            ax.scatter([x + 0.5 for x in xs], [y + 0.5 for y in ys], marker="o", s=65, c=hp, cmap="Greens", vmin=1, vmax=50, label="our")
            for p in arena.plantations:
                if p.is_main:
                    ax.text(p.position[0] + 0.35, p.position[1] + 0.35, "CU", fontsize=8, color="blue")
                if tuple(p.position) in connected:
                    ax.add_patch(Rectangle((p.position[0], p.position[1]), 1, 1, fill=False, edgecolor="#1d6f42", linewidth=1.0))
                else:
                    ax.add_patch(Rectangle((p.position[0], p.position[1]), 1, 1, fill=False, edgecolor="#b84545", linewidth=1.0))

        ax.legend(loc="upper right")

    anim = FuncAnimation(fig, frame, interval=args.interval_ms, cache_frame_data=False)
    plt.show()
    _ = anim


if __name__ == "__main__":
    main()
