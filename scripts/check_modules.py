"""Fail loudly (in the log, without stopping the run) when a measured edge run had a module unavailable.
    python scripts/check_modules.py        reads data/work/edge_runs.json
"""
import json
from pathlib import Path

runs = json.loads((Path(__file__).resolve().parents[1] / "data" / "work" / "edge_runs.json").read_text())
na = {f"{r['centre']}/{r['clip']}": {"unavailable": r["unavailable"], "errors": r.get("errors")} for r in runs if r.get("unavailable")}
print("MODULE_CHECK_FAILED", json.dumps(na)) if na else print("MODULE_CHECK_OK: every measured edge run had all modules")
