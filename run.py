from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ClientProfile:
    name: str
    args: list[str]


PROFILES: dict[str, ClientProfile] = {
    "balanced": ClientProfile(
        name="balanced",
        args=[
            "--width",
            "640",
            "--height",
            "480",
            "--model-complexity",
            "0",
            "--smoothing",
            "0.65",
            "--stable-factor",
            "0.6",
            "--threshold",
            "3",
            "--threshold-fast",
            "3",
        ],
    ),
    "fast": ClientProfile(
        name="fast",
        args=[
            "--no-ui",
            "--width",
            "640",
            "--height",
            "480",
            "--model-complexity",
            "0",
            "--smoothing",
            "0.8",
            "--stable-factor",
            "0.75",
            "--threshold",
            "2",
            "--threshold-fast",
            "2",
        ],
    ),
}


def wait_for_health(base_url: str, timeout_s: float) -> None:
    url = base_url.rstrip("/") + "/health"
    deadline = time.time() + timeout_s

    last_error: str | None = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=0.35) as resp:
                data = resp.read().decode("utf-8")
            payload = json.loads(data)
            if isinstance(payload, dict) and payload.get("ok") is True:
                return
            last_error = f"Unexpected health payload: {payload}"
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last_error = str(e)
        time.sleep(0.15)

    raise RuntimeError(f"Server did not become healthy in {timeout_s:.1f}s. Last error: {last_error}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run server + client with sane defaults.")
    parser.add_argument("--port", type=int, default=8000, help="Server port")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Server host (client connects to this)")
    parser.add_argument("--serial-port", type=str, default="", help="Override SERIAL_PORT (optional)")
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index")
    parser.add_argument("--profile", type=str, default="fast", choices=sorted(PROFILES.keys()), help="Client profile")
    parser.add_argument("--server-only", action="store_true", help="Start only server")
    parser.add_argument("--client-only", action="store_true", help="Start only client (assumes server already running)")
    parser.add_argument("--health-timeout", type=float, default=10.0, help="Seconds to wait for server /health")
    args = parser.parse_args()

    if args.server_only and args.client_only:
        raise SystemExit("Use only one of: --server-only / --client-only")

    repo_root = Path(__file__).resolve().parent
    server_py = repo_root / "src" / "server.py"
    client_py = repo_root / "src" / "send.py"

    base_url = f"http://{args.host}:{args.port}"

    env = os.environ.copy()
    env["PORT"] = str(args.port)
    if args.serial_port:
        env["SERIAL_PORT"] = args.serial_port

    server_proc: subprocess.Popen[str] | None = None

    def _terminate_server() -> None:
        nonlocal server_proc
        if server_proc is None:
            return
        if server_proc.poll() is not None:
            return
        try:
            if sys.platform == "win32":
                server_proc.terminate()
            else:
                server_proc.send_signal(signal.SIGINT)
        except Exception:
            try:
                server_proc.kill()
            except Exception:
                pass

    try:
        if not args.client_only:
            server_proc = subprocess.Popen(
                [sys.executable, str(server_py)],
                cwd=str(repo_root),
                env=env,
            )

        if args.server_only:
            server_proc.wait()
            return int(server_proc.returncode or 0)

        wait_for_health(base_url, timeout_s=float(args.health_timeout))

        profile = PROFILES[args.profile]
        client_args = [
            sys.executable,
            str(client_py),
            "--server",
            base_url,
            "--camera",
            str(args.camera),
            *profile.args,
        ]
        client_proc = subprocess.Popen(client_args, cwd=str(repo_root), env=env)
        return int(client_proc.wait() or 0)
    except KeyboardInterrupt:
        return 130
    finally:
        _terminate_server()
        if server_proc is not None:
            try:
                server_proc.wait(timeout=2.0)
            except Exception:
                try:
                    server_proc.kill()
                except Exception:
                    pass


if __name__ == "__main__":
    raise SystemExit(main())


