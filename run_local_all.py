from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path


def load_dotenv(path: Path) -> dict[str, str]:
    env_map: dict[str, str] = {}
    if not path.exists():
        return env_map
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env_map[key.strip()] = value.strip()
    return env_map


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run local DatsSol stack (simulator + bot + visualize).")
    parser.add_argument("--port", type=int, default=18080, help="Local simulator port.")
    parser.add_argument(
        "--no-visualizer",
        action="store_true",
        help="Run only simulator + bot.",
    )
    return parser.parse_args()


def spawn_process(args: list[str], env: dict[str, str]) -> subprocess.Popen:
    return subprocess.Popen(args, env=env)


def main() -> None:
    args = parse_args()
    root = Path(__file__).resolve().parent

    env = os.environ.copy()
    env.update(load_dotenv(root / ".env"))
    env["DATSOL_BASE_URL"] = f"http://127.0.0.1:{args.port}"
    env.setdefault("DATSOL_TOKEN", "local")

    py = sys.executable
    processes: list[subprocess.Popen] = []

    try:
        print(f"[launcher] starting simulator on :{args.port}")
        processes.append(
            spawn_process(
                [py, "-m", "src.datsol_bot.simulator.local_server", "--port", str(args.port)],
                env=env,
            )
        )

        time.sleep(0.6)
        print("[launcher] starting bot runner")
        processes.append(
            spawn_process([py, "-m", "src.datsol_bot.runner"], env=env)
        )

        if not args.no_visualizer:
            time.sleep(0.4)
            print("[launcher] starting visualizer")
            processes.append(
                spawn_process(
                    [
                        py,
                        "-m",
                        "src.datsol_bot.simulator.visualize",
                        "--url",
                        f"http://127.0.0.1:{args.port}",
                        "--token",
                        env.get("DATSOL_TOKEN", "local"),
                    ],
                    env=env,
                )
            )

        print("[launcher] all processes started. Press Ctrl+C to stop.")
        while True:
            time.sleep(1.0)
            for proc in processes:
                if proc.poll() is not None:
                    raise RuntimeError(f"Process exited early with code {proc.returncode}")
    except KeyboardInterrupt:
        print("\n[launcher] stopping...")
    finally:
        for proc in reversed(processes):
            if proc.poll() is None:
                proc.terminate()
        for proc in reversed(processes):
            if proc.poll() is None:
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
        print("[launcher] stopped.")


if __name__ == "__main__":
    main()
