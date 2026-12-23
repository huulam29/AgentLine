"""Start a run for each new file in a folder (spec 025).

    trigger:
      type: folder
      folder: ~/Documents/Offers   # a full path; only files directly in it
      into: notes                  # the start field that gets the file's text (optional)
      input: { tone: Friendly }    # answers for the other start fields (optional)
      enabled: false               # paused

The loop (`run_folders`, in `serve`) looks at each folder every few seconds. `FolderState`
(`<home>/state/folders.json`) remembers what was there when the folder was chosen or resumed, and
every file handled since: only a file it doesn't know starts a run, once its size and time have
stopped changing. A file is noted as handled after its run was submitted under
`folder:<pipeline>:<file name>:<hash of the content>`, so a stop in between makes no second run.

What it never does: change the folder, follow links, look into sub-folders, or start for files that
were there before. At most `MAX_WORKING` runs of one folder work at a time, and `FAILURES` failed
runs in a row stop it until someone resumes.

A run's payload is `trigger.input`, the text under `into`, `file_name` and `pipeline`.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import stat
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

log = logging.getLogger("agentline.folders")

EVERY = 5.0  # seconds between looks
MAX_FILES = 5000  # more than this isn't an inbox
MAX_WORKING = 3
FAILURES = 5
KEEP_GONE = 2000  # files that left the folder and are still remembered
KEEP_PROBLEMS = 10
RETRY = 60.0  # after a start was refused or the ledger failed
RECENT_RUNS = 500
WORKING = ("pending", "running", "failed")  # `failed`: about to be tried again
_UNFINISHED = (".part", ".crdownload", ".download", ".tmp", ".partial", ".icloud")

Seen = dict[str, list[Any]]  # name -> [size, mtime_ns, still there]


class FolderProblem(Exception):
    """A folder that can't be watched, as a sentence."""


# -- which folder, which field ------------------------------------------------------------------
def check_folder(text: Any) -> Path:
    """The folder as a real path, or FolderProblem. Doesn't look inside."""
    from agentline import paths

    given = Path(str(text or "").strip()).expanduser()
    if not str(text or "").strip() or not given.is_absolute():
        raise FolderProblem("Give the folder's full path, for example ~/Documents/Offers.")
    try:
        folder = given.resolve()
        found = folder.is_dir()
    except (OSError, RuntimeError):
        found = False
        folder = given
    if not found:
        raise FolderProblem(f"There is no folder {text} on this computer.")
    if folder == Path(folder.anchor) or folder == Path.home().resolve():
        raise FolderProblem("Choose a folder inside this one, made for these files.")
    data = paths.home().resolve()
    if folder.is_relative_to(data) or data.is_relative_to(folder):
        raise FolderProblem("Agentline keeps its own data there. Choose another folder.")
    if any(part.startswith(".") for part in folder.parts[1:]):
        raise FolderProblem("Hidden folders can't be watched. Choose another folder.")
    return folder


def short(text: str) -> str:
    """The folder as it is written to the pipeline file: `~/...` inside the home folder, so a
    shared pipeline doesn't tell whose computer it was made on."""
    path = Path(text).expanduser()
    for home in (Path.home(), Path.home().resolve()):
        if path.is_relative_to(home):
            return "~/" + path.relative_to(home).as_posix()
    return text


def _same(a: str, b: str) -> bool:
    """One folder, however it is written: a link, or on most Macs and Windows other capitals."""
    one, two = (os.path.realpath(os.path.expanduser(x)) for x in (a, b))
    try:
        return os.path.samefile(one, two)
    except OSError:  # not there yet; "Offers" and "offers" may become the same one
        return one.casefold() == two.casefold()


def _saves_into(spec: Any, folder: str) -> str | None:
    """The step that saves files into `folder`, when its setting names a folder outright."""
    for node in spec.nodes.values():
        into = (node.params or {}).get("folder") if node.uses == "file.save" else None
        if folder and isinstance(into, str) and _same(into, folder):
            return str(node.id)
    return None


def feeds_itself(spec: Any) -> str | None:
    """The step that saves into the folder the pipeline watches: each result would start a run."""
    return _saves_into(spec, spec.trigger.folder or "")


def circles(pipelines: Sequence[Any]) -> dict[str, list[str]]:
    """Pipelines that start each other without end: each saves into the folder the next one
    watches. `{pipeline: the pipelines of its circle, itself first}`; paused ones break it."""
    on = [
        p for p in pipelines
        if p.spec.trigger.type == "folder" and p.spec.trigger.folder and p.spec.trigger.enabled
    ]  # fmt: skip
    feeds = {p.name: [q.name for q in on if _saves_into(p.spec, q.spec.trigger.folder)] for p in on}
    out = {}
    for name in feeds:
        paths, seen = [[name]], {name}
        while paths and name not in out:
            path = paths.pop(0)
            for nxt in feeds[path[-1]]:
                if nxt == name:
                    out[name] = path
                    break
                if nxt not in seen:
                    seen.add(nxt)
                    paths.append([*path, nxt])
    return out


def text_fields(spec: Any) -> list[str]:
    """The start fields that can take a file's text, the likeliest first."""
    from agentline.pipeline.spec import FOLDER_FIELDS
    from agentline.pipeline.start import input_kind, payload_fields

    kind = input_kind(spec)
    if kind == "chat":
        return []
    if kind == "text":
        return ["text"]
    if spec.start.fields:
        found = [f for f in spec.start.fields.values() if f.kind in ("long", "text")]
        found.sort(key=lambda f: (f.kind != "long", not f.required))  # stable: the form's order
        return [f.name for f in found]
    names = dict.fromkeys(p.split(".")[0] for p in payload_fields(spec))
    return [n for n in names if n not in FOLDER_FIELDS]


def target_field(spec: Any) -> str | None:
    """Where the text goes, or None when this pipeline can't take a file."""
    fields = text_fields(spec)
    into = spec.trigger.into
    if into:
        return into if into in fields else None
    return fields[0] if fields else None


# -- looking into a folder ----------------------------------------------------------------------
def _candidate(name: str) -> bool:
    return not name.startswith((".", "~$")) and not name.lower().endswith(_UNFINISHED)


def look(folder: Path) -> dict[str, tuple[int, int]]:
    """The files directly in `folder`: name -> (size, time changed). FolderProblem in words."""
    out: dict[str, tuple[int, int]] = {}
    try:
        with os.scandir(folder) as entries:
            for e in entries:
                if not _candidate(e.name):
                    continue
                with contextlib.suppress(FileNotFoundError):
                    if not e.is_file(follow_symlinks=False):
                        continue
                    s = os.stat(e.path, follow_symlinks=False)
                    out[e.name] = (s.st_size, s.st_mtime_ns)
                if len(out) > MAX_FILES:
                    raise FolderProblem(
                        f"This folder holds more than {MAX_FILES:,} files. Choose one made for"
                        " the files to work on."
                    )
    except PermissionError:
        raise FolderProblem(
            "Agentline isn't allowed to read this folder. On a Mac, allow it in System Settings >"
            " Privacy & Security > Files and Folders."
        ) from None
    except OSError:
        raise FolderProblem("This folder can't be found right now.") from None
    return out


def read_new(folder: Path, name: str, expect: tuple[int, int]) -> bytes | None:
    """The file's bytes, or None when it changed or went away since it was looked at."""
    from agentline.textfiles import MAX_BYTES

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(folder / name, flags | getattr(os, "O_BINARY", 0))
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or (s.st_size, s.st_mtime_ns) != expect:
            return None
        return f.read(MAX_BYTES + 1)


# -- what is watched ----------------------------------------------------------------------------
@dataclass
class Watch:
    name: str  # the pipeline
    folder: str  # as written
    into: str | None
    input: dict[str, Any] | None = None
    enabled: bool = True
    circle: list[str] = field(default_factory=list)  # see `circles`


def watches(pipelines: Iterable[Any]) -> list[Watch]:
    pipelines = list(pipelines)
    found = circles(pipelines)
    return [
        Watch(p.name, t.folder, target_field(p.spec), t.input, t.enabled, found.get(p.name, []))
        for p in pipelines
        if (t := p.spec.trigger).type == "folder" and t.folder
    ]


class FolderState:
    """`{pipeline: {folder, active, since, files, problems, error}}` in one small file, shared by
    the loop and the API (one process, different threads)."""

    _lock = threading.RLock()

    def __init__(self, path: Path | None = None) -> None:
        from agentline import paths

        self.path = path if path is not None else paths.folder_state_file()

    def read(self) -> dict[str, dict[str, Any]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return (
            {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}
        )

    def _write(self, data: dict[str, dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".folders.", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, sort_keys=True)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    @contextlib.contextmanager
    def edit(self, name: str) -> Any:
        """One pipeline's entry to change; written when it did change."""
        with self._lock:
            data = self.read()
            entry = data.get(name, {})
            was = json.dumps(entry, sort_keys=True)
            yield entry
            if json.dumps(entry, sort_keys=True) != was:
                data[name] = entry
                self._write(data)

    def note(self, name: str, folder: str | None, now: float) -> None:
        """What was just saved (None: paused or turned off). A folder that wasn't watched starts
        with the files in it as known; one that was only starts counting failures anew."""
        with self.edit(name) as e:
            if folder is None:
                e["active"] = False
                return
            if not (e.get("active") and e.get("folder") == folder):
                files = look(check_folder(folder))
                e["files"] = {n: [*sig, True] for n, sig in files.items()}
                e["problems"] = []
            e.update(folder=folder, active=True, since=now, error=None)


# -- the loop -----------------------------------------------------------------------------------
def dedupe_key(pipeline: str, name: str, data: bytes) -> str:
    return f"folder:{pipeline}:{name}:{hashlib.sha256(data).hexdigest()[:32]}"


def own_runs(app: Any, pipeline: str, recent: Sequence[Any] | None = None) -> list[Any]:
    """The runs a folder started, newest first (among the most recent runs)."""
    if recent is None:
        with app.ledger.read() as tx:
            recent = tx.list_runs(None, RECENT_RUNS)
    prefix = f"folder:{pipeline}:"
    return [r for r in recent if r.flow == pipeline and (r.dedupe_key or "").startswith(prefix)]


def held(runs: Sequence[Any], since: float) -> bool:
    """`FAILURES` failed runs in a row since it was set or resumed."""
    ended = [r for r in runs if r.created_at >= since and r.status in ("done", "dead", "rejected")]
    return len(ended) >= FAILURES and all(r.status == "dead" for r in ended[:FAILURES])


@dataclass
class FolderLoop:
    """One look at a time (`tick()`), so tests can step it."""

    app: Any
    watches: list[Watch]
    state: FolderState = field(default_factory=FolderState)
    clock: Callable[[], float] = time.time
    settling: dict[str, dict[str, tuple[int, int]]] = field(default_factory=dict)
    not_before: dict[str, float] = field(default_factory=dict)

    def tick(self) -> int:
        """Look at every folder; the number of runs started."""
        started = 0
        for w in self.watches:
            if not w.enabled:
                if self.state.read().get(w.name, {}).get("active"):
                    self.state.note(w.name, None, self.clock())
                continue
            if self.clock() < self.not_before.get(w.name, 0.0):
                continue
            try:
                started += self._look(w)
                error = None
            except FolderProblem as e:
                error = str(e)
            except Exception:
                log.exception("folder: looking for new files of %s failed", w.name)
                self.not_before[w.name] = self.clock() + RETRY
                continue
            with self.state.edit(w.name) as entry:
                if error != entry.get("error"):
                    entry["error"] = error
                    if error:
                        log.warning("folder: %s: %s", w.name, error)
        return started

    def _look(self, w: Watch) -> int:
        entry = self.state.read().get(w.name, {})
        if not (entry.get("active") and entry.get("folder") == w.folder):
            self.state.note(w.name, w.folder, self.clock())  # an edit of the file, or a first start
            return 0
        folder = check_folder(w.folder)
        found = look(folder)
        seen: Seen = entry.get("files") or {}
        fresh = {}
        for name, sig in found.items():
            old = seen.get(name)
            if old is None or (not old[2] and tuple(old[:2]) != sig):
                fresh[name] = sig
        self._note_moves(w.name, found, fresh)
        before = self.settling.get(w.name, {})
        self.settling[w.name] = fresh
        ready = [n for n, sig in fresh.items() if sig[0] and before.get(n) == sig]
        if w.circle:
            from agentline.words import shown_name

            others = [shown_name(self.app, n) for n in w.circle[1:]]
            who = (
                f"It and {' and '.join(others)} start each other" if others else "It starts itself"
            )
            raise FolderProblem(
                f"{who} without end: each saves its results into the folder the next one watches."
                " Change one of the folders. Until then new files wait."
            )
        if not ready:
            return 0
        runs = own_runs(self.app, w.name)
        if held(runs, float(entry.get("since") or 0)):
            return 0
        room = MAX_WORKING - sum(r.status in WORKING for r in runs)
        started = 0
        for name in sorted(ready, key=lambda n: (fresh[n][1], n)):
            if started >= room:
                break
            got = self._start(w, folder, name, fresh[name])
            if got is None:
                break
            started += got
        return started

    def _note_moves(self, pipeline: str, found: dict[str, Any], fresh: dict[str, Any]) -> None:
        """Which known files are there. Files that left are remembered, so an unplugged drive that
        comes back brings nothing new."""
        with self.state.edit(pipeline) as e:
            files: Seen = e.setdefault("files", {})
            for name, row in files.items():
                here = name in found and name not in fresh
                if here:
                    row[:] = [*found[name], True]
                else:
                    row[2] = False
            gone = [n for n, row in files.items() if not row[2]]
            for name in sorted(gone, key=lambda n: files[n][1])[: max(0, len(gone) - KEEP_GONE)]:
                del files[name]

    def _start(self, w: Watch, folder: Path, name: str, sig: tuple[int, int]) -> int | None:
        """1 when a run started, 0 when this file starts none, None to stop for now."""
        from agentline import preflight
        from agentline.textfiles import FileProblem, read_file

        if w.into is None:
            raise FolderProblem("This pipeline has no text field a file could fill in.")
        if not preflight.gate_automatic(self.app, w.name, "folder"):
            self.not_before[w.name] = self.clock() + RETRY
            raise FolderProblem("This pipeline needs setup. The files wait until it can run.")
        why = None
        try:
            data = read_new(folder, name, sig)
            if data is None:
                return 0  # still changing: the next look sees it
            text = read_file(name, data).text
        except FileProblem as e:
            why = str(e)
        except PermissionError:
            why = "Agentline isn't allowed to read this file."
        started = 0
        if why is None:
            sub = preflight.submit_automatic_sync(
                self.app,
                w.name,
                {**(w.input or {}), w.into: text, "file_name": name, "pipeline": w.name},
                dedupe_key(w.name, name, data),
                trigger="folder",
            )
            if sub is None:
                return None
            started = int(sub.created)
            if started:
                log.info("folder: a new file started %s (run %s)", w.name, sub.run_id)
        else:
            log.warning("folder: a new file for %s couldn't be read: %s", w.name, why)
        with self.state.edit(w.name) as e:
            e.setdefault("files", {})[name] = [*sig, True]
            problems = [p for p in e.get("problems") or [] if p["name"] != name]
            if why:
                problems.insert(0, {"name": name, "why": why, "at": self.clock()})
            e["problems"] = problems[:KEEP_PROBLEMS]
        self.settling.get(w.name, {}).pop(name, None)
        return started


async def run_folders(
    app: Any, pipelines: Sequence[Any], stop: asyncio.Event, *, every: float = EVERY
) -> None:
    """Look for new files until `stop` is set; follows live reloads (agentline.live)."""
    from agentline.live import LivePipelines, current, version

    loop = FolderLoop(app, watches(current(pipelines)))
    seen = version(pipelines)
    if not loop.watches and not isinstance(pipelines, LivePipelines):
        return
    while not stop.is_set():
        if version(pipelines) != seen:
            seen = version(pipelines)
            loop.watches = watches(current(pipelines))
            loop.not_before.clear()
            now = {w.name for w in loop.watches}
            for name, e in loop.state.read().items():
                if name not in now and e.get("active"):  # turned off or deleted in the files
                    loop.state.note(name, None, loop.clock())
        if loop.watches:
            try:
                await asyncio.to_thread(loop.tick)
            except Exception:  # e.g. a full disk: try again at the next look
                log.exception("folder: a look failed")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), every)
