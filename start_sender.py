from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import config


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
    "fast_no_ui": ClientProfile(
        name="fast_no_ui",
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


def _wait_for_health(base_url: str, timeout_s: float) -> None:
    url = base_url.rstrip("/") + "/health"
    deadline = time.time() + timeout_s

    last_error: str | None = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=0.5) as resp:
                data = resp.read().decode("utf-8")
            payload = json.loads(data)
            if isinstance(payload, dict) and payload.get("ok") is True:
                return
            last_error = f"Unexpected health payload: {payload}"
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last_error = str(e)
        time.sleep(0.2)

    raise RuntimeError(f"Server is not reachable: {url}. Last error: {last_error}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Start the hand tracking sender (client).")
    parser.add_argument("--server", type=str, default=config.SERVER_URL, help="Server base URL (e.g. http://192.168.1.10:8000)")
    parser.add_argument("--host", type=str, default=os.getenv("SERVER_HOST", ""), help="Server host/IP (alternative to --server)")
    parser.add_argument("--port", type=int, default=int(os.getenv("SERVER_PORT", str(config.SERVER_PORT))), help="Server port (used with --host)")
    parser.add_argument("--camera", type=int, default=config.CAMERA_INDEX, help="OpenCV camera index")
    parser.add_argument("--profile", type=str, default=config.SENDER_PROFILE, choices=sorted(PROFILES.keys()), help="Latency profile")
    parser.add_argument("--health-timeout", type=float, default=10.0, help="Seconds to wait for server /health")
    args = parser.parse_args()

    server_url = os.getenv("SERVER_URL", args.server).strip()
    if server_url:
        base_url = server_url
    elif args.host:
        base_url = f"http://{args.host}:{args.port}"
    else:
        raise SystemExit("Set SERVER_URL in config.py (or provide --server / env SERVER_URL).")

    _wait_for_health(base_url, timeout_s=float(args.health_timeout))

    repo_root = Path(__file__).resolve().parent
    client_py = repo_root / "src" / "send.py"

    profile = PROFILES[args.profile]
    cmd = [
        sys.executable,
        str(client_py),
        "--server",
        base_url,
        "--camera",
        str(args.camera),
        *profile.args,
    ]
    os.execv(sys.executable, cmd)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


