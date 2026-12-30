"""Verify the previously correct new-first prefix separately."""
import json
from pathlib import Path

events = json.loads(Path(__file__).with_name("events.json").read_text(encoding="utf8"))
controls = [case for case in events["tests"] if case["order"] == ["NEW", "OLD"]]
if len(controls) != 3 or not all(all(row["ok"] for row in case["events"][:5]) for case in controls):
    raise SystemExit("new-first controls failed")
print("NEW before OLD through both completions: 3/3 passed")
