"""Plain words for what people read (phase 72): status words, pipeline titles and one-line
failure summaries, the same as the web's `web/src/lib/words.ts`. The engine's own values
(statuses, ids, errors in the ledger) stay as they are; these are for titles and messages only
(Problems, the CLI's problem list, chat apps).
"""

from __future__ import annotations

import re
from typing import Any

STATUS_WORDS = {
    "dead": "failed",
    "failed": "retrying",
    "needs-review": "needs you",
    "done": "done",
    "running": "running",
    "pending": "not started",
    "ready": "starting",
    "waiting": "waiting",
    "skipped": "skipped",
    "cancelled": "cancelled",
    "rejected": "rejected",
}

_ACRONYMS = {"pr", "eod", "ai", "api", "ci", "qa"}
_EXEC_KEY = re.compile(r"^\s*([A-Za-z0-9_.-]+)#\d+:\s*")
_EXC_PREFIX = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Failed|Failure)):\s*")
_ERRNO = re.compile(r"^\[Errno \d+\]\s*")
_NO_FILE = re.compile(r"No such file or directory:\s*'([^']+)'")


def status_word(status: str | None) -> str:
    """ "dead" -> "failed"; an unknown status with its dashes as spaces."""
    if not status:
        return "not started"
    return STATUS_WORDS.get(status, status.replace("-", " ").replace("_", " "))


def pipeline_title(name: str | None) -> str:
    """ "my-nightly-tests" -> "My nightly tests", "ticket-to-eod" -> "Ticket to EOD"."""
    if not name:
        return "A pipeline"
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    s = re.sub(r"[-_]+", " ", s).strip().lower()
    if not s:
        return name
    words = [w.upper() if w in _ACRONYMS else w for w in s.split(" ")]
    first = words[0]
    words[0] = first if first.isupper() else first[:1].upper() + first[1:]
    return " ".join(words)


def shown_name(app: Any, flow: str, node: str | None = None) -> str:
    """What people call a pipeline (or one of its steps): its `title:`, else its name in words."""
    try:
        spec = app.graph(flow).meta.get("spec")
    except Exception:  # a run of a pipeline that is gone
        spec = None
    if node is None:
        return (spec and spec.title) or pipeline_title(flow)
    step = spec.nodes.get(node) if spec else None
    return (step and step.title) or pipeline_title(node)


def failed_step(error: str | None) -> str | None:
    """The step a run's error names first ("tests#1: ..." -> "tests"), else None."""
    m = _EXEC_KEY.match(error or "")
    return m.group(1) if m else None


def _sentence(s: str) -> str:
    s = s.strip()
    if len(s) > 300:
        s = s[:297] + "…"
    s = s[:1].upper() + s[1:]
    return s if re.search(r"[.!?…]$", s) else s + "."


def plain_error(error: str | None) -> str:
    """An engine error as one plain sentence: the first line, without the step key, the
    exception class or an errno."""
    lines = [ln.strip() for ln in (error or "").splitlines()]
    line = next((ln for ln in lines if ln and not ln.startswith("Traceback")), "")
    if not line:
        return "Something went wrong."
    line = line.split("; ")[0]
    line = _EXEC_KEY.sub("", line)
    line = _EXC_PREFIX.sub("", line)
    line = _ERRNO.sub("", line)
    if m := _NO_FILE.search(line):
        return f"A folder or file the step needs doesn't exist on this computer: {m.group(1)}."
    return _sentence(line) if line else "Something went wrong."


def known_failure(error: str | None) -> dict[str, str] | None:
    """A run's error when its cause is plain (agentline.triage.classify_locally)."""
    from agentline.triage import classify_locally

    first = _EXEC_KEY.sub("", (error or "").split("; ")[0])
    return classify_locally(first) or classify_locally(error or "")


def failure_summary(error: str | None) -> str:
    """One plain line saying why a run failed: the local classification of configuration
    failures (agentline.triage.classify_locally) when it knows the cause, else the error in
    plain words."""
    known = known_failure(error)
    if known:
        return known["summary"]
    return plain_error(error)


def run_problem_title(run: dict[str, Any], app: Any = None) -> str:
    """ "Nightly tests failed at step Tests": a failed run's Problem title. With `app`, by the
    names people gave the pipeline and its steps."""
    name = pipeline_title(run.get("flow"))
    step = failed_step(run.get("error"))
    if app is not None and run.get("flow"):
        name = shown_name(app, run["flow"])
        step = shown_name(app, run["flow"], step) if step else None
    at = f" at step {step}" if step else ""
    if run.get("status") == "needs-review":
        return f"{name} needs your review{at}"
    return f"{name} {status_word(run.get('status'))}{at}"
