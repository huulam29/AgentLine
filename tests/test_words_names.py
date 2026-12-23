"""Pipelines and steps by the names people gave them, in Problems and chat apps (phase 96)."""

from __future__ import annotations

from pathlib import Path

from agentline import App, SqliteLedger
from agentline.builtins import default_registry
from agentline.pipeline import build_pipeline, parse_spec
from agentline.words import run_problem_title, shown_name

SPEC = """\
version: 1
name: weekly-update
title: Kundenbrief
nodes:
  write: { type: action, uses: shell.run, title: "Brief schreiben", with: { cmd: ls } }
  check-it: { type: action, uses: shell.run, with: { cmd: ls } }
"""


def test_titles_win_over_names(tmp_path: Path) -> None:
    app = App(SqliteLedger(tmp_path / "l.db"))
    app.register_pipeline(build_pipeline(parse_spec(SPEC), default_registry()))
    assert shown_name(app, "weekly-update") == "Kundenbrief"
    assert shown_name(app, "weekly-update", "write") == "Brief schreiben"
    assert shown_name(app, "weekly-update", "check-it") == "Check it"
    assert shown_name(app, "gone-now") == "Gone now" and shown_name(app, "gone", "a") == "A"
    run = {"flow": "weekly-update", "status": "dead", "error": "write#1: Boom"}
    assert run_problem_title(run, app) == "Kundenbrief failed at step Brief schreiben"
    assert run_problem_title(run) == "Weekly update failed at step write"
