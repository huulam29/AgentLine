"""A backup every day into a folder the person chose (spec 041). Off until they turn it on.

`<home>/state/autobackup.json`: {on, folder, turned_on_at, tried_at, last: {at, path, bytes},
error}. The loop in `serve` looks once a minute: a backup is due a day after the last good one, an
hour after one that failed. The newest KEEP stay; only files with exactly our names are removed,
and only after a new one was written. API keys are never in it (`backup.create`).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from agentline import backup, paths
from agentline.errors import ValidationError

log = logging.getLogger("agentline.autobackup")

KEEP = 7
EVERY = 60.0  # seconds between looks
DAY = 86_400.0
RETRY = 3_600.0
LATE = 2 * DAY  # no good backup for this long: Today says so
_OURS = re.compile(r"agentline-daily-\d{8}-\d{6}\.zip")
_PART = re.compile(r"\.agentline-daily-\d{8}-\d{6}\.zip\.part")
_lock = threading.Lock()


def _file() -> Path:
    return paths.home() / paths.STATE / "autobackup.json"


def _read() -> dict[str, Any]:
    try:
        got = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _write(state: dict[str, Any]) -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _at(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


def status(now: float | None = None) -> dict[str, Any]:
    """{on, folder, keep, last, error, late}: what Settings, Today and the Chat show."""
    now = time.time() if now is None else now
    s = _read()
    last = s.get("last") if isinstance(s.get("last"), dict) else None
    since = max(_at((last or {}).get("at")), _at(s.get("turned_on_at")))
    on = bool(s.get("on"))
    return {
        "on": on,
        "folder": s.get("folder") or None,
        "keep": KEEP,
        "last": last,
        "error": s.get("error") or None,
        "late": on and bool(s.get("error")) and now - since > LATE,
    }


def check_folder(value: Any) -> Path:
    """The folder, made when it isn't there, and tried: a sentence when it can't be used."""
    text = str(value or "").strip()
    folder = Path(text).expanduser()
    if not text or not folder.is_absolute():
        raise ValidationError("Choose a folder for the backups.")
    folder = folder.resolve()
    home = paths.home().resolve()
    if folder == home or folder.is_relative_to(home):
        raise ValidationError("Choose a folder outside Agentline's own data folder.")
    probe = folder / f".agentline-{os.getpid()}.tmp"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as e:
        raise ValidationError(f"Agentline can't save in {folder}: {e.strerror or e}.") from None
    return folder


def change(on: bool, folder: Any = None, now: float | None = None) -> dict[str, Any]:
    """Turn it on (into `folder`, or the one chosen before) or off."""
    now = time.time() if now is None else now
    with _lock:
        s = _read()
        if on:
            chosen = str(check_folder(folder or s.get("folder")))
            if not s.get("on") or chosen != s.get("folder"):  # the first one is due at once
                s = {"folder": chosen, "turned_on_at": now}
        s["on"] = on
        _write(s)
    return status(now)


def due(now: float) -> bool:
    s = _read()
    if not s.get("on"):
        return False
    if s.get("error"):
        # a clock that was set back must not stop backups for good
        return not 0 <= now - _at(s.get("tried_at")) < RETRY
    return not 0 <= now - _at((s.get("last") or {}).get("at")) < DAY


def make(
    *, ledger: str | Path | None, config: Path | None, pipelines: Path, now: float | None = None
) -> dict[str, Any]:
    """One backup now, whatever `due` says. How it went is kept; nothing is raised for a folder
    that is away (an unplugged disk)."""
    now = time.time() if now is None else now
    folder = str(_read().get("folder") or "")
    error, last = None, None
    try:
        if not Path(folder).is_dir():  # an unplugged disk: never made anew on another one
            raise ValidationError(f"The folder {folder} isn't there.")
        where = check_folder(folder)
        for part in where.iterdir():  # the engine was stopped while it wrote one
            if _PART.fullmatch(part.name):
                part.unlink()
        name = time.strftime("agentline-daily-%Y%m%d-%H%M%S.zip", time.localtime(now))
        out = where / name
        backup.create(out, ledger=ledger, config=config, pipelines=pipelines)
        os.chmod(out, 0o600)
        last = {"at": now, "path": str(out), "bytes": out.stat().st_size}
        ours = sorted(p for p in where.iterdir() if _OURS.fullmatch(p.name) and p.is_file())
        for old in ours[:-KEEP]:
            if old != out:
                old.unlink()
    except (backup.BackupError, ValidationError) as e:
        error = str(e)
    except OSError as e:
        error = f"{e.strerror or e}: {e.filename or folder}"
    with _lock:
        s = _read()
        if str(s.get("folder") or "") == folder:  # not changed meanwhile
            s["tried_at"] = now
            if last:
                s["last"] = last
            # a new backup that is there counts, also when an old one couldn't be removed
            s["error"] = None if last else error
            _write(s)
    if last:
        log.info("daily backup written (%d bytes)", last["bytes"])
        if error:
            log.warning("an old daily backup couldn't be removed: %s", error)
    else:
        log.warning("daily backup failed: %s", error)
    return status(now)


async def run_autobackup(
    app: Any,
    live: Any,
    stop: asyncio.Event,
    *,
    every: float = EVERY,
    clock: Callable[[], float] = time.time,
) -> None:
    ledger = getattr(app.ledger, "path", "postgresql://")
    while not stop.is_set():
        try:
            if await asyncio.to_thread(due, clock()):
                await asyncio.to_thread(
                    lambda: make(
                        ledger=ledger, config=live.config_path, pipelines=live.dir, now=clock()
                    )
                )
        except Exception:  # e.g. a full disk where the state file is: look again later
            log.exception("daily backup: a look failed")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), every)


__all__ = ["KEEP", "change", "due", "make", "run_autobackup", "status"]
