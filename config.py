from __future__ import annotations

"""
Project runtime configuration.

Edit this file once on each machine, then run:
  - Server PC (Arduino/USB):  python3 start_server.py
  - Sender PC (camera):      python3 start_sender.py
"""

# Server (Arduino/USB machine)
SERVER_PORT = 8000

# If auto-detection does not work, set explicit serial port here (example: "/dev/cu.usbserial-1440").
# Leave empty to enable auto-detection.
SERIAL_PORT = ""
SERIAL_BAUD = 9600
SERIAL_VID = "1A86"
SERIAL_PID = "7523"

# Sender (camera machine)
# IMPORTANT: set SERVER_URL to the *LAN IP* of the server machine, e.g. "http://192.168.1.10:8000"
SERVER_URL = "http://127.0.0.1:8000"
CAMERA_INDEX = 0

# Latency profile: "fast", "fast_no_ui" or "balanced"
SENDER_PROFILE = "fast"


