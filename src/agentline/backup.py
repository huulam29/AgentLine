"""Back up the data folder to one zip, and restore it (`agentline backup|restore`,
`POST /api/app/backup`).

Zip layout:

    manifest.json        {"format": 1, "version", "created", "home", "ledger", "config",
                          "pipelines", "secrets", "notes"}
    home/...             the data folder, as it is on disk (see `paths.LAYOUT`)
    external/ledger/...  the SQLite ledger when it lives outside the data folder ($AGENTLINE_DB)
    external/config/...  agentline.toml when it lives outside the data folder
    external/pipelines/...  the pipelines folder (pipelines, lessons, history) when outside

The SQLite ledger is copied with the sqlite backup API, so a backup taken while the engine runs
is consistent. A Postgres ledger is not in the zip: back it up with `pg_dump`. `secrets.env` is
left out unless `include_secrets` is set (the API never sets it). Git mirrors, run checkouts,
probe clones, locks and the run marker are left out: they are rebuilt or belong to a process.

Restore refuses while an engine holds the data folder (`engine.lock`), moves the current folder
to `<home>.before-restore-<time>` and puts the backup's `home/` in its place. When the backup
has no `secrets.env`, the current one is carried over so keys keep working. External parts are
put in `<home>/restored-external/` with their original paths in the result; nothing outside
the data folder is overwritten.

Restore from the GUI (`POST /api/app/restore`, phase 71) can't run while the engine holds the
folder, so it happens in two steps: `stage()` checks the uploaded zip (manifest, safe paths) and
keeps it as `<home>/restore-pending/backup.zip`; the engine restarts, and `apply_pending()` runs
at the start of `serve`, before the ledger opens. The current folder is kept as
`<home>.before-restore-<time>` (the safety copy). The outcome is written to
`<home>/restore-result.json`, which the GUI shows once. A restore that fails leaves the data
folder as it was and drops the staged zip, so the next start doesn't try again.

Restore never trusts the zip (phase 73): entries must be safe relative paths; parts of the data
folder that belong to a running engine (`restore-pending/`, `restore-result.json`, locks, the
run marker, mirrors and checkouts) are skipped, so a crafted backup can't stage a second
restore; and the number of entries, each file's size and the total size are capped, by the
sizes the zip declares and again by the bytes actually written (a zip-bomb guard).
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import sqlite3
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from agentline import paths

FORMAT = 1
MANIFEST = "manifest.json"
PG_NOTE = "The ledger is Postgres and is not in this backup: back it up with pg_dump."
RESTORED_EXTERNAL = "restored-external"
_SKIP_TOP = {
    paths.MIRRORS,
    paths.WORKTREES,
    paths.PROBES,
    paths.ENGINE_LOCK,
    paths.RUN_MARKER,
    paths.APP_LOCK,
    paths.RESTORE_PENDING,
    paths.RESTORE_RESULT,
}


# Zip-bomb guard: generous for a real data folder, small enough to stop a bomb filling a disk.
MAX_ENTRIES = 200_000
MAX_FILE_BYTES = 8 * 1024**3
MAX_TOTAL_BYTES = 32 * 1024**3
_CHUNK = 1024 * 1024


class BackupError(RuntimeError):
    pass


def default_name() -> str:
    return f"agentline-backup-{time.strftime('%Y%m%d-%H%M%S', time.localtime())}.zip"


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return False
    return True


def _sqlite_copy(src: Path, dst: Path) -> None:
    """A consistent copy of a live SQLite database (WAL included)."""
    source = sqlite3.connect(str(src), timeout=30)
    try:
        target = sqlite3.connect(str(dst))
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()


def _add_tree(
    z: zipfile.ZipFile, root: Path, prefix: str, skip: set[Path], skip_top: set[str]
) -> int:
    n = 0
    for dirpath, dirnames, filenames in os.walk(root):
        d = Path(dirpath)
        if d == root:
            dirnames[:] = [x for x in dirnames if x not in skip_top]
        dirnames[:] = sorted(x for x in dirnames if not (d / x).is_symlink())
        for name in sorted(filenames):
            f = d / name
            if f.is_symlink() or f in skip or (d == root and name in skip_top):
                continue
            rel = f.relative_to(root).as_posix()
            try:
                z.write(f, f"{prefix}/{rel}")
            except OSError:  # vanished or unreadable while walking (e.g. a temp file)
                continue
            n += 1
    return n


def create(
    dest: str | Path,
    *,
    ledger: str | Path | None = None,
    config: str | Path | None = None,
    pipelines: str | Path | None = None,
    include_secrets: bool = False,
    home: Path | None = None,
) -> dict[str, Any]:
    """Write the backup zip to `dest`. `ledger` is a SQLite path or a Postgres URL (None: the
    default `<home>/agentline.db`). Returns the manifest plus `path` and `files`."""
    from agentline import __version__
    from agentline.ledger import is_postgres_url

    home = (home or paths.home()).resolve()
    if not home.is_dir():
        raise BackupError(f"no data folder at {home}")
    dest = Path(dest).expanduser().resolve()
    if _inside(dest, home):
        raise BackupError("save the backup outside the data folder")
    dest.parent.mkdir(parents=True, exist_ok=True)
    notes: list[str] = []
    skip: set[Path] = set()
    if not include_secrets:
        skip.add(home / paths.SECRETS)
    manifest: dict[str, Any] = {
        "format": FORMAT,
        "version": __version__,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime()),
        "home": str(home),
        "ledger": None,
        "config": None,
        "pipelines": None,
        "secrets": include_secrets and (home / paths.SECRETS).exists(),
        "notes": notes,
    }
    tmp = dest.with_name(f".{dest.name}.part")
    files = 0
    with tempfile.TemporaryDirectory(prefix="agentline-backup-") as work:
        db_entry = None
        raw = str(ledger) if ledger is not None else None
        db = None
        if raw and is_postgres_url(raw):
            notes.append(PG_NOTE)
            manifest["ledger"] = {"kind": "postgres"}
        elif raw is not None and (raw in ("", ":memory:") or "mode=memory" in raw):
            notes.append("The ledger is in memory: nothing to copy.")
        else:
            db = Path(raw).expanduser().resolve() if raw else home / paths.LEDGER
            if db.is_file():
                copy = Path(work) / db.name
                _sqlite_copy(db, copy)
                for suffix in ("", "-wal", "-shm", "-journal"):
                    skip.add(Path(f"{db}{suffix}"))
                if _inside(db, home):
                    db_entry = f"home/{db.relative_to(home).as_posix()}"
                else:
                    db_entry = f"external/ledger/{db.name}"
                manifest["ledger"] = {"kind": "sqlite", "path": str(db), "entry": db_entry}
            else:
                notes.append(f"No ledger at {db}: nothing to copy.")
        cfg = Path(config).expanduser().resolve() if config else None
        if cfg and cfg.is_file():
            entry = (
                f"home/{cfg.relative_to(home).as_posix()}"
                if _inside(cfg, home)
                else f"external/config/{cfg.name}"
            )
            manifest["config"] = {"path": str(cfg), "entry": entry}
        pdir = Path(pipelines).expanduser().resolve() if pipelines else None
        if pdir and pdir.is_dir():
            entry = (
                f"home/{pdir.relative_to(home).as_posix()}"
                if _inside(pdir, home)
                else "external/pipelines"
            )
            manifest["pipelines"] = {"path": str(pdir), "entry": entry}
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                files += _add_tree(z, home, "home", skip, _SKIP_TOP)
                if db_entry and db is not None:
                    z.write(Path(work) / db.name, db_entry)
                    files += 1
                if cfg and manifest["config"] and not _inside(cfg, home):
                    z.write(cfg, manifest["config"]["entry"])
                    files += 1
                if pdir and manifest["pipelines"] and not _inside(pdir, home):
                    files += _add_tree(z, pdir, "external/pipelines", set(), set())
                z.writestr(MANIFEST, json.dumps(manifest, indent=2))
            os.replace(tmp, dest)
        finally:
            with contextlib.suppress(OSError):
                tmp.unlink()
    return {**manifest, "path": str(dest), "files": files}


def _gib(n: int) -> str:
    return f"{n / 1024**3:.1f} GiB" if n >= 1024**3 else f"{n / 1024**2:.1f} MiB"


def _safe_members(z: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    """Every entry, after the path and size checks. Sizes are the ones the zip declares; the
    bytes actually written are counted again while unzipping (`_extract`)."""
    infos = z.infolist()
    if len(infos) > MAX_ENTRIES:
        raise BackupError(f"the backup has too many files ({len(infos)}; at most {MAX_ENTRIES})")
    out = []
    total = 0
    for info in infos:
        p = PurePosixPath(info.filename)
        if (
            not p.parts
            or p.is_absolute()
            or ".." in p.parts
            or "\\" in info.filename
            or ":" in p.parts[0]
        ):
            raise BackupError(f"unsafe path in the backup: {info.filename!r}")
        if info.file_size > MAX_FILE_BYTES:
            raise BackupError(
                f"a file in the backup is too large: {info.filename!r} "
                f"({_gib(info.file_size)}; at most {_gib(MAX_FILE_BYTES)})"
            )
        total += info.file_size
        if total > MAX_TOTAL_BYTES:
            raise BackupError(f"the backup is too large unpacked (over {_gib(MAX_TOTAL_BYTES)})")
        out.append(info)
    return out


def _engine_owned(name: str) -> bool:
    """A `home/` entry that belongs to a running engine, never to a backup: a staged restore,
    the last restore's result, locks, the run marker, mirrors, checkouts and probe clones."""
    parts = PurePosixPath(name).parts
    return len(parts) >= 2 and parts[0] == "home" and parts[1] in _SKIP_TOP


class _Budget:
    """Counts the bytes actually written while unzipping, whatever the zip declared."""

    def __init__(self) -> None:
        self.total = 0

    def copy(self, src: Any, dst: Any, name: str) -> None:
        written = 0
        while chunk := src.read(_CHUNK):
            written += len(chunk)
            self.total += len(chunk)
            if written > MAX_FILE_BYTES:
                raise BackupError(f"a file in the backup is too large unpacked: {name!r}")
            if self.total > MAX_TOTAL_BYTES:
                raise BackupError(
                    f"the backup is too large unpacked (over {_gib(MAX_TOTAL_BYTES)})"
                )
            dst.write(chunk)


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    n = 2
    while path.with_name(f"{path.name}-{n}").exists():
        n += 1
    return path.with_name(f"{path.name}-{n}")


def read_manifest(zip_path: str | Path) -> dict[str, Any]:
    try:
        with zipfile.ZipFile(zip_path) as z:
            data = json.loads(z.read(MANIFEST))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as e:
        raise BackupError(f"{zip_path} is not an agentline backup ({e})") from None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise BackupError(f"{zip_path}: unknown backup format {data.get('format')!r}")
    return data


def restore(zip_path: str | Path, *, home: Path | None = None) -> dict[str, Any]:
    """Replace the data folder with the backup's. Refuses while an engine runs on it."""
    from agentline.enginelock import EngineLock, EngineLocked

    zip_path = Path(zip_path).expanduser().resolve()
    manifest = read_manifest(zip_path)
    home = (home or paths.home()).expanduser().absolute()
    if home.exists():
        lock = EngineLock(home)
        try:
            lock.acquire("agentline restore")
        except EngineLocked as e:
            raise BackupError(f"stop the engine first: {e}") from None
        lock.release()
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime())
    staging = _unique(home.with_name(f"{home.name}.restoring-{stamp}"))
    staging.mkdir(parents=True)
    external: list[dict[str, str]] = []
    previous: Path | None = None
    skipped = 0
    budget = _Budget()
    try:
        with zipfile.ZipFile(zip_path) as z:
            for info in _safe_members(z):
                name = info.filename
                if name == MANIFEST or info.is_dir():
                    continue
                if _engine_owned(name):
                    skipped += 1
                    continue
                if name.startswith("home/"):
                    target = staging / name[len("home/") :]
                elif name.startswith("external/"):
                    target = staging / RESTORED_EXTERNAL / name[len("external/") :]
                else:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(target, "wb") as dst:
                    budget.copy(src, dst, name)
        for kind in ("ledger", "config", "pipelines"):
            part = manifest.get(kind) or {}
            entry = str(part.get("entry") or "")
            if entry.startswith("external/"):
                external.append(
                    {
                        "kind": kind,
                        "original": str(part.get("path")),
                        "restored_to": str(home / RESTORED_EXTERNAL / entry[len("external/") :]),
                    }
                )
        carried = False
        current_secrets = home / paths.SECRETS
        if not (staging / paths.SECRETS).exists() and current_secrets.exists():
            shutil.copy2(current_secrets, staging / paths.SECRETS)
            carried = True
        if (staging / paths.SECRETS).exists():
            with contextlib.suppress(OSError):
                os.chmod(staging / paths.SECRETS, 0o600)
        if home.exists():
            previous = _unique(home.with_name(f"{home.name}.before-restore-{stamp}"))
            os.replace(home, previous)
        os.replace(staging, home)
    except BaseException:
        if previous is not None and not home.exists():  # put the old folder back
            with contextlib.suppress(OSError):
                os.replace(previous, home)
                previous = None
        shutil.rmtree(staging, ignore_errors=True)
        raise
    notes = list(manifest.get("notes") or [])
    if skipped:
        notes.append(
            f"Skipped {skipped} file(s) that belong to a running engine "
            "(a staged restore, locks or checkouts), not to a backup."
        )
    return {
        "home": str(home),
        "previous": str(previous) if previous else None,
        "secrets_carried_over": carried,
        "external": external,
        "notes": notes,
        "backup": manifest,
    }


# -- restore from the GUI: stage now, apply at the next engine start ------------------------
PENDING_ZIP = "backup.zip"


def _pending_dir(home: Path | None) -> Path:
    return (home or paths.home()) / paths.RESTORE_PENDING


def check_zip(zip_path: str | Path) -> dict[str, Any]:
    """The checks a restore makes before touching anything: an agentline backup (manifest
    format) whose entries are all safe relative paths. Returns the manifest."""
    manifest = read_manifest(zip_path)
    try:
        with zipfile.ZipFile(zip_path) as z:
            members = _safe_members(z)
            if z.testzip() is not None:
                raise BackupError("the backup is damaged (a file in it doesn't match its checksum)")
    except zipfile.BadZipFile as e:
        raise BackupError(f"the file is not a backup zip ({e})") from None
    if not any(m.filename.startswith("home/") for m in members):
        raise BackupError("the backup has no data folder in it")
    return manifest


def _summary(manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "created": manifest.get("created"),
        "version": manifest.get("version"),
        "from_home": manifest.get("home"),
        "secrets": bool(manifest.get("secrets")),
        "notes": list(manifest.get("notes") or []),
    }


def stage(source: str | Path, *, home: Path | None = None) -> dict[str, Any]:
    """Check the zip at `source` and keep it for the next engine start. Raises BackupError (and
    keeps nothing) when it isn't a safe agentline backup. Returns a summary of the backup."""
    home = home or paths.home()
    manifest = check_zip(source)
    d = _pending_dir(home)
    d.mkdir(parents=True, exist_ok=True)
    part = d / f".{PENDING_ZIP}.part"
    try:
        shutil.copyfile(source, part)
        os.replace(part, d / PENDING_ZIP)
    finally:
        with contextlib.suppress(OSError):
            part.unlink()
    return _summary(manifest)


def pending(home: Path | None = None) -> dict[str, Any] | None:
    """The staged backup's summary, or None."""
    z = _pending_dir(home) / PENDING_ZIP
    if not z.is_file():
        return None
    try:
        return _summary(read_manifest(z))
    except BackupError:
        return None


def cancel_pending(home: Path | None = None) -> bool:
    d = _pending_dir(home)
    found = (d / PENDING_ZIP).is_file()
    shutil.rmtree(d, ignore_errors=True)
    return found


def _write_result(home: Path, result: dict[str, Any]) -> None:
    with contextlib.suppress(OSError):
        home.mkdir(parents=True, exist_ok=True)
        (home / paths.RESTORE_RESULT).write_text(json.dumps(result, indent=2), encoding="utf-8")


def apply_pending(home: Path | None = None, *, wait: float = 15.0) -> dict[str, Any] | None:
    """At engine start, before the ledger opens: restore the staged backup, if there is one.
    Returns the result written to `restore-result.json` (None: nothing was staged)."""
    home = (home or paths.home()).expanduser().absolute()
    staged = _pending_dir(home) / PENDING_ZIP
    if not staged.is_file():
        return None
    from agentline.enginelock import EngineLock, EngineLocked

    lock = EngineLock(home)
    try:  # the engine that asked for the restore may still be stopping
        lock.acquire("agentline restore", wait=wait)
    except EngineLocked:
        return None  # kept for the next start; this engine won't start either
    lock.release()
    finished = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime())
    # Read the zip from outside the folder that is about to move.
    work = Path(tempfile.mkdtemp(prefix="agentline-restore-", dir=home.parent))
    try:
        copy = work / PENDING_ZIP
        shutil.copyfile(staged, copy)
        check_zip(copy)
        done = restore(copy, home=home)
    except Exception as e:  # the data folder is as it was (restore() puts it back)
        cancel_pending(home)
        result: dict[str, Any] = {"ok": False, "finished": finished, "error": str(e)}
        _write_result(home, result)
        return result
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if done.get("previous"):  # the staged zip moved with the old folder: not needed there
        shutil.rmtree(Path(done["previous"]) / paths.RESTORE_PENDING, ignore_errors=True)
        with contextlib.suppress(OSError):
            (Path(done["previous"]) / paths.RESTORE_RESULT).unlink()
    result = {
        "ok": True,
        "finished": finished,
        "previous": done.get("previous"),
        "secrets_carried_over": done.get("secrets_carried_over"),
        "external": done.get("external"),
        "notes": done.get("notes"),
        "backup": _summary(done.get("backup") or {}),
    }
    _write_result(home, result)
    return result


def last_result(home: Path | None = None) -> dict[str, Any] | None:
    f = (home or paths.home()) / paths.RESTORE_RESULT
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def clear_result(home: Path | None = None) -> None:
    with contextlib.suppress(OSError):
        ((home or paths.home()) / paths.RESTORE_RESULT).unlink()
