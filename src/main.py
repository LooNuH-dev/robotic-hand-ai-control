"""
Entry point kept for backward compatibility.
All hand-tracking / filtering / sending logic lives in `send.py`.
"""

from __future__ import annotations

from send import main


if __name__ == "__main__":
    main()