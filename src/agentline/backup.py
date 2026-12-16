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
}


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


def _safe_members(z: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    out = []
    for info in z.infolist():
        p = PurePosixPath(info.filename)
        if p.is_absolute() or ".." in p.parts or "\\" in info.filename or ":" in p.parts[0]:
            raise BackupError(f"unsafe path in the backup: {info.filename!r}")
        out.append(info)
    return out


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
    staging = home.with_name(f"{home.name}.restoring-{stamp}")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    external: list[dict[str, str]] = []
    previous: Path | None = None
    try:
        with zipfile.ZipFile(zip_path) as z:
            for info in _safe_members(z):
                name = info.filename
                if name == MANIFEST or info.is_dir():
                    continue
                if name.startswith("home/"):
                    target = staging / name[len("home/") :]
                elif name.startswith("external/"):
                    target = staging / RESTORED_EXTERNAL / name[len("external/") :]
                else:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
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
            previous = home.with_name(f"{home.name}.before-restore-{stamp}")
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
    return {
        "home": str(home),
        "previous": str(previous) if previous else None,
        "secrets_carried_over": carried,
        "external": external,
        "notes": notes,
        "backup": manifest,
    }
