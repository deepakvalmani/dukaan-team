"""Send one test WhatsApp message through outbound.send.

Usage: python scripts/send_test.py +923001234567
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import outbound  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__.strip())
        return 2
    result = outbound.send(sys.argv[1], "Hello from Dukaan Team")
    print(result)
    return 0 if result.get("sent") else 1


if __name__ == "__main__":
    raise SystemExit(main())
