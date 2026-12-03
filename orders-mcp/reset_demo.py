"""Restore the orders server data to its known demo state.

Copies data/seed/*.json over data/*.json, clears the audit log and turns
the failure-simulation switch off. Run this before every demo take
(gate-by-gate plan, section 7: "Run reset_demo.py to restore all data
files to a known state").

Usage: python3 reset_demo.py
"""

import json
import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
SEED = DATA / "seed"

for seed_file in SEED.glob("*.json"):
    shutil.copyfile(seed_file, DATA / seed_file.name)
    print(f"reset {seed_file.name}")

(DATA / "audit_log.jsonl").write_text("", encoding="utf-8")
print("cleared audit_log.jsonl")

with open(DATA / "failure_mode.json", "w", encoding="utf-8") as f:
    json.dump({"get_payment": "off"}, f, indent=2)
print("failure_mode.json -> get_payment: off")
print("Done. Orders data is back to the known demo state.")
