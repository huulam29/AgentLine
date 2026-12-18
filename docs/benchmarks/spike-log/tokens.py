#!/usr/bin/env python3
"""Count tokens, model turns and tool calls from Claude Code transcripts, the same way for both
sides of the experiment.

Both agentline (each step runs `claude -p` in its own worktree) and the Claude Code run (one
session plus its subagents) leave JSONL transcripts under ~/.claude/projects/<folder slug>/.
Each assistant message carries the API's `usage`; streamed copies of one message share its id, so
messages are counted once per id.

Usage: tokens.py <slug-prefix> [<slug-prefix> ...]   (prints JSON)
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path.home() / ".claude" / "projects"
FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


def files_for(prefixes: list[str]) -> list[Path]:
    out = []
    for d in sorted(ROOT.iterdir()):
        if d.is_dir() and any(d.name.startswith(p) for p in prefixes):
            out += sorted(d.rglob("*.jsonl"))
    return out


def group_of(path: Path) -> str:
    """A transcript's group: the session folder for subagents, else the project folder."""
    if "subagents" in path.parts:
        return "subagent"
    return "main"


def count(paths: list[Path]) -> dict:
    seen: dict[str, dict] = {}
    groups: dict[str, str] = {}
    tools: dict[str, int] = defaultdict(int)
    tool_ids: set[str] = set()
    models: dict[str, int] = defaultdict(int)
    first = last = None
    for p in paths:
        g = f"{p.parent.name if 'subagents' not in p.parts else 'subagents'}:{group_of(p)}"
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            ts = rec.get("timestamp")
            if ts:
                first = ts if first is None or ts < first else first
                last = ts if last is None or ts > last else last
            msg = rec.get("message") or {}
            if rec.get("type") != "assistant" or not isinstance(msg, dict):
                continue
            mid = msg.get("id") or rec.get("uuid")
            usage = msg.get("usage") or {}
            if mid:
                seen[mid] = {k: int(usage.get(k) or 0) for k in FIELDS}
                groups[mid] = g
                if msg.get("model"):
                    models[msg["model"]] += 0
            for block in msg.get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    if block.get("id") in tool_ids:
                        continue
                    tool_ids.add(block.get("id"))
                    tools[block.get("name", "?")] += 1
            if mid and msg.get("model"):
                models[msg["model"]] = models.get(msg["model"], 0)
    totals = {k: sum(u[k] for u in seen.values()) for k in FIELDS}
    by_group: dict[str, dict] = defaultdict(lambda: {k: 0 for k in (*FIELDS, "turns")})
    for mid, u in seen.items():
        b = by_group[groups[mid]]
        b["turns"] += 1
        for k in FIELDS:
            b[k] += u[k]
    totals["all_input"] = (
        totals["input_tokens"]
        + totals["cache_creation_input_tokens"]
        + totals["cache_read_input_tokens"]
    )
    return {
        "transcripts": len(paths),
        "model_turns": len(seen),
        "tool_calls": sum(tools.values()),
        "tools": dict(sorted(tools.items(), key=lambda kv: -kv[1])),
        "models": sorted(models),
        "tokens": totals,
        "first": first,
        "last": last,
        "by_group": dict(by_group),
    }


if __name__ == "__main__":
    print(json.dumps(count(files_for(sys.argv[1:])), indent=2))
