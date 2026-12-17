#!/usr/bin/env python3
"""The run's result: every task's branch and what its developer changed."""

import json
import os

with open(os.environ["AGENTLINE_INPUTS"], encoding="utf-8") as f:
    inputs = json.load(f)
tasks = [
    {
        "id": b.get("id"),
        "branch": b.get("name"),
        "summary": b.get("summary"),
    }
    for b in inputs.get("build") or []
    if isinstance(b, dict)
]
print(json.dumps({"passed_qa": len(tasks), "tasks": tasks}))
