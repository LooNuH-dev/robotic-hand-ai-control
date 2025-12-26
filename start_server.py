from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
from pathlib import Path

import config


def _local_ips() -> list[str]:
    ips: list[str] = []
    try:
        hostname = socket.gethostname()
        for family, _, _, _, sockaddr in socket.getaddrinfo(hostname, None):
            if family == socket.AF_INET:
                ip = sockaddr[0]
                if ip not in ips and not ip.startswith("127."):
                    ips.append(ip)
    except Exception:
        pass
    return ips


def main() -> int:
    parser = argparse.ArgumentParser(description="Start the Flask serial proxy server.")
    parser.add_argument("--port", type=int, default=config.SERVER_PORT, help="HTTP port")
    parser.add_argument("--serial-port", type=str, default=config.SERIAL_PORT, help="Override serial port")
    parser.add_argument("--baud", type=int, default=config.SERIAL_BAUD, help="Serial baud rate")
    parser.add_argument("--vid", type=str, default=config.SERIAL_VID, help="USB VID for auto-detect")
    parser.add_argument("--pid", type=str, default=config.SERIAL_PID, help="USB PID for auto-detect")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent
    server_py = repo_root / "src" / "server.py"

    env = os.environ.copy()
    env["PORT"] = os.getenv("PORT", str(args.port))
    env["SERIAL_BAUD"] = os.getenv("SERIAL_BAUD", str(args.baud))
    env["SERIAL_VID"] = os.getenv("SERIAL_VID", args.vid)
    env["SERIAL_PID"] = os.getenv("SERIAL_PID", args.pid)

    serial_port = os.getenv("SERIAL_PORT", args.serial_port)
    if serial_port:
        env["SERIAL_PORT"] = serial_port

    ips = _local_ips()
    if ips:
        print("Server will be reachable at:")
        for ip in ips:
            print(f"  - http://{ip}:{env['PORT']}")
    print(f"Health check: http://127.0.0.1:{env['PORT']}/health")

    return subprocess.call([sys.executable, str(server_py)], cwd=str(repo_root), env=env)


if __name__ == "__main__":
    raise SystemExit(main())


