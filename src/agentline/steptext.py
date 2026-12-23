"""The text files a pipeline's steps read: instructions kept in `prompts/x.md` next to it.

The editor shows and saves their text like any other field (spec 018). Only a text file inside
the pipeline's own folder can be read or written here: the path is resolved first, so `..` and
links that lead outside are refused.
"""

from __future__ import annotations

import contextlib
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

from agentline.errors import ValidationError

SUFFIXES = (".md", ".txt", ".tmpl", ".prompt", ".j2")
MAX_BYTES = 200_000
MAX_FILES = 40


def locate(pipeline: Path, rel: str) -> Path:
    """The file `rel` names for the pipeline at `pipeline`. ValidationError when it isn't a
    text file inside the pipeline's folder."""
    parts = rel.split("/")
    if not rel or rel.startswith("/") or "\\" in rel or ":" in rel or "\0" in rel:
        raise ValidationError(f"{rel!r} isn't a path next to the pipeline")
    if any(p in ("", ".", "..") or p.startswith(".") for p in parts):
        raise ValidationError(f"{rel!r} isn't a path next to the pipeline")
    if not rel.endswith(SUFFIXES):
        raise ValidationError(f"{rel!r} isn't a text file ({', '.join(SUFFIXES)})")
    folder = pipeline.parent.resolve()
    path = (folder / rel).resolve()
    if not path.is_relative_to(folder):
        raise ValidationError(f"{rel!r} is outside the pipeline's folder")
    return path


def read(pipeline: Path, rel: str) -> str | None:
    """The file's text; None when there is no such file."""
    path = locate(pipeline, rel)
    if not path.is_file():
        return None
    if path.stat().st_size > MAX_BYTES:
        raise ValidationError(f"{rel} is too long to edit here")
    try:
        with path.open(encoding="utf-8", newline="") as f:
            return f.read()
    except UnicodeDecodeError:
        raise ValidationError(f"{rel} isn't plain text") from None


def check(pipeline: Path, files: dict[str, str]) -> None:
    if len(files) > MAX_FILES:
        raise ValidationError(f"at most {MAX_FILES} files at a time")
    for rel, text in files.items():
        locate(pipeline, rel)
        if len(text.encode("utf-8")) > MAX_BYTES:
            raise ValidationError(f"{rel} is too long")


@contextlib.contextmanager
def overlay(pipeline: Path, root: Path, files: dict[str, str]) -> Iterator[Path]:
    """The path to parse the pipeline at: its own, or with unsaved `files` a scratch copy of its
    folder that has them. Nothing is written to the real folder."""
    if not files:
        yield pipeline
        return
    check(pipeline, files)
    folder = pipeline.parent
    with tempfile.TemporaryDirectory(prefix="agentline-step-") as tmp:
        scratch = Path(tmp).resolve()
        if folder != root and folder.is_dir():
            shutil.copytree(folder, scratch, dirs_exist_ok=True)
        else:  # a pipeline at the top of the folder: only its usual subfolders
            for sub in ("prompts", "schemas"):
                if (folder / sub).is_dir():
                    shutil.copytree(folder / sub, scratch / sub, dirs_exist_ok=True)
        copy = scratch / pipeline.name
        for rel, text in files.items():
            dest = locate(copy, rel)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8")
        yield copy
