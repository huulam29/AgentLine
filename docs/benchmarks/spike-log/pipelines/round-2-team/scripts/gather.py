#!/usr/bin/env python3
"""Join the QA verdicts of every task: CHANGES when any task needs changes."""

import json
import os

with open(os.environ["AGENTLINE_INPUTS"], encoding="utf-8") as f:
    inputs = json.load(f)
verdicts, changes = {}, {}
for r in inputs.get("qa") or []:
    r = r or {}
    tid = str(r.get("id", "?"))
    v = str(r.get("verdict", "")).upper()
    verdicts[tid] = v
    if v != "PASS":
        changes[tid] = r.get("findings") or ["QA gave no verdict"]
print(
    json.dumps(
        {"result": "CHANGES" if changes else "PASS", "verdicts": verdicts, "changes": changes}
    )
)
