"""Everyday actions (spec 019): web.read, file.save, email.send.

| action     | effect strategy                                                             |
|------------|-----------------------------------------------------------------------------|
| web.read   | read-only, no guard                                                         |
| file.save  | check: a file with this name and exactly this content is already there      |
| email.send | none (a crash while sending -> on_unknown, default halt); the connection is |
|            | made before the effect, so a wrong password or no network is a plain retry  |
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import os
import re
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from email.utils import getaddresses
from pathlib import Path
from typing import Any

from agentline import paths, plainvalue, xlsxwrite
from agentline.actions._util import require
from agentline.context import StepContext
from agentline.errors import PermanentError
from agentline.integrations.email import MailAccount, message, send
from agentline.integrations.webpage import read_page
from agentline.registry import ActionCall

MAX_PAGES = 20
MAX_CHARS = 60_000
MAX_ATTACHMENT = 10_000_000  # most mail servers refuse more than 20 to 25 MB, encoded
MAX_RECIPIENTS = 50
FILE_TYPES = (".md", ".txt", ".csv", ".xlsx", ".json", ".html")
_NO_APPEND = "nothing can be added to an Excel file; use a .csv, or save under a new name"
_DATA = (".csv", ".xlsx", ".json")  # text that is JSON (an AI's, a command's) is read as data here
_lock = threading.Lock()  # picking a free file name


def _list(value: Any) -> list[str]:
    """A list, or text with one entry per line / comma."""
    parts = value if isinstance(value, list) else re.split(r"[\n,]", str(value))
    return [s for x in parts if (s := str(x).strip())]


@dataclass
class WebRead:
    """Read web pages or news feeds. `url`: one address, or several (a list, or one per line).
    Returns `{title, text, url, items, pages}`: `text` has every page after the other, `items` the
    entries of feeds (`title, link, date, text`). With several addresses, one that can't be read
    is noted in `failed` and the others still count. `max_chars` cuts each page (60000).
    `allow_local: true` lets it open addresses on this computer or its network."""

    name: str = "web.read"
    deploy_class: bool = False
    value_params: tuple[str, ...] = ("url",)

    def check_params(self, params: dict[str, Any]) -> list[tuple[str, str]]:
        if isinstance(params.get("allow_local"), str):
            return [("allow_local", "allow_local is true or false, written in the pipeline")]
        return []

    async def __call__(self, ctx: StepContext, call: ActionCall) -> dict[str, Any]:
        p = call.params
        urls = list(dict.fromkeys(_list(require(p, "url", self.name))))
        if len(urls) > MAX_PAGES:
            raise PermanentError(f"web.read opens at most {MAX_PAGES} pages at a time")
        cut = int(p.get("max_chars") or MAX_CHARS)
        local = p.get("allow_local") is True

        async def one(url: str) -> dict[str, Any] | Exception:
            try:
                page = await asyncio.to_thread(read_page, url, allow_local=local)
            except Exception as e:
                return e
            page["truncated"] = len(page["text"]) > cut
            page["text"] = page["text"][:cut]
            return page

        got = await asyncio.gather(*(one(u) for u in urls))
        pages = [g for g in got if isinstance(g, dict)]
        errors = [g for g in got if isinstance(g, Exception)]
        if not pages:
            raise errors[0]
        text = pages[0]["text"]
        if len(pages) > 1:
            text = "\n\n".join(
                f"# {x['title'] or x['url']}\n{x['url']}\n\n{x['text']}" for x in pages
            )
        return {
            "title": pages[0]["title"],
            "text": text,
            "url": pages[0]["url"],
            "items": [i for x in pages for i in x["items"]],
            "pages": [{k: x[k] for k in ("url", "title", "truncated")} for x in pages],
            "failed": [str(e) for e in errors],
        }


def _content(text: Any, suffix: str) -> bytes:
    value = plainvalue.as_value(text) if isinstance(text, str) and suffix in _DATA else text
    if suffix == ".json":
        return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()
    if suffix == ".xlsx":
        return xlsxwrite.write_xlsx(_sheets(value))
    if suffix == ".csv" and (rows := plainvalue.rows(value)):
        out = io.StringIO()
        names = list(dict.fromkeys(k for r in rows for k in r))
        w = csv.writer(out)
        w.writerow([_cell(plainvalue.label(str(n))) for n in names])
        for r in rows:
            w.writerow([_cell(r.get(n)) for n in names])
        return ("\ufeff" + out.getvalue()).encode()  # the mark makes Excel read it as UTF-8
    return (plainvalue.to_text(value).rstrip("\n") + "\n").encode()


def _sheets(value: Any) -> list[tuple[str, list[list[Any]]]]:
    """A sheet for each table in the value; without one, its fields or its lines."""

    def sheet(title: str, records: list[dict[str, Any]]) -> tuple[str, list[list[Any]]]:
        names = list(dict.fromkeys(k for r in records for k in r))
        head = [plainvalue.label(str(n)) for n in names]
        return title, [head, *([_plain(r.get(n)) for n in names] for r in records)]

    if isinstance(value, list) and (rows := plainvalue.rows(value)):
        return [sheet("", rows)]
    if isinstance(value, dict):
        tables = [
            sheet(plainvalue.label(str(k)), rows)
            for k, v in value.items()
            if isinstance(v, list) and (rows := plainvalue.rows(v))
        ]
        return tables or [sheet("", [value])]
    return [("", [["Text"], *([x] for x in plainvalue.to_text(value).splitlines())])]


def _plain(v: Any) -> Any:
    if isinstance(v, (dict, list)):
        return ", ".join(map(str, v)) if isinstance(v, list) else json.dumps(v, ensure_ascii=False)
    return v


def _cell(v: Any) -> Any:
    v = _plain(v)
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v  # a spreadsheet would run it as a formula
    return v


def file_name(name: str) -> str:
    """A file name from what a template made: no folders, nothing a file system refuses."""
    name = re.sub(r'[\x00-\x1f<>:"/\\|?*]+', "-", name).strip(" .-")
    stem, dot, ext = name.rpartition(".")
    if not dot or f".{ext.lower()}" not in FILE_TYPES:
        if dot and re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,4}", ext):
            raise PermanentError(f"A file can end in {', '.join(FILE_TYPES)}, not in .{ext}")
        stem, ext = name, "md"
    stem = stem.strip(" .-")[:120] or "result"
    if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", stem):
        stem = f"{stem}-file"
    return f"{stem}.{ext.lower()}"


def folder_for(value: Any) -> Path:
    """Where to save: agentline's own files folder, a folder in it, or a folder by full path."""
    base = paths.files_dir()
    text = str(value or "").strip()
    folder = Path(text).expanduser() if text else base
    folder = (folder if folder.is_absolute() else base / folder).resolve()
    if not Path(text).expanduser().is_absolute() and not folder.is_relative_to(base.resolve()):
        raise PermanentError("file.save: give the folder's full path")
    if folder.is_relative_to(paths.home().resolve()) and not folder.is_relative_to(base.resolve()):
        raise PermanentError("file.save doesn't write into agentline's own data folder")
    return folder


@dataclass
class FileSave:
    """Save a step's output as a file on this computer. `content`: the text, usually
    `"{{step}}"` (a whole output becomes a readable document, a list of records a table in
    a .xlsx or .csv). `name`: the file name; its ending picks the format (.md, .txt, .xlsx, .csv,
    .json, .html).
    `folder`: a full path, or a folder inside agentline's files folder (the default).
    `if_exists`: `new` (default: adds -2, -3, …), `replace` or `append`.
    Returns `{path, name, bytes}`."""

    name: str = "file.save"
    deploy_class: bool = False
    value_params: tuple[str, ...] = ("content",)

    def check_params(self, params: dict[str, Any]) -> list[tuple[str, str]]:
        out = []
        if "{{" in str(params.get("folder") or ""):
            out.append(("folder", "the folder can't use a run's values; put them in the name"))
        if params.get("if_exists") not in (None, "new", "replace", "append"):
            out.append(("if_exists", "if_exists is new, replace or append"))
        if params.get("if_exists") == "append" and str(params.get("name")).lower().endswith(
            ".xlsx"
        ):
            out.append(("if_exists", _NO_APPEND))
        return out

    async def __call__(self, ctx: StepContext, call: ActionCall) -> dict[str, Any]:
        p = call.params
        name = file_name(str(require(p, "name", self.name)))
        folder = folder_for(p.get("folder"))
        data = _content(require(p, "content", self.name), Path(name).suffix)
        mode = p.get("if_exists") or "new"
        if mode == "append" and name.endswith(".xlsx"):
            raise PermanentError(_NO_APPEND)

        def done(path: Path) -> dict[str, Any]:
            return {"path": str(path), "name": path.name, "bytes": len(data)}

        def candidates() -> list[Path]:
            stem, suffix = Path(name).stem, Path(name).suffix
            more = [folder / f"{stem}-{i}{suffix}" for i in range(2, 1000)] if mode == "new" else []
            return [folder / name, *more]

        def find() -> dict[str, Any] | None:
            for path in candidates():
                if not path.is_file():
                    return None
                now = path.read_bytes()
                if now == data or (mode == "append" and now.endswith(data)):
                    return done(path)
            return None

        def write() -> dict[str, Any]:
            try:
                folder.mkdir(parents=True, exist_ok=True)
                with _lock:
                    path = folder / name
                    if mode == "new":
                        path = next((c for c in candidates() if not c.exists()), path)
                    old = path.read_bytes() if mode == "append" and path.is_file() else b""
                    if old and not old.endswith(b"\n"):
                        old += b"\n"
                    fd, tmp = tempfile.mkstemp(prefix=".agentline-", dir=folder)
                    try:
                        with os.fdopen(fd, "wb") as f:
                            f.write(old + data)
                        os.chmod(tmp, 0o644)
                        os.replace(tmp, path)
                    except BaseException:
                        Path(tmp).unlink(missing_ok=True)
                        raise
            except OSError as e:
                raise PermanentError(
                    f"Couldn't save {name} in {folder}: {e.strerror or e}"
                ) from None
            return done(path)

        return await ctx.effect(
            "save",
            lambda: asyncio.to_thread(write),
            check=lambda: asyncio.to_thread(find),
            description=f"save the file {name}",
        )


def _attachment(value: Any, name: Any) -> tuple[str, bytes] | None:
    if value is None or value == "":
        return None
    if not (name := str(name or "").strip()):
        table = plainvalue.rows(plainvalue.as_value(value) if isinstance(value, str) else value)
        name = "Result.xlsx" if table else "Result.txt"
    name = file_name(name)
    data = _content(value, Path(name).suffix)
    if len(data) > MAX_ATTACHMENT:
        raise PermanentError(
            f"{name} is too big for an email: {len(data) / 1e6:.0f} MB, and the limit is"
            f" {MAX_ATTACHMENT / 1e6:.0f} MB. Use Save a file instead."
        )
    return name, data


@dataclass
class EmailSend:
    """Send an email from the connected mail account. `to`: one or more addresses (a list, or
    separated by commas), `subject`, `text` (a whole output, `"{{step}}"`, becomes readable text).
    `attach`: a step's output to send along as a file, `file_name`: its name, whose ending picks the
    kind as in `file.save` (never a path: a pipeline can't send files of this computer).
    Returns `{sent, to, refused}`."""

    name: str = "email.send"
    deploy_class: bool = False
    value_params: tuple[str, ...] = ("to", "text", "attach")
    account: Callable[[], MailAccount] = MailAccount.from_env

    async def __call__(self, ctx: StepContext, call: ActionCall) -> dict[str, Any]:
        p = call.params
        to = [a for _, a in getaddresses(_list(require(p, "to", self.name))) if a]
        bad = [a for a in to if not re.fullmatch(r"[^\s@,;<>]+@[^\s@,;<>]+", a)]
        if bad or not to:
            raise PermanentError(f"email.send: {(bad or [p['to']])[0]!r} isn't an email address")
        if len(to) > MAX_RECIPIENTS:
            raise PermanentError(f"email.send writes to at most {MAX_RECIPIENTS} people at a time")
        subject = " ".join(str(require(p, "subject", self.name)).split())[:300]
        text = plainvalue.to_text(require(p, "text", self.name))
        file = _attachment(p.get("attach"), p.get("file_name"))
        ident = f"{ctx.run_id}/{ctx.node_id}/{ctx.iteration}/{ctx.effect_prefix}"
        mid = f"<{hashlib.sha256(ident.encode()).hexdigest()[:32]}@agentline>"
        account = self.account()

        # signed in before the effect starts: when that fails nothing was sent, so it's a retry
        connection = account.connect()
        server = await asyncio.to_thread(connection.__enter__)

        async def do() -> dict[str, Any]:
            m = message(account, to, subject, text, mid, file)
            return {"sent": True, "to": to, **await asyncio.to_thread(send, server, m)}

        try:
            return await ctx.effect(
                "send",
                do,
                key=call.effect.key,
                on_unknown=call.effect.on_unknown or "halt",
                description=f"email to {', '.join(to)[:200]}",
            )
        finally:
            await asyncio.to_thread(connection.__exit__, None, None, None)
