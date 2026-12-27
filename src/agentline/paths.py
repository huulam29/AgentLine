"""The data folder: the one place that knows where it is and what it holds.

`home()` is `$AGENTLINE_HOME` (with `~` expanded), else `~/.agentline`. The Mac app sets
`AGENTLINE_HOME` to `~/Library/Application Support/agentline` (or to its own
`AGENTLINE_APP_SUPPORT_OVERRIDE`, which only the app reads), plus `AGENTLINE_DB` and
`AGENTLINE_CONFIG` inside it. The environment is read on every call, never at import time, so
a test (or the Mac app's restart) that changes `AGENTLINE_HOME` is seen at once.

No other module reads `AGENTLINE_HOME` (`tests/test_paths.py` checks it). Everything that lives
in the data folder has a name here; `LAYOUT` lists it for people and for `agentline backup`.

    agentline.db                  the SQLite ledger (default; `--db` / $AGENTLINE_DB elsewhere)
    agentline.toml                settings in the Mac app's layout ($AGENTLINE_CONFIG)
    secrets.env                   keys (0600; never backed up unless asked)
    people.json                   named people and their token hashes
    setup.json                    first-run choices (the Chat's harness and model)
    budget.json                   monthly budget
    chat-instructions.md          the Chat's instructions (+ .upgrades.json)
    about-you.md                  what every AI step should know about the person
    chatlink.json, chatlink-<platform>.json   chat app links
    engine.lock, engine.run.json  the running engine's lock and run marker
    app.lock, engine.log          the Mac app's instance lock and engine log
    assistant/                    conversations/, attachments/, transcripts/, workspace/, vision/
    artifacts/                    content-addressed artifacts
    incidents/, issues/, triage/, reviews/   problem reports, issues, triage and review records
    telemetry/state.json          OTLP export state
    skills/                       fetched skill sources
    state/                        jira_poll.json, schedules.json, folders.json, harnesses-v44.done
    mirrors/, worktrees/, probes/ git mirrors, run checkouts, probe clones (rebuildable)
    files/                        what pipelines save with file.save (not backed up)
    restore-pending/              a backup staged by the GUI, restored at the next engine start
    restore-result.json           how the last staged restore went (shown once in the GUI)
"""

from __future__ import annotations

import os
from pathlib import Path

HOME_ENV = "AGENTLINE_HOME"
DEFAULT_DIRNAME = ".agentline"

LEDGER = "agentline.db"
CONFIG = "agentline.toml"
SECRETS = "secrets.env"
PEOPLE = "people.json"
SETUP = "setup.json"
BUDGET = "budget.json"
CHAT_INSTRUCTIONS = "chat-instructions.md"
ABOUT_YOU = "about-you.md"
CHATLINK = "chatlink.json"
ENGINE_LOCK = "engine.lock"
RUN_MARKER = "engine.run.json"
APP_LOCK = "app.lock"
ENGINE_LOG = "engine.log"
RESTORE_PENDING = "restore-pending"
RESTORE_RESULT = "restore-result.json"

ASSISTANT = "assistant"
ARTIFACTS = "artifacts"
INCIDENTS = "incidents"
ISSUES = "issues"
TRIAGE = "triage"
REVIEWS = "reviews"
TELEMETRY = "telemetry"
SKILLS = "skills"
STATE = "state"
MIRRORS = "mirrors"
WORKTREES = "worktrees"
PROBES = "probes"
PIPELINES = "pipelines"
FILES = "files"
DELETED = "deleted"

# What is in the data folder, and whether a backup takes it. Rebuildable or per-process
# entries (git mirrors, checkouts, locks, the run marker) are left out of backups.
LAYOUT: dict[str, tuple[str, bool]] = {
    LEDGER: ("SQLite ledger (copied with the sqlite backup API)", True),
    CONFIG: ("settings, when kept in the data folder (Mac app, `serve` by default)", True),
    FILES: ("files that pipelines saved (file.save without a folder)", False),
    PIPELINES: ("pipelines, when kept in the data folder (`serve` by default)", True),
    SECRETS: ("API keys and tokens (only with --include-secrets)", False),
    PEOPLE: ("named people and token hashes", True),
    SETUP: ("first-run choices", True),
    BUDGET: ("monthly budget", True),
    CHAT_INSTRUCTIONS: ("the Chat's instructions", True),
    ABOUT_YOU: ("what every AI step should know about you", True),
    CHATLINK: ("chat app links (also chatlink-<platform>.json)", True),
    ASSISTANT: ("Chat conversations, attachments, transcripts, workspace", True),
    ARTIFACTS: ("run artifacts", True),
    INCIDENTS: ("crash and failure reports", True),
    ISSUES: ("Problems issues", True),
    TRIAGE: ("failure triage records", True),
    REVIEWS: ("run reviews and adoptions", True),
    TELEMETRY: ("telemetry export state", True),
    SKILLS: ("fetched skill sources", True),
    STATE: ("small state files (Jira poll start, schedules, migrations)", True),
    MIRRORS: ("git mirrors (rebuilt on demand)", False),
    WORKTREES: ("run checkouts (rebuilt on demand)", False),
    PROBES: ("probe clones (temporary)", False),
    ENGINE_LOCK: ("the running engine's lock", False),
    RUN_MARKER: ("the running engine's run marker", False),
    APP_LOCK: ("the Mac app's instance lock", False),
    ENGINE_LOG: ("the Mac app's engine log", True),
    RESTORE_PENDING: ("a backup waiting to be restored at the next start", False),
    RESTORE_RESULT: ("how the last restore from the GUI went", False),
}


def home() -> Path:
    """The data folder: `$AGENTLINE_HOME`, else `~/.agentline`. Read on every call."""
    raw = os.environ.get(HOME_ENV)
    return Path(raw).expanduser() if raw else Path.home() / DEFAULT_DIRNAME


def home_from_env() -> bool:
    """True when `$AGENTLINE_HOME` is set (not the built-in default)."""
    return bool(os.environ.get(HOME_ENV))


# -- files ------------------------------------------------------------------------------------
def ledger_file() -> Path:
    return home() / LEDGER


def config_file() -> Path:
    return home() / CONFIG


def pipelines_dir() -> Path:
    return home() / PIPELINES


def secrets_file() -> Path:
    return home() / SECRETS


def people_file() -> Path:
    return home() / PEOPLE


def setup_file() -> Path:
    return home() / SETUP


def budget_file() -> Path:
    return home() / BUDGET


def chat_instructions_file() -> Path:
    return home() / CHAT_INSTRUCTIONS


def about_you_file() -> Path:
    return home() / ABOUT_YOU


def chatlink_file(platform: str = "telegram") -> Path:
    """Telegram keeps `chatlink.json` (the shared notify settings live there too); every other
    platform has `chatlink-<platform>.json`."""
    return home() / (CHATLINK if platform == "telegram" else f"chatlink-{platform}.json")


def engine_lock_file() -> Path:
    return home() / ENGINE_LOCK


def run_marker_file() -> Path:
    return home() / RUN_MARKER


def feedback_pending_file() -> Path:
    return reviews_dir() / "feedback-pending.json"


def telemetry_state_file() -> Path:
    return home() / TELEMETRY / "state.json"


def jira_poll_state_file() -> Path:
    return state_dir() / "jira_poll.json"


def schedule_state_file() -> Path:
    return state_dir() / "schedules.json"


def folder_state_file() -> Path:
    return state_dir() / "folders.json"


def harness_migration_marker() -> Path:
    return state_dir() / "harnesses-v44.done"


# -- folders ----------------------------------------------------------------------------------
def assistant_dir() -> Path:
    return home() / ASSISTANT


def conversations_dir() -> Path:
    return assistant_dir() / "conversations"


def attachments_dir() -> Path:
    return assistant_dir() / "attachments"


def transcripts_dir() -> Path:
    return assistant_dir() / "transcripts"


def artifacts_dir() -> Path:
    return home() / ARTIFACTS


def incidents_dir() -> Path:
    return home() / INCIDENTS


def issues_dir() -> Path:
    return home() / ISSUES


def triage_dir() -> Path:
    return home() / TRIAGE


def reviews_dir() -> Path:
    return home() / REVIEWS


def skills_dir() -> Path:
    return home() / SKILLS


def state_dir() -> Path:
    return home() / STATE


def mirrors_dir() -> Path:
    return home() / MIRRORS


def worktrees_dir() -> Path:
    return home() / WORKTREES


def files_dir() -> Path:
    return home() / FILES


def deleted_dir() -> Path:
    """Deleted pipelines, until someone deletes them for good (agentline.trash)."""
    return home() / DELETED


def probes_dir() -> Path:
    return home() / PROBES
