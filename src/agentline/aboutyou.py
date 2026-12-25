"""What every AI step should know about the person and their work (phase 127, spec 033): one text in
`<home>/about-you.md`, written once in Settings > General. Empty (the default): nothing is added.

A step gets it after its own instructions, which win where the two disagree."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from agentline import paths
from agentline.errors import ValidationError

MAX_CHARS = 4000  # it is paid for in every AI step
MAX_LINE = 500

_SECTION = """

## About the person you work for
They wrote this once, for all their tasks. Use what helps with this one and leave out the rest.
Where it disagrees with the instructions above, follow the instructions above.

<about>
{text}
</about>
"""


def path() -> Path:
    return paths.about_you_file()


def read() -> str:
    try:
        return path().read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def write(text: str) -> str:
    text = text.replace("\r\n", "\n").strip()
    if len(text) > MAX_CHARS:
        raise ValidationError(
            f"That's {len(text):,} characters, and at most {MAX_CHARS:,} fit: every AI step reads"
            " all of it. Keep what matters for most of your work."
        )
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".about-you.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text + "\n" if text else "")
    os.replace(tmp, p)
    return text


def add(line: str) -> str:
    """Append one line ("Remember this" in Ask for changes); one already there isn't repeated."""
    line = " ".join(line.split()).removeprefix("- ")
    if not line:
        raise ValidationError("There is nothing to remember.")
    if len(line) > MAX_LINE:
        raise ValidationError(f"Only something short can be remembered: {MAX_LINE} characters.")
    now = read()
    if any(x.strip().removeprefix("- ") == line for x in now.splitlines()):
        return now
    return write(f"{now}\n- {line}" if now else f"- {line}")


def section() -> str:
    """What is added to an AI step's instructions; empty when there is nothing."""
    text = read()
    if not text:
        return ""
    return _SECTION.format(text=text.replace("</about", "</ about"))  # can't end its own frame


def chat_section() -> str:
    text = read()
    return (
        f"\n\n## ABOUT THE USER (they wrote it; every AI step gets it too)\n{text}\n"
        if text
        else ""
    )
