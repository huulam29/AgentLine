# ruff: noqa: E501 (one line per option reads best)
"""What each action is called and asks for, for the editor's forms (spec 019) and the Chat.

An action not listed here (a plugin's) still works: the editor shows its options as names and
values. `takes: "result"`: starts with the output of the step before. `kind`: text (one line), long (several lines), choice, yesno. Text may use `{{step.field}}`.
"""

from __future__ import annotations

from typing import Any


def _p(name: str, label: str, kind: str = "text", **more: Any) -> dict[str, Any]:
    return {"name": name, "label": label, "kind": kind, "required": False, **more}


CATALOG: dict[str, dict[str, Any]] = {
    "web.read": {
        "title": "Read a web page",
        "group": "Everyday",
        "help": "Gets the text of public pages or news feeds, for the next step to use.",
        "gives": ["title", "text", "items"],
        "params": [
            _p("url", "Web address", "long", required=True, placeholder="https://example.com/news",
               help="One per line for several. News feed (RSS) addresses work too."),
        ],
    },
    "file.save": {
        "title": "Save a file",
        "group": "Everyday",
        "help": "Saves a result on this computer.",
        "gives": ["path", "name"],
        "params": [
            _p("content", "What to save", "long", required=True, takes="result", help="Usually everything an earlier step made."),
            _p("name", "File name", required=True, placeholder="Weekly update.md",
               help="The ending picks the kind: .md or .txt for text, .xlsx (Excel) or .csv for a table, .json, .html."),
            _p("folder", "Folder", plain=True, placeholder="~/Documents/Updates",
               help="Empty: Agentline's own files folder."),
            _p("if_exists", "If the file is already there", "choice",
               options=[["new", "Save it under a new name"], ["replace", "Replace it"], ["append", "Add to the end"]]),
        ],
    },
    "email.send": {
        "title": "Send an email",
        "group": "Everyday",
        "help": "Sends from your own mail account. Put an approval step before it to read it first.",
        "gives": ["sent"],
        "params": [
            _p("to", "To", required=True, placeholder="you@example.com", help="Commas between several addresses."),
            _p("subject", "Subject", required=True),
            _p("text", "Message", "long", required=True, takes="result"),
            _p("attach", "Attach as a file", "long",
               help="Put in a step's result to send it along as a file. Leave it empty to send only the message."),
            _p("file_name", "The file's name", placeholder="Receipts.xlsx",
               help="The ending picks the kind: .xlsx (Excel) or .csv for a table, .txt or .md for text."),
        ],
    },
    "chat.send": {
        "title": "Send a chat message",
        "group": "Everyday",
        "help": "Sends to the chat app linked in Settings > Chat apps.",
        "gives": ["sent"],
        "params": [_p("text", "Message", "long", required=True, takes="result")],
    },
    "jira.get_ticket": {
        "title": "Get a Jira ticket",
        "group": "Work apps",
        "help": "Gets a ticket's summary, description, status and people.",
        "gives": ["key", "summary", "description", "status", "assignee", "url"],
        "params": [_p("key", "Ticket", required=True, placeholder="OPS-123")],
    },
    "jira.comment": {
        "title": "Comment on a Jira ticket",
        "group": "Work apps",
        "help": "Adds one comment.",
        "gives": [],
        "params": [
            _p("key", "Ticket", required=True, placeholder="OPS-123"),
            _p("body", "Comment", "long", required=True, takes="result"),
        ],
    },
}  # fmt: skip

# listed by name in the picker; their options stay names and values
OTHERS: dict[str, tuple[str, str]] = {
    "github.open_pr": ("Open a GitHub pull request", "Code"),
    "github.read_reviews": ("Read pull request reviews", "Code"),
    "github.merge_pr": ("Merge a GitHub pull request", "Code"),
    "shell.run": ("Run a command", "Code"),
    "env.deploy": ("Deploy", "Code"),
    "env.test": ("Test an environment", "Code"),
}


def describe(names: list[str]) -> dict[str, dict[str, Any]]:
    """`{name: {title, group, help?, params?, gives?}}` for the registered actions."""
    out: dict[str, dict[str, Any]] = {}
    for n in names:
        if n in CATALOG:
            out[n] = CATALOG[n]
        else:
            title, group = OTHERS.get(n, (n, "Other"))
            out[n] = {"title": title, "group": group, "params": None}
    return out


REQUIRED = {
    n: tuple(p["name"] for p in a["params"] if p["required"]) for n, a in CATALOG.items()
}  # fmt: skip
