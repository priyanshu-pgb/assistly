"""Restore the CRM server data to its known demo state.

Copies data/seed/*.json over data/*.json and clears the audit log.
Run this before every demo take.

Usage: python3 reset_demo.py
"""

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
print("Done. CRM data is back to the known demo state.")
