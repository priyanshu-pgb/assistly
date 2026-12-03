"""Failure-drill switch for the orders server (drills F3 and F9).

Writes data/failure_mode.json, which get_payment reads on every call:

  off     - normal behaviour
  error   - get_payment returns {"error": "simulated_failure", ...}
            (use this to rehearse F3-style recovery without killing
            the server; killing the server process also works)
  timeout - get_payment sleeps 12 seconds, so the agent's ~10 second
            tool timeout fires as a clean error (F9)

Usage:
  python3 scripts/set_failure_mode.py --mode error
  python3 scripts/set_failure_mode.py --mode off
"""

import argparse
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
MODE_FILE = BASE / "data" / "failure_mode.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["off", "error", "timeout"], required=True)
    parser.add_argument("--tool", default="get_payment")
    args = parser.parse_args()

    modes = {}
    if MODE_FILE.exists():
        modes = json.loads(MODE_FILE.read_text(encoding="utf-8"))
    modes[args.tool] = args.mode
    MODE_FILE.write_text(json.dumps(modes, indent=2), encoding="utf-8")
    print(f"{args.tool} failure mode -> {args.mode}")


if __name__ == "__main__":
    main()
