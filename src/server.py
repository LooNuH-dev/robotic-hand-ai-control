from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from flask import Flask, jsonify, request

try:
    import serial
    from serial.tools import list_ports
except Exception as e:  # pragma: no cover
    raise RuntimeError(
        "Failed to import pyserial. Please run: pip install -r requirements.txt"
    ) from e


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _clamp_int(value: Any, low: int, high: int) -> int:
    try:
        iv = int(value)
    except Exception as e:
        raise ValueError("Value must be an integer") from e
    return max(low, min(high, iv))


@dataclass
class SerialStatus:
    connected: bool
    port: str | None
    baud_rate: int


class SerialManager:
    DEFAULT_VID = "1A86"
    DEFAULT_PID = "7523"

    def __init__(self, baud_rate: int = 9600, vid: str = DEFAULT_VID, pid: str = DEFAULT_PID):
        self._baud_rate = baud_rate
        self._vid = vid.upper()
        self._pid = pid.upper()

        self._lock = threading.Lock()
        self._serial: serial.Serial | None = None
        self._port: str | None = None

        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._connect_loop, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1.0)
        with self._lock:
            if self._serial is not None:
                try:
                    self._serial.close()
                except Exception:
                    pass
                self._serial = None
                self._port = None

    def status(self) -> SerialStatus:
        with self._lock:
            return SerialStatus(connected=self._serial is not None, port=self._port, baud_rate=self._baud_rate)

    def write(self, payload: bytes) -> None:
        with self._lock:
            if self._serial is None:
                raise RuntimeError("Device not connected")
            try:
                self._serial.write(payload)
                self._serial.flush()
            except Exception:
                try:
                    self._serial.close()
                except Exception:
                    pass
                self._serial = None
                self._port = None
                raise

    def _list_ports(self) -> list[Any]:
        return list(list_ports.comports())

    def _pick_port(self) -> str | None:
        forced = os.getenv("SERIAL_PORT")
        if forced:
            return forced

        ports = self._list_ports()
        if not ports:
            return None

        vidpid = f"{self._vid}:{self._pid}"
        for p in ports:
            if vidpid in (p.hwid or "").upper():
                return p.device

        arduino_keywords = ("arduino", "ch340", "cp210", "ftdi", "usb serial", "usb-serial")
        candidates: list[str] = []
        for p in ports:
            desc = f"{p.description or ''} {getattr(p, 'manufacturer', '') or ''}".lower()
            if any(k in desc for k in arduino_keywords):
                candidates.append(p.device)

        if len(candidates) == 1:
            return candidates[0]

        if len(ports) == 1:
            return ports[0].device

        return None

    def _connect_loop(self) -> None:
        backoff_s = 0.5
        last_log_ts = 0.0

        while not self._stop.is_set():
            with self._lock:
                connected = self._serial is not None

            if connected:
                time.sleep(0.5)
                continue

            port = self._pick_port()
            if not port:
                now = time.time()
                if now - last_log_ts > 3.0:
                    last_log_ts = now
                    print(f"[{_now()}] Waiting for serial device...")
                time.sleep(min(backoff_s, 2.0))
                backoff_s = min(backoff_s * 1.3, 2.0)
                continue

            try:
                s = serial.Serial(port, self._baud_rate, timeout=1, write_timeout=1)
                time.sleep(2.0)
                with self._lock:
                    self._serial = s
                    self._port = port
                backoff_s = 0.5
                print(f"[{_now()}] Connected to {port} @ {self._baud_rate}")
            except Exception as e:
                print(f"[{_now()}] Failed to connect to {port}: {e}")
                time.sleep(min(backoff_s, 2.0))
                backoff_s = min(backoff_s * 1.5, 2.0)


app = Flask(__name__)
device = SerialManager(
    baud_rate=int(os.getenv("SERIAL_BAUD", "9600")),
    vid=os.getenv("SERIAL_VID", SerialManager.DEFAULT_VID),
    pid=os.getenv("SERIAL_PID", SerialManager.DEFAULT_PID),
)


@app.get("/health")
def health() -> Any:
    st = device.status()
    return jsonify({"ok": True, "serial": {"connected": st.connected, "port": st.port, "baud_rate": st.baud_rate}})


@app.post("/send_to_arduino")
def send_to_arduino() -> Any:
    """
    Backward compatible endpoint.
    Accepts:
      - JSON: {"pin": 2..6, "angle": 0..180}
      - raw body: b"PIN{pin}:ANGLE:{angle}\\n"
    """
    json_body = request.get_json(silent=True)
    if isinstance(json_body, dict) and "pin" in json_body and "angle" in json_body:
        pin = _clamp_int(json_body["pin"], 2, 6)
        angle = _clamp_int(json_body["angle"], 0, 180)
        payload = f"PIN{pin}:ANGLE:{angle}\n".encode("utf-8")
    else:
        payload = request.data or b""
        if not payload:
            return jsonify({"ok": False, "error": "Empty body"}), 400

    try:
        device.write(payload)
        return jsonify({"ok": True}), 200
    except RuntimeError as e:
        return jsonify({"ok": False, "error": str(e)}), 503
    except Exception as e:
        return jsonify({"ok": False, "error": f"Failed to write to serial: {e}"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")), threaded=True)
