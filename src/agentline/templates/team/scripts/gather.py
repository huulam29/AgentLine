#!/usr/bin/env python3
"""Join the QA verdicts: CHANGES when any task was sent back, with its findings by task id.
`changes` is what the build and QA steps' `rerun:` reads: only those tasks are redone."""

import json
import os

with open(os.environ["AGENTLINE_INPUTS"], encoding="utf-8") as f:
    inputs = json.load(f)
verdicts, changes = {}, {}
for r in inputs.get("qa") or []:
    r = r or {}
    tid = str(r.get("id", "?"))
    verdict = str(r.get("verdict", "")).upper()
    verdicts[tid] = verdict
    if verdict != "PASS":
        changes[tid] = r.get("findings") or ["QA gave no verdict"]
result = "CHANGES" if changes else "PASS"
print(json.dumps({"result": result, "verdicts": verdicts, "changes": changes}))
